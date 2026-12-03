"""In-game check of the fitting blocks keys and the quick selector on vanilla block
groups, on the isolated client of rig.py.

    TBM_SLOT=16 uv run --with httpx python tests/game_groups_check.py [--attach] [--keep]

A heavy armor block from an ordinary toolbar slot is in hand, which is in no custom block
group. The vanilla block group of heavy armor has six blocks per size. With
the grids of fit_check.py: the next fitting block button, the quick Shift press and
Shift with the wheel must select the variant that fits the aimed gap, and a left click
must place it turned to fit. Shift+Ctrl must open the quick selector with the six
variants, the fitting ones marked, and a click must select the clicked variant. The
game's own handling must stay: the plain wheel steps through all variants and a second
press of the slot switches the block's size. A block without variants is a group of
its own: Shift turns the collector's port to a conveyor line and leaves the gyroscope
alone, without a selector. With Shift held, moving the aim to another face turns the
block again. A custom block group still works with the same keys.

TBM_VANILLA_GROUPS_OFF=1 starts the client with the "Vanilla block groups" option off and
checks that the keys then leave the game's block alone, while the custom block group works.
Prints PASS or FAIL per check and exits non-zero on a failure.
--attach uses a client this script started before with --keep, which leaves it running.
"""

from __future__ import annotations

import os
import sys
import time

import fit_check
import quick_selector_check
import rig
from fit_check import (
    ARMOR,
    BACKWARD,
    DOWN,
    FORWARD,
    GROUP_SLOTS,
    GROUPS,
    LEFT,
    PLAIN_SLOT,
    RIGHT,
    TARGET,
    Case,
    Fit,
    add,
    cube,
    tube,
)
from item_groups_check import Game, check, results, wait
from quick_selector_check import SCREEN, Selector

OFF = os.environ.get("TBM_VANILLA_GROUPS_OFF") == "1"

# The large blocks of the game's ArmorHeavyCubeGroup, in the group's order
HEAVY = [
    "LargeHeavyBlockArmorBlock",
    "LargeHeavyBlockArmorSlope",
    "LargeHeavyBlockArmorCorner",
    "LargeHeavyBlockArmorCornerInv",
    "LargeBlockHeavyArmorCornerSquare",
    "LargeBlockHeavyArmorCornerSquareInverted",
]
# One gyroscope per grid size, so it has no variants to step through
NO_VARIANTS = "LargeBlockGyro"

CUBE_GAP = [cube(DOWN), cube(LEFT), cube(RIGHT), cube(FORWARD), cube(BACKWARD)]
CASES = [
    Case(
        "game cube gap",
        "Heavy",
        "LargeHeavyBlockArmorSlope",
        CUBE_GAP,
        DOWN,
        ["LargeHeavyBlockArmorBlock", "LargeHeavyBlockArmorBlock"],
    ),
    Case(
        "game slope gap",
        "Heavy",
        "LargeHeavyBlockArmorBlock",
        [
            cube(DOWN),
            cube(FORWARD),
            cube(LEFT, "LargeBlockArmorSlope"),
            cube(RIGHT, "LargeBlockArmorSlope"),
        ],
        FORWARD,
        ["LargeHeavyBlockArmorSlope", "LargeHeavyBlockArmorSlope"],
        "Forward",
        "Up",
    ),
    Case(
        "game corner gap",
        "Heavy",
        "LargeHeavyBlockArmorBlock",
        [
            cube(DOWN),
            cube(RIGHT, "LargeBlockArmorSlope"),
            cube(FORWARD, "LargeBlockArmorSlope", forward="Right"),
        ],
        RIGHT,
        # Of the six variants the square corner ranks best where the slopes meet. The
        # player's Armor group of fit_check.py has no such block, there it is the corner.
        ["LargeBlockHeavyArmorCornerSquare"],
        "Right",
        "Up",
        (0, -0.6, 0),
    ),
]


def use_game_group() -> None:
    """Lets the helpers of fit_check.py hold and name the variants like a group's
    blocks: the slot of the heavy armor block and the plain wheel reach all of them"""
    GROUPS["Heavy"] = ["CubeBlock/" + name for name in HEAVY]
    GROUP_SLOTS["Heavy"] = PLAIN_SLOT


def run_game_keys(fit: Fit) -> None:
    """The game's own keys with a variant in hand, as without the plugin"""
    game = fit.game
    fit_check.reset_wheel(game)
    game.press_slot(PLAIN_SLOT)
    seen = [fit.held()]
    for _ in HEAVY:
        game.scroll(120)
        seen.append(fit.held())
    check(
        "game keys: the plain wheel steps through all variants and around",
        set(seen) == set(HEAVY) and seen[0] == seen[-1],
        str(seen),
    )
    fit_check.reset_wheel(game)
    game.press_slot(PLAIN_SLOT)
    large = fit.held()
    game.press_slot(PLAIN_SLOT)
    small = fit.held()
    game.press_slot(PLAIN_SLOT)
    check(
        "game keys: pressing the slot again switches the size and back",
        [small, fit.held()] == [large.replace("Large", "Small", 1), large],
        f"{small}, {fit.held()}",
    )


def run_quick(fit: Fit) -> None:
    """Shift alone selects the fitting variant and keeps it, Shift with the wheel
    stays on the only one that fits"""
    case = CASES[0]
    fit.paste(case.blocks)
    if not check("game quick: holds the slope", fit_check.hold(fit, case)):
        return
    fit.aim(case.aim)
    fit.quick()
    first = fit.held()
    fit.quick()
    second = fit.held()
    fit.shift_scroll(120)
    third = fit.held()
    check(
        "game quick: Shift selects the cube, keeps it, and so does Shift+wheel",
        [first, second, third] == [HEAVY[0]] * 3,
        f"{first}, {second}, {third}",
    )


def run_shot(fit: Fit, sel: Selector) -> None:
    """The selector as it opens, before any click, for the reviewer"""
    case = CASES[0]
    fit.paste(case.blocks)
    if not fit_check.hold(fit, case):
        return
    fit.aim(case.aim)
    fit.button()
    if check("game selector: opens with the slope in hand", sel.open()):
        check(
            "game selector: shows the six variants, the cube marked",
            len(sel.grid()["properties"]["items"]) == len(HEAVY)
            and sel.fitting() == {0},
            str(sel.fitting()),
        )
        sel.game.shot("game-groups-selector")
    sel.release()


def place_collector(fit: Fit, shift: bool) -> dict | None:
    """The collector placed on the open end of a conveyor line, after the quick Shift
    press or without it"""
    game = fit.game
    fit.paste([tube(DOWN), tube((0, -2, 0))])
    fit_check.reset_wheel(game)
    fit.api.set_toolbar_slot(PLAIN_SLOT, "MyObjectBuilder_Collector/Collector")
    game.press_slot(PLAIN_SLOT)
    fit.aim(DOWN)
    fit.button()
    if shift:
        fit.quick()
    before = set(fit.cubes())
    fit.button(mouse_left=True)
    return wait(
        lambda: next(
            (c for cell, c in fit.cubes().items() if cell not in before), None
        ),
        5,
    )


def run_single(fit: Fit, sel: Selector) -> None:
    """A block without variants from an ordinary slot: Shift turns it the way it fits.
    The collector's only port is on its back, which has to face the line's open end."""
    plain = place_collector(fit, shift=False)
    turned = place_collector(fit, shift=True)

    def facing(block):
        return f"{block['forward']} {block['up']}" if block else "nothing placed"

    check(
        "single block: without Shift the collector's port misses the line",
        bool(plain) and plain["forward"] != "Up",
        facing(plain),
    )
    check(
        "single block: Shift turns the collector's port to the line",
        bool(turned)
        and turned["subtypeId"] == "Collector"
        and turned["forward"] == "Up",
        facing(turned),
    )
    fit.paste([tube(DOWN), tube((0, -2, 0))])
    fit.aim(DOWN)
    sel.keys(quick_selector_check.KEYS)
    time.sleep(1.5)
    check(
        "single block: Shift+Ctrl opens nothing",
        sel.game.screen_index(SCREEN) is None and fit.held() == "Collector",
        f"holds {fit.held()}",
    )
    sel.keys([])
    time.sleep(0.5)
    fit_check.reset_wheel(fit.game)
    fit.api.set_toolbar_slot(PLAIN_SLOT, ARMOR + fit_check.PLAIN_BLOCK)


# Two cells side by side. A conveyor line ends below the first one, and another line
# ends at the far side of the second one.
SIDE_LINE = [
    ("ConveyorConnector", "ConveyorTube", add(TARGET, (2, 0, 0)), "Forward", "Right"),
    ("ConveyorConnector", "ConveyorTube", add(TARGET, (3, 0, 0)), "Forward", "Right"),
]
# Armor below the second cell: a block with one port turns it to the side there
MOVE_TURN = [tube(DOWN), tube((0, -2, 0)), cube((1, -1, 0)), *SIDE_LINE]
# A line ends below the second cell too: only a block with ports down and to the side
# fits there, not the straight tube or the cap that fit the first cell
MOVE_SWITCH = [
    tube(DOWN),
    tube((0, -2, 0)),
    tube((1, -1, 0)),
    tube((1, -2, 0)),
    *SIDE_LINE,
]


def move_with_shift(fit: Fit, blocks, hold) -> tuple[str | None, dict | None]:
    """Shift goes down aiming at the first cell and stays down while the character
    moves over the second one, without turning. Returns the block in hand over the first
    cell and the block a left click then places into the second one."""
    game = fit.game
    fit.paste(blocks)
    fit_check.reset_wheel(game)
    if not hold():
        return None, None
    fit.aim(DOWN)
    fit.button()
    held = {"keys": ["LeftShift"], "scroll": game.wheel}
    fit.api.set_input_state(**held)
    time.sleep(1.5)
    first = fit.held()

    # A teleport leaves the injected input alone, the look-at of aiming would not
    step = [b - a for a, b in zip(fit.world(TARGET), fit.world(add(TARGET, RIGHT)))]
    position = fit.api.get_character()["position"]
    fit.api.character_teleport(*[p + d for p, d in zip(position, step)])
    time.sleep(2)
    before = set(fit.cubes())
    fit.api.set_input_state(mouse_left=True, **held)
    time.sleep(0.3)
    fit.api.set_input_state(**held)
    placed = wait(
        lambda: next(
            (c for cell, c in fit.cubes().items() if cell not in before), None
        ),
        5,
    )
    fit.api._post(
        "/v1/input/state", {"keyboard": {"keys": []}, "mouse": {"scroll": game.wheel}}
    )
    time.sleep(0.5)
    return first, placed


def run_move(fit: Fit, sel: Selector) -> None:
    """With Shift held, aiming at another face does the quick press again: it turns a
    single block, and selects another variant of the game or block of the player's
    group when the one in hand doesn't fit there"""
    game = fit.game

    def describe(first, placed):
        if not placed:
            return f"held {first}, nothing placed"
        cell = tuple(placed["cellMin"])
        return (
            f"held {first}, placed {placed['subtypeId']} at {cell} "
            f"{placed['forward']} {placed['up']}"
        )

    def hold_plain(item, subtype, steps=1):
        def hold():
            fit.api.set_toolbar_slot(PLAIN_SLOT, "MyObjectBuilder_" + item)
            GROUPS["Plain"] = [item] * steps
            GROUP_SLOTS["Plain"] = PLAIN_SLOT
            return fit_check.hold(fit, Case("move", "Plain", subtype, [], DOWN, []))

        return hold

    second = add(TARGET, RIGHT)

    # The port on the collector's back goes down at the first cell, right at the second
    first, placed = move_with_shift(
        fit, MOVE_TURN, hold_plain("Collector/Collector", "Collector")
    )
    check(
        "move: the collector's port turns to the second line",
        bool(placed)
        and tuple(placed["cellMin"]) == second
        and placed["forward"] == "Left",
        describe(first, placed),
    )

    # The junction is the first of the game's 14 conveyor variants, the tube comes later
    hold_tube = hold_plain("ConveyorConnector/ConveyorTube", "ConveyorTube", 14)

    # The slot holds the tube itself, not the first block of its variants, which leaves
    # the game's cube builder without the variants
    fit_check.reset_wheel(game)
    opened = hold_tube() and sel.open()
    count = len(sel.grid()["properties"]["items"]) if opened else 0
    sel.release()
    check(
        "direct variant: the selector shows the variants of a tube from its own slot",
        opened and count > 1,
        f"{count} items",
    )

    first, placed = move_with_shift(fit, MOVE_SWITCH, hold_tube)
    check(
        "move: the game's straight tube stays at the first line, another variant "
        "goes between the two lines",
        bool(placed)
        and first == "ConveyorTube"
        and tuple(placed["cellMin"]) == second
        and placed["subtypeId"] != "ConveyorTube",
        describe(first, placed),
    )

    case = Case("move", "Conveyors", "LargeBlockArmorBlock", [], DOWN, [])
    first, placed = move_with_shift(fit, MOVE_SWITCH, lambda: fit_check.hold(fit, case))
    check(
        "move: the group's cap goes on the first line, the curved tube between the two",
        bool(placed)
        and first == "LargeBlockConveyorCap"
        and tuple(placed["cellMin"]) == second
        and placed["subtypeId"] == "ConveyorTubeCurved",
        describe(first, placed),
    )
    fit_check.reset_wheel(game)
    fit.api.set_toolbar_slot(PLAIN_SLOT, ARMOR + fit_check.PLAIN_BLOCK)


def run_off(fit: Fit, sel: Selector) -> None:
    """With the option off the keys leave the game's block alone"""
    case = CASES[0]
    fit.paste(case.blocks)
    if not check("off: holds the slope", fit_check.hold(fit, case), str(fit.held())):
        return
    fit.aim(case.aim)
    fit.button()
    held = fit.held()
    fit.quick()
    fit.button(mouse_xbutton2=True)
    check("off: Shift and the button keep the block", fit.held() == held, fit.held())
    sel.keys(quick_selector_check.KEYS)
    time.sleep(1.5)
    check("off: Shift+Ctrl opens nothing", sel.game.screen_index(SCREEN) is None)
    sel.keys([])
    time.sleep(0.5)


def run_no_variants(fit: Fit, sel: Selector) -> None:
    """A block without variants in hand: nothing to select from"""
    game = fit.game
    fit.paste(CUBE_GAP)
    fit_check.reset_wheel(game)
    fit.api.set_toolbar_slot(PLAIN_SLOT, "MyObjectBuilder_Gyro/" + NO_VARIANTS)
    game.press_slot(PLAIN_SLOT)
    fit.aim(DOWN)
    fit.button()
    fit.no_fit_shown()
    fit.quick()
    fit.button(mouse_xbutton2=True)
    check(
        "no variants: Shift and the button keep the block, silently",
        fit.held() == NO_VARIANTS and not fit.no_fit_shown(),
        str(fit.held()),
    )
    sel.keys(quick_selector_check.KEYS)
    time.sleep(1.5)
    check(
        "no variants: Shift+Ctrl opens nothing",
        game.screen_index(SCREEN) is None and fit.held() == NO_VARIANTS,
        f"holds {fit.held()}",
    )
    sel.keys([])
    time.sleep(0.5)
    fit_check.reset_wheel(game)
    fit.api.set_toolbar_slot(PLAIN_SLOT, ARMOR + fit_check.PLAIN_BLOCK)


def main() -> int:
    attach = "--attach" in sys.argv
    keep = attach or "--keep" in sys.argv
    client = rig.client()
    if not attach:
        os.environ["TBM_CONFIG"] = (
            os.environ.get("TBM_CONFIG", "") + quick_selector_check.ON
        )
    api = rig.connect(client) if attach else fit_check.start(client)
    game = Game(api, client)
    try:
        errors_before = game.exception_count()
        api.clear_input_state()
        time.sleep(2)
        fit_check.setup_toolbar(game)
        use_game_group()
        fit = Fit(game)
        sel = Selector(fit)

        run_game_keys(fit)
        if OFF:
            run_off(fit, sel)
        else:
            for case in CASES:
                try:
                    fit_check.run_case(fit, case)
                except Exception as e:  # noqa: BLE001 -- go on with the next case
                    check(f"{case.name}: completed", False, f"{type(e).__name__}: {e}")
            run_quick(fit)
            for case in CASES:
                try:
                    quick_selector_check.run_case(sel, case)
                except Exception as e:  # noqa: BLE001 -- go on with the next case
                    check(f"{case.name}: completed", False, f"{type(e).__name__}: {e}")
                    sel.release()
            run_shot(fit, sel)
            run_no_variants(fit, sel)
            run_single(fit, sel)
            run_move(fit, sel)

        # A custom block group, with the same keys
        own = next(c for c in fit_check.CASES if c.name == "conveyor open end")
        fit_check.run_case(fit, own)
        quick_selector_check.run_case(sel, own)
        fit.clear()
        check(
            "no new exceptions in the game log",
            game.exception_count() == errors_before,
            f"{game.exception_count() - errors_before} new",
        )
    except Exception as e:  # noqa: BLE001 -- report and fall through to the summary
        check("run completed", False, f"{type(e).__name__}: {e}")
    finally:
        if not keep:
            rig.stop(client)

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    for name in failed:
        print(f"  FAIL {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
