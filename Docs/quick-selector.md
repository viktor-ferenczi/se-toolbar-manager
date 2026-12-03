# Quick selector

The quick selector is off until you choose its keys: set **Quick selector keys** in the
plugin's configuration to Shift+Ctrl, Shift+Alt or Ctrl+Alt. The examples here use
Shift+Ctrl. Shift+Ctrl is also the game's key for painting the whole grid, so pick another
pair if you paint that way.

With a tool, weapon or block of a group in hand, hold the keys to see all items of
the group on a small panel in the middle of the screen. The mouse is free while the keys
are held, so the camera doesn't turn. Click an item to equip it, the same way the group's
slot or the wheel would. The panel stays open, so you can click another one, and marks
the item in hand as selected. Releasing either key closes it and gives back normal
control.

When the placement box is on a grid, the blocks that fit the aimed position are
highlighted in green, by the same rules as the [fitting blocks](fitting-blocks.md) wheel, and their
tooltip says so. Clicking one of them selects it turned the way it fits. The other blocks
can still be clicked. Tools and weapons are never marked, and with a tool in hand
nothing is, because there is no placement box then. Items you can't use now are greyed
out.

The panel is about 16:9: a group of 12 items gets 5 columns and 3 rows, with the empty
cells on the right of the last row. Under the items, below a line, the **Turn off** button
sets the keys back to None and saves the configuration, so the panel doesn't show up
again. Choose keys in the configuration to turn it on again. Turn **Quick selector off
button** off in the configuration to hide the button and the line. If Shift is the fitting
blocks wheel's modifier with the quick press on, pressing Shift before Ctrl also does the
quick press.

Up to version 1.9.1 the keys were Shift+Ctrl by default. A configuration saved by those
versions with Shift+Ctrl in it gets None once on loading, because the plugin can't tell a
saved default from a choice. If you used it, choose Shift+Ctrl again.

[Back to the README](../README.md)
