"""In-game check of the quick selector, on the isolated client of rig.py.

    TBM_SLOT=16 uv run --with httpx python tests/quick_selector_check.py [--attach] [--keep]

Uses the grids and groups of fit_check.py. With a block of a group in hand aimed into a
gap, Ctrl+Alt held must open the selector. The tiles marked as fitting must be the
blocks the next fitting block button steps through, which is the SE-652 matcher in game.
Real mouse clicks with the keys still held must equip the clicked block, fitting or not,
mark it selected and keep the selector open. Releasing a key must close it without having
turned the camera. With a tool of a mixed group in hand nothing is marked and a click
equips a block, and with a block without variants or an empty hand the keys do nothing.
The game's own block variants are in game_groups_check.py. At the end, the button under
the grid must turn the selector off: it closes, the keys open nothing any more and the
saved config has no keys. TBM_QUICK_OFF_BUTTON=0 turns the button's option off: the panel
must have no separator and no button, with the grid in the middle as before.

The client starts without keys saved, so on the default Ctrl+Alt. TBM_QUICK_KEYS=old saves
the old default Shift+Ctrl of a config from before 1.10.0, without a config version:
Ctrl+Alt must open the selector and Shift+Ctrl nothing. TBM_QUICK_KEYS=kept saves
Shift+Ctrl with the config version 1.10.0: it must stay, and Ctrl+Alt open nothing.
Prints PASS or FAIL per check and exits non-zero on a failure.
--attach uses a client this script started before with --keep, which leaves it running.
"""

from __future__ import annotations

import os
import re
import sys
import time

import fit_check
import rig
from fit_check import (
    CASES,
    GROUP_SLOTS,
    GROUPS,
    PLAIN_SLOT,
    Case,
    Fit,
    add,
    cube,
)
from item_groups_check import Game, check, results, wait

SCREEN = "QuickSelector"
FITS = "Fits the aimed position"
KEYS = ["LeftControl", "LeftAlt"]
OLD_KEYS = ["LeftShift", "LeftControl"]
OFF_BUTTON = "QuickSelectorOffButton"
VERSION_PROPS = rig.REPO / "Version.Build.props"
MODE = os.environ.get("TBM_QUICK_KEYS", "on")
SHOW_BUTTON = os.environ.get("TBM_QUICK_OFF_BUTTON", "1") == "1"
OLD = "<QuickSelectorKeys>ShiftCtrl</QuickSelectorKeys>"
CONFIGS = {
    "on": "",
    "old": OLD,
    "kept": "<ConfigVersion>1.10.0</ConfigVersion>" + OLD,
}

# The selector's test needs no size switching, the mixed group takes a slot of those
del GROUPS["SizeSwitch"], GROUPS["LargeOnly"]
del GROUP_SLOTS["SizeSwitch"], GROUP_SLOTS["LargeOnly"]
GROUPS["Mixed"] = [
    "PhysicalGunObject/WelderItem",
    "CubeBlock/LargeBlockArmorBlock",
    "CubeBlock/LargeBlockArmorSlope",
]
GROUP_SLOTS["Mixed"] = 7
GROUPS["Thrusters"] = [
    "Thrust/LargeBlockSmallHydrogenThrust",
    "Thrust/LargeBlockLargeHydrogenThrust",
]
GROUP_SLOTS["Thrusters"] = 8

CHECKED = [
    "cube gap",
    "slope gap",
    "conveyor open end",
    "tube middle",
    "upgrade module",
]


class Selector:
    def __init__(self, fit: Fit):
        self.fit = fit
        self.game = fit.game
        self.api = fit.api

    def keys(self, keys, left=False) -> None:
        # Without keys set_input_state would leave the old ones held
        mouse = {"scroll": self.game.wheel, "left": left}
        self.api._post("/v1/input/state", {"keyboard": {"keys": keys}, "mouse": mouse})

    def move(self, x: int, y: int) -> None:
        """The cursor to the pixel, the held keys stay. The x and y of the input
        state would be mouse movement, not a position."""
        self.api.mouse_move(x, y)
        time.sleep(0.1)

    def open(self, keys=KEYS) -> bool:
        # After character_look_at the game's wheel counter is back at 0. Setting it again
        # with Ctrl held would be Ctrl+wheel, which turns the toolbar page.
        self.keys([])
        time.sleep(0.5)
        self.keys(keys)
        return bool(wait(lambda: self.game.screen_index(SCREEN) is not None, 3))

    def release(self) -> bool:
        self.keys([])
        return bool(wait(lambda: self.game.screen_index(SCREEN) is None, 3))

    def grid(self) -> dict:
        screen = self.game.screen_index(SCREEN)
        return next(
            c
            for c in self.game.controls(screen)
            if c["type"] == "MyGuiControlGrid" and c.get("name") == "QuickSelectorGrid"
        )

    def fitting(self) -> set[int]:
        return {
            item["slot"]
            for item in self.grid()["properties"]["items"]
            if any(FITS in t for t in item.get("tooltips") or [])
        }

    def selected(self) -> int | None:
        return self.grid()["properties"].get("selectedIndex")

    def over_grid(self, x: int, y: int) -> bool:
        self.move(x, y)
        return any(c.get("name") == "QuickSelectorGrid" for c in self.api.get_cursor())

    def edge(
        self, inside: tuple[int, int], outside: tuple[int, int]
    ) -> tuple[int, int]:
        """The last pixel over the grid on the line from inside to outside"""
        while max(abs(a - b) for a, b in zip(inside, outside)) > 1:
            middle = tuple((a + b) // 2 for a, b in zip(inside, outside))
            if self.over_grid(*middle):
                inside = middle
            else:
                outside = middle
        return inside

    def bounds(self) -> tuple[int, int, int, int]:
        """The grid's pixels, found with the cursor"""
        # The button under the grid pushes it above the middle of the screen
        cx, cy = 640, 360
        while cy > 200 and not self.over_grid(cx, cy):
            cy -= 8
        if not self.over_grid(cx, cy):
            raise AssertionError("The grid is not above the middle of the screen")
        left = self.edge((cx, cy), (0, cy))[0]
        right = self.edge((cx, cy), (1279, cy))[0]
        top = self.edge((cx, cy), (cx, 0))[1]
        bottom = self.edge((cx, cy), (cx, 719))[1]
        return left, top, right, bottom

    def click(self, slot: int) -> None:
        """A real left click in the middle of the tile with the keys held"""
        props = self.grid()["properties"]
        left, top, right, bottom = self.bounds()
        column, row = slot % props["columns"], slot // props["columns"]
        x = round(left + (right - left) * (column + 0.5) / props["columns"])
        y = round(top + (bottom - top) * (row + 0.5) / props["rows"])
        self.move(x, y)
        time.sleep(0.2)
        self.keys(KEYS, left=True)
        time.sleep(0.3)
        self.keys(KEYS)
        time.sleep(1.0)


def matcher_set(fit: Fit, case) -> set[str]:
    """The blocks the next fitting block button steps through, until one repeats,
    none if it tells that nothing fits"""
    seen = []
    for _ in range(len(GROUPS[case.group]) + 1):
        fit.button(mouse_xbutton2=True)
        if fit.no_fit_shown():
            return set()
        held = fit.held()
        if held in seen:
            break
        seen.append(held)
    return set(seen)


def run_case(sel: Selector, case) -> None:
    fit = sel.fit
    fit.paste(case.blocks, case.grid)
    if not check(f"{case.name}: holds {case.held}", fit_check.hold(fit, case)):
        return
    fit.aim(case.aim, case.offset, case.distance)
    # After character_look_at the next wheel setting is a turn, which steps the group
    fit.button()
    fit.no_fit_shown()
    expected = matcher_set(fit, case)
    names = [i.split("/")[-1] for i in GROUPS[case.group]]
    held = fit.held()
    forward = fit.api.get_character()["forward"]

    if not check(f"{case.name}: Ctrl+Alt opens the selector", sel.open()):
        sel.release()
        return
    marked = {names[s] for s in sel.fitting()}
    check(
        f"{case.name}: fit marks match the matcher",
        marked == expected,
        f"marked {sorted(marked)}, matcher {sorted(expected)}",
    )
    check(
        f"{case.name}: the block in hand is selected",
        sel.selected() == names.index(held),
        f"selected {sel.selected()}, holds {held}",
    )

    # Non-fitting first, so a non-fitting block is shown to stay selectable
    order = sorted(
        (s for s in range(len(names)) if names[s] != held),
        key=lambda s: names[s] in expected,
    )
    for slot in order[:2]:
        sel.click(slot)
        check(
            f"{case.name}: click selects {names[slot]}"
            + (" (fits)" if names[slot] in expected else " (doesn't fit)"),
            fit.held() == names[slot] and sel.selected() == slot,
            f"holds {fit.held()}, selected {sel.selected()}",
        )
        check(
            f"{case.name}: stays open after the click",
            sel.game.screen_index(SCREEN) is not None,
        )
    game_shot(sel, case.name)

    check(f"{case.name}: releasing the keys closes it", sel.release())
    after = fit.api.get_character()["forward"]
    turned = max(abs(a - b) for a, b in zip(forward, after))
    check(f"{case.name}: the camera didn't turn", turned < 0.02, f"{turned:.3f}")


def game_shot(sel: Selector, name: str) -> None:
    sel.game.shot("quick-" + name.replace(" ", "-"))


def run_thrusters(sel: Selector) -> None:
    """Under a hydrogen tank's bottom port with beams along every side of the space a large
    thruster takes: its side ports may end against the beams, so Shift+wheel and the
    selector offer it, and the game places it there"""
    fit, game = sel.fit, sel.game
    blocks = [
        (
            "OxygenTank",
            "LargeHydrogenTank",
            add(fit_check.TARGET, (-1, 1, -1)),
            "Forward",
            "Up",
        )
    ]
    for y in (-2, -1, 0):
        for i in (-1, 0, 1):
            for cell in ((2, y, i), (-2, y, i), (i, y, 2), (i, y, -2)):
                blocks.append(cube(cell, "LargeGridBeamBlock"))
    fit.paste(blocks)
    case = Case(
        "thrusters", "Thrusters", "LargeBlockSmallHydrogenThrust", [], (0, 1, 0), []
    )
    if not check(
        "thrusters: holds the small thruster",
        fit_check.hold(fit, case),
        str(fit.held()),
    ):
        return
    # The thruster hangs 3 cells down, a character closer than that is in its way
    fit.aim(case.aim, distance=11)
    fit.button()
    seen = set()
    for _ in range(3):
        fit.shift_scroll(120)
        seen.add(fit.held())
    check(
        "thrusters: Shift+wheel offers the large thruster beside beams",
        seen == {"LargeBlockSmallHydrogenThrust", "LargeBlockLargeHydrogenThrust"},
        str(sorted(seen)),
    )
    if not check("thrusters: Ctrl+Alt opens the selector", sel.open()):
        sel.release()
        return
    check(
        "thrusters: both thrusters are marked",
        sel.fitting() == {0, 1},
        str(sel.fitting()),
    )
    sel.click(1)
    check(
        "thrusters: click selects the large thruster",
        fit.held() == "LargeBlockLargeHydrogenThrust",
        str(fit.held()),
    )
    game_shot(sel, "thrusters")
    sel.release()
    before = set(fit.cubes())
    fit.button(mouse_left=True)
    placed = wait(
        lambda: next(
            (c for cell, c in fit.cubes().items() if cell not in before), None
        ),
        5,
    )
    check(
        "thrusters: the large thruster is placed under the tank",
        bool(placed) and placed["subtypeId"] == "LargeBlockLargeHydrogenThrust",
        placed["subtypeId"] if placed else "nothing placed",
    )


def run_mixed(sel: Selector) -> None:
    """A tool of a mixed group in hand: no fit marks, a click equips a block"""
    fit, game = sel.fit, sel.game
    game.give("WelderItem")
    game.holster()
    game.press_slot(GROUP_SLOTS["Mixed"])
    if not check("mixed: holds the welder", fit.held() == "Welder", str(fit.held())):
        return
    if not check("mixed: Ctrl+Alt opens the selector", sel.open()):
        sel.release()
        return
    check("mixed: nothing marked with a tool in hand", not sel.fitting())
    check("mixed: the welder is selected", sel.selected() == 0, str(sel.selected()))
    sel.click(2)
    check(
        "mixed: click selects the slope",
        fit.held() == "LargeBlockArmorSlope" and sel.selected() == 2,
        f"holds {fit.held()}, selected {sel.selected()}",
    )
    sel.click(0)
    check(
        "mixed: click selects the welder again",
        fit.held() == "Welder" and sel.selected() == 0,
        f"holds {fit.held()}, selected {sel.selected()}",
    )
    game_shot(sel, "mixed")
    check("mixed: releasing the keys closes it", sel.release())


def run_no_group(sel: Selector) -> None:
    """Without a group in use and without block variants the keys do nothing"""
    fit, game = sel.fit, sel.game
    fit.paste(CASES[0].blocks)
    game.holster()
    # One gyroscope per grid size: no variants, unlike the armor of the plain slot
    fit.api.set_toolbar_slot(PLAIN_SLOT, "MyObjectBuilder_Gyro/LargeBlockGyro")
    game.press_slot(PLAIN_SLOT)
    fit.aim(CASES[0].aim)
    sel.keys(KEYS)
    time.sleep(1.5)
    check(
        "block without variants: Ctrl+Alt opens nothing",
        game.screen_index(SCREEN) is None and fit.held() == "LargeBlockGyro",
        f"holds {fit.held()}",
    )
    sel.keys([])
    game.holster()
    sel.keys(KEYS)
    time.sleep(1.5)
    check(
        "empty hand: Ctrl+Alt opens nothing",
        game.screen_index(SCREEN) is None and fit.held() is None,
        f"holds {fit.held()}",
    )
    sel.keys([])
    time.sleep(0.5)


def run_off_button(sel: Selector) -> None:
    """The button under the grid turns the selector off and saves it"""
    fit, game = sel.fit, sel.game
    game.give("WelderItem")
    game.holster()
    game.press_slot(GROUP_SLOTS["Mixed"])
    if not check("off button: Ctrl+Alt opens the selector", sel.open()):
        sel.release()
        return
    screen = game.screen_index(SCREEN)
    names = {c.get("name"): c for c in game.controls(screen)}
    if not SHOW_BUTTON:
        check(
            "no off button: no separator and no button",
            "QuickSelectorSeparator" not in names and OFF_BUTTON not in names,
            str(sorted(n for n in names if n)),
        )
        check("no off button: the grid is in the middle", sel.over_grid(640, 360))
        game_shot(sel, "no-off-button")
        check("no off button: releasing the keys closes it", sel.release())
        return
    check(
        "off button: a separator and the button under the grid",
        "QuickSelectorSeparator" in names and OFF_BUTTON in names,
        str(sorted(n for n in names if n)),
    )
    game_shot(sel, "off-button")
    # The button is on the left under the grid, found with the cursor
    left, _, right, bottom = sel.bounds()
    spot = None
    for y in range(bottom + 4, 719, 4):
        for x in range(max(0, left - 120), right, 8):
            sel.move(x, y)
            if any(c.get("name") == OFF_BUTTON for c in fit.api.get_cursor()):
                spot = x, y
                break
        if spot:
            break
    check(
        "off button: on the left side under the grid",
        bool(spot) and spot[0] < (left + right) / 2,
        f"at {spot}, grid {left}..{right}",
    )
    if not spot:
        sel.release()
        return
    sel.move(spot[0] + 6, spot[1] + 6)
    sel.keys(KEYS, left=True)
    time.sleep(0.3)
    sel.keys(KEYS)
    check(
        "off button: the click closes the selector",
        bool(wait(lambda: game.screen_index(SCREEN) is None, 3)),
    )
    saved = game.client.config.read_text() if game.client.config.exists() else ""
    check(
        "off button: the saved config has no keys",
        "<QuickSelectorKeys>None</QuickSelectorKeys>" in saved,
        saved[saved.find("<QuickSelector") :][:60] or "no config file",
    )
    version = re.search(r"<Version>(.*)</Version>", VERSION_PROPS.read_text())[1]
    check(
        "off button: the saved config has the plugin's version",
        f"<ConfigVersion>{version}</ConfigVersion>" in saved,
        saved[saved.find("<ConfigVersion") :][:40] or "no version",
    )
    sel.keys([])
    time.sleep(0.5)
    check("off button: Ctrl+Alt opens nothing after it", not sel.open())
    sel.keys([])
    time.sleep(0.5)


def run_saved_keys(sel: Selector) -> None:
    """Shift+Ctrl saved by an old version moves to Ctrl+Alt, saved by this one it stays"""
    fit = sel.fit
    case = next(c for c in CASES if c.name == CHECKED[0])
    fit.paste(case.blocks, case.grid)
    if not check(f"{MODE} keys: holds {case.held}", fit_check.hold(fit, case)):
        return
    fit.aim(case.aim, case.offset, case.distance)
    opens, silent = (KEYS, OLD_KEYS) if MODE == "old" else (OLD_KEYS, KEYS)
    names = {tuple(KEYS): "Ctrl+Alt", tuple(OLD_KEYS): "Shift+Ctrl"}
    check(f"{MODE} keys: {names[tuple(silent)]} opens nothing", not sel.open(silent))
    check(
        f"{MODE} keys: the block in hand stays",
        fit.held() == case.held,
        str(fit.held()),
    )
    check(f"{MODE} keys: {names[tuple(opens)]} opens the selector", sel.open(opens))
    check(f"{MODE} keys: releasing the keys closes it", sel.release())
    time.sleep(0.5)


def main() -> int:
    attach = "--attach" in sys.argv
    keep = attach or "--keep" in sys.argv
    client = rig.client()
    if not attach:
        os.environ["TBM_CONFIG"] = os.environ.get("TBM_CONFIG", "") + CONFIGS[MODE]
        if not SHOW_BUTTON:
            os.environ[
                "TBM_CONFIG"
            ] += "<ShowQuickSelectorOffButton>false</ShowQuickSelectorOffButton>"
    api = rig.connect(client) if attach else fit_check.start(client)
    game = Game(api, client)
    try:
        errors_before = game.exception_count()
        api.clear_input_state()
        time.sleep(2)
        fit_check.setup_toolbar(game)
        fit = Fit(game)
        sel = Selector(fit)
        if MODE != "on":
            run_saved_keys(sel)
        for case in CASES if MODE == "on" else []:
            if case.name not in CHECKED:
                continue
            try:
                run_case(sel, case)
            except Exception as e:  # noqa: BLE001 -- go on with the next case
                check(f"{case.name}: completed", False, f"{type(e).__name__}: {e}")
                sel.release()
        if MODE == "on":
            run_thrusters(sel)
            run_mixed(sel)
            run_no_group(sel)
            run_off_button(sel)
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
