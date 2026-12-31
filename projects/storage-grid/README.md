# Storage grid

A storage system on a shared grid of 50 mm cells: a positioning frame and stackable boxes. The frame is open and only positions the boxes, which stand on the surface below it. It is its own system and does not fit Gridfinity parts. One config file describes a frame and its boxes:

```sh
uv run workshop build storage-grid --config projects/storage-grid/examples/first_test.toml
```

## Config

A frame either fills a rectangular area or has a given number of 50 mm cells. A frame for an area widens one outer column and row by the leftover space.

`[frame]` describes the frame:

| Key | Default | Meaning |
|---|---|---|
| `area` | none | Width in X and length in Y, in mm, of the space for the frame. It needs room for at least one cell and the margin. Exactly one of `area` and `grid` must be set |
| `grid` | none | Columns in X and rows in Y, as whole numbers of 50 mm cells: `[4, 4]` makes a frame of 200 by 200 mm. Exactly one of `area` and `grid` must be set |
| `widened` | `["right", "back"]` | Sides where the cells are widened by the leftover space: `"left"` or `"right"`, and `"front"` or `"back"`. Without a side in one direction, the leftover space there stays empty. A side that you set in a direction without leftover space is refused. The key is refused with `grid` |
| `margin` | `0.5` | Total amount in mm by which the frame is smaller than `area` in each direction. Half of it is left free on each side. The key is refused with `grid` |
| `max_piece_cells` | none | Most cells that a piece of the frame has in X and in Y, as a whole number of at least 1. Without it, only the size of the printer splits the frame. The key is refused when it would split nothing, which is when it is at least the number of columns and at least the number of rows |
| `corners` | `"rounded"` | `"rounded"` or `"square"`. `"square"` makes the four outer corners of the whole frame square, so that the frame fills a rectangular space up to its corners. The openings of the cells keep their rounded corners, so the boxes fit as before. On a split frame, it applies to the outer corners of the whole frame |
| `brim_ear_diameter` | none | Diameter in mm of each brim ear painted on the frame, from 5 to 20. Without it, the frame has no ears |
| `brim_ear_gap` | none | Distance in mm between each ear and the outline of the first layer of the frame, from 0 to 2. The key is refused without `brim_ear_diameter`. Without a gap, the process preset of Bambu Studio decides |

Each `[[box]]` makes one box. A config without `[[box]]` makes only the frame.

| Key | Default | Meaning |
|---|---|---|
| `size` | required | Cells in X, cells in Y, and height in units of 20 mm. X and Y go in steps of 0.5 cells, and the height in whole units. The box must fit the frame in one of its two orientations, but a widened box must fit as it stands |
| `widened` | none | `"x"`, `"y"` or `"both"`: the box covers the widened column, row or corner. Needs leftover space in that direction and a side in `frame.widened` for it: `"left"` or `"right"` for x, `"front"` or `"back"` for y. `"both"` needs the two conditions in x and in y. A frame with `grid` has no leftover space |
| `floor` | `"flat"` | `"flat"` or `"ribbed"`. A ribbed floor has a hollow in each foot, with ribs between the hollows. The flat floor is 3.8 mm above the underside, and the rib tops are 4.2 mm above it |
| `bevel` | `"curved"` with a flat floor, `"straight"` with a ribbed floor | `"curved"` or `"straight"`: the shape of the bevel from the floor up to every wall and, in a ribbed box, every rib. Both are 3.0 mm high. `"straight"` is a 45 degree bevel. At a wall, `"curved"` is a quarter circle of 3.0 mm radius, from level with the floor to level with the vertical inner face. With a ribbed floor and 0.8 mm walls, it is instead an arc of 3.0 mm radius, a 45 degree part and an arc of about 2.2 mm radius. At a rib, it is an arc of 3.0 mm radius, a 45 degree side and a round top of 1.55 mm radius |
| `wall` | `1.2` | Thickness of the walls in mm: `1.2` or `0.8` |
| `half_pitch_grooves` | `false` | `true` adds grooves at half cell pitch to the feet in a direction with a whole number of cells. The key is refused when neither direction has a whole number of cells. See [Stacking](#stacking) for when a box needs it |
| `brim_ear_diameter` | none | Diameter in mm of each brim ear painted on the box, from 5 to 20. Without it, the box has no ears |
| `brim_ear_gap` | none | Distance in mm between each ear and the outline of the first layer of the box, from 0 to 2. The key is refused without `brim_ear_diameter`. Without a gap, the process preset of Bambu Studio decides |

## Print settings

- 0.4 mm nozzle and 0.2 mm layers, with adaptive layer height off.
- The parts print as they stand, without supports.
- The `.3mf` file of every box sets the wall generator to "Arachne". Frames do not have this setting and print with the walls of the process preset. The stock setting "Classic" fills the middle of 1.2 mm walls with separate pieces: a long strip along each side and a piece of about 2 mm in each corner. On boxes with 0.8 mm and with 1.2 mm walls, it splits the top layer of the rim at the corners. Below that layer, it prints 0.8 mm walls as whole loops. "Arachne" prints the walls above the bevel as whole loops, two in a 0.8 mm wall and three in a 1.2 mm wall, with fewer where the rim narrows.
- A 4x4 frame with `grid` is 200 mm wide. The largest frame with `grid` that the X2D prints in one piece is 5x5, which is 250 mm wide and fits only its Direct Drive nozzle.
- A frame with `area` in one piece can be up to 256 mm wide and long on the X2D. It fits only its Direct Drive nozzle when both its width and its length are above 235.5 mm. When at least one of them is 235.5 mm or less, the frame also fits the Bowden nozzle, if needed turned by 90 degrees on the plate.
- A larger frame is split along the cell lines, through the middle of a ridge, into the fewest pieces that fit the nozzle with the largest reach, which is Direct Drive on the X2D. The pieces are exported as `frame_1`, `frame_2` and so on, numbered from left to right and then from front to back. A frame in one piece is exported as `frame`.

Brim ears hold the corners of a part on the plate. They are only in the `.3mf` file, so open that file in Bambu Studio as a project. A smaller gap makes an ear hold better and makes it harder to remove. Each piece of a split frame gets its own ears.

The check of the printer size and the splitting of the frame do not count the ears, so a frame near the size of the plate needs room for them. For example, a 5x5 frame is 250 mm wide. With 12 mm ears it needs about 261 mm with the default rounded corners and about 262 mm with square corners. Both are more than the 256 mm of the X2D. Set `max_piece_cells` to split the frame and make room.

The seams of every box are always painted, and no config key turns them off or moves them by itself. Their places follow from the feet and the floor of the box, as the list below describes. The paint is only in the `.3mf` file, so open that file in Bambu Studio as a project and keep "Seam position" at "Aligned", its default. Left and right are as seen from the front, and a half pitch foot counts as a foot.

- The seam of the outside wall runs up the back left corner of the box and continues down the corner of the back left foot.
- Every other foot has its seam on its own back left corner, so no two seams face each other across a groove.
- The seam of the inside wall runs up the front right corner of the cavity and continues down the bevel. In a ribbed box, it also continues down the front right corner of the hollow under it.
- In a ribbed box, every other hollow has its seam on its own front right corner. That seam ends just below the rib tops.
- The inside seams are always at the corner diagonally opposite the outside ones.
- Each seam is painted along the middle of its rounded corner. In the sliced file, it can be off that middle by up to about 0.37 mm on the outside wall and the feet, and 0.29 mm on the inside wall. In the hollows of a ribbed box, it can be off by up to about 0.44 mm with the curved bevel and 0.20 mm with the straight one.
- On the top layer of a wall or a hollow, a seam can also move to another corner. With "Arachne", the slices show this only on the outside wall of a box of 6 units and in one hollow of a widened ribbed box with 0.8 mm walls and the curved bevel. With "Classic", the top layer of the rim has seam starts at several corners.

The `.3mf` file of every box with more than one foot also sets the direction of the lines in external bridges to 45 degrees on the plate, diagonal to the grooves in both directions. Boxes with one foot and frames do not have this setting. It is only in the `.3mf` file, so open that file in Bambu Studio as a project. Turn a box on the plate only by quarter turns, so that the lines stay diagonal to the grooves. The height of the flat roof of each groove is made for 0.2 mm layers.

**Warning:** When you add a file to a project that is already open, Bambu Studio drops the wall generator, the bridge direction and the brim settings, and keeps the painted seams. Opening several files at once does the same to all but the first. To set them by hand, select the object, switch the "Process" panel from "Global" to "Objects" and turn on the advanced options. Then set these:

- In the "Quality" tab, "Wall generator" to "Arachne", for every box.
- In the "Strength" tab, "Bridge direction" to 45, for boxes with more than one foot.
- In the "Others" tab, "Brim type" to "Painted", for boxes and frames with brim ears. If the config has a `brim_ear_gap`, also set "Brim-object gap" to it.

Before printing a box, open its `.3mf` file on its own in Bambu Studio as a project, then slice it and check these in the preview:

- The 0.4 mm wide rim on the top layer has no gaps.
- The chamfers at the rim and round the foot step evenly from layer to layer.
- The lines over each groove run diagonally and end on the feet, except at each groove end. There, 1 to 3 lines hold only to the wall, with up to 2 shorter ones beside them.
- The walls of 0.8 or 1.2 mm have no gaps, and their corners have no separate short pieces.

## Assembly

A split frame is glued together first. Its guidance pins are on the right and back joint faces, and their slots are in the left and front faces. The pins only line up the pieces, and the glue holds them.

1. If the pieces have brim ears, remove them, so that leftover plastic does not keep the joint faces apart.
2. Put glue on the joint faces.
3. On a flat surface, push the pieces of each row together.
4. Push the finished rows together.

Keep this order. A piece with slots on two sides cannot slide onto both sets of pins one after the other.

Remove the brim ears before use.

Lay the frame on a flat surface and stand the boxes in its openings. A box goes through the frame and stands on the surface, except in some half cell positions, see [Stacking](#stacking). A frame in one piece and the boxes need no glue or screws, and the boxes also stand and stack without the frame.

A widened box is larger than its `size` by the leftover space. Every foot along the widened side takes that space: the feet of the right or left column get wider in X, and the feet of the back or front row get longer in Y. The grooves stay on the cell lines of the frame and, where the box has half pitch feet, also on the half cell lines.

A widened box fits at the widened side. When it has half pitch feet in the widened direction, from a half cell in its size or from `half_pitch_grooves`, it can also stand in other places. These include cells that are not widened, if the leftover space in that direction is 25 mm or less.

In each direction, a box that stands within one cell can shift by the size of that cell minus its own size, where a widened cell and a widened box include the leftover space. For example, a normal 1x1 box in a widened cell shifts by the leftover space. A box half a cell wide or long shifts by 25 mm in a normal cell, because the frame has no ridge on half cell lines. A box that crosses a cell line with a groove over the ridge is held in that direction. Where a box fills its cell, 0.10 mm is left between each ridge and the straight sides of the outer edge of the box. The corners have more.

The config does not say where a box stands, so the boxes overlap each other and the frame in `assembly.step`. The pieces of a split frame lie there where they are used.

## Stacking

Each groove under a box has 45 degree sides and closes with a flat roof 0.7 mm wide, 2.8 mm above the underside. The lower edge of the walls is level all round, 2.9 mm above the underside.

A box normally rests with the straight sides of its outer edge on the chamfer inside the rim below. The sides carry the box because they print more accurately than rounded corners. The outer corners stay clear because the foot has a larger corner radius than the inside of the rim. This leaves about 0.43 mm to that chamfer at the corners and 0.1 mm at the sides. The grooves between its feet also have more space and normally do not touch.

A box of one unit adds 20 mm, and the rim of the top box is 2.4 mm above the total. Stacks with the same total units end at the same height when every box rests this normal way: 3+1, 2+2, 1+3, 1+1+2 and a single box of 4 units. A 1x1 box with half pitch grooves, standing half a cell off in both directions on four 1x1 boxes, is carried by its grooves and can rest up to one 0.2 mm layer lower, so that stack can end lower. Floor designs, bevels and wall thicknesses can be mixed. The heights hold for 0.2 mm layers only, so adaptive layer height must be off.

Whether a box needs `half_pitch_grooves` depends on each of its directions:

- A direction of 0.5 cells needs no grooves.
- A direction with a half cell and more than 0.5 cells, such as 1.5 or 2.5, has them without the key.
- A direction with a whole number of cells needs the key when the box stands half a cell off in the frame, or when a rim of a box below lies on one of its half cell lines, such as a 3x1 box on two 1.5x1 boxes.

A box rests on a ridge, 2.4 mm above the surface, when it stands half a cell off in the frame in a direction with a whole number of cells and has no grooves at half cell pitch in that direction.

Examples of empty boxes that do not stay seated, as measured on the meshes:

- A 1x1 or 1x2 box in a corner of a 2x3 box.
- A 1x1 box at the side of a 2x3 box, in its middle row.
- A 1x1 box in the middle of a 3x3 box, which drops in.
- A 2x1 box on one 1x1 box, with half of its width past the support on one side.

A 2x1 box in the middle row of a 2x3 box, with rims under two opposite sides only, or at its end, with rims under three sides, stays level but can slide.

When a small box under a corner of a 2x3 box shifts towards the middle of the large box by more than about 0.1 mm, it can lift the large box by one 0.2 mm layer, and by more when it shifts further. This is the worst case for rigid boxes that do not move. No print has confirmed how this case behaves.

A widened box rests as usual on a box widened in the same way. For a normal 1x1 box on a widened 1x1 box, compare the leftover space that the lower box covers in X and in Y, where a direction that is not widened counts as 0. The normal box sits lower than usual by about half of the smaller value, so it keeps the usual height on a box widened in one direction. When the two values differ, the normal box can slide in the direction of the larger one, by about half of the difference to either side. When the smaller value is above about 2.4 mm with 1.2 mm walls on the lower box, or about 1.6 mm with 0.8 mm walls, the normal box drops in and does not stay seated.

## Examples

[examples/first_test.toml](examples/first_test.toml) is a small first print. It has a 4x4 frame and these boxes:

- 1x1 boxes of 1 unit in all four combinations of floor and wall. The ribbed box with 0.8 mm walls has the curved bevel.
- A 1x1 box of 2 units with 1.2 mm walls and half pitch grooves, and a 1x1 box of 3 units with 1.2 mm walls.
- 2x3 boxes of 1 unit: flat 1.2, ribbed 1.2 and ribbed 0.8.
- A 0.5x1 box of 1 unit.

Check that the boxes drop into the frame freely, stand flat and keep their corners down. Compare the floor designs, the two bevels of the ribbed floor and the wall thicknesses. Stack 1+1 units against the 2 unit box, and 1+2 against the 3 unit box. Check that each upper box rests on the rim without rocking and that the stacks end at the same height.

Also stand a 2x3 box on small boxes in the frame, for example on four 1x1 boxes of 1 unit under its corners. See whether the 2x3 boxes need more clearance in the frame. If they do, make the ridge of the frame narrower and keep the foot of the box, because the straight sides of the outer edge of a box also set its height in a stack.

[examples/full_set.toml](examples/full_set.toml) is a fuller set to try the stack. It has a 4x4 frame, 1x1 boxes of 1, 2, 3 and 4 units, and boxes of other sizes: 0.5x1, 1.5x1, 2x1 and 3x2. Compare the heights of the stacks listed in [Stacking](#stacking).

[examples/widened_cells.toml](examples/widened_cells.toml) tries the widened cells. Its frame fills an area of 230 by 215 mm: 4x4 cells, where the right column is 29.5 mm wider and the back row 14.5 mm longer than 50 mm. It has a normal 1x1 box for comparison, a 1x1 box for the right column, a 1x1 box for the back row, and two equal 1x1 boxes for the back right corner that stack. It also has a 0.5x1 box widened in x, which combines half a cell with the leftover space and can shift by 25 mm in X in the right column. Its last box is a 2x1 box of 2 units widened in y with half pitch grooves, which can also stand half a cell off along the back row. Check that the widened boxes drop into their places freely and that the two corner boxes stack.

[examples/joint_test.toml](examples/joint_test.toml) is a test print for the guidance pins. Print it before a large frame. It makes two frame pieces of one cell with one joint. Check that the pins go into the slots by hand, that the joint faces close, that both pieces lie flat and that there is room for glue.

[examples/groove_test.toml](examples/groove_test.toml) is a small and quick test print for the grooves and the fit. Print it before a larger set. It has a 2x2 frame and two 1x1 boxes of 1 unit with half pitch grooves, so each box has four feet with one crossing of grooves, groove ends and outer corners. One box is ribbed with 0.8 mm walls, and the other is flat with 1.2 mm walls. Before printing, open each `.3mf` file on its own in Bambu Studio as a project. Adding a file to an open project, or opening several at once, loses the wall generator and the bridge direction, see the warning in [Print settings](#print-settings). Keep 0.2 mm layers, because the height of the groove roofs is made for them.

On the printed boxes, check these places:

- The middle of the four feet, where the longest bridge lines are, 2.8 mm long.
- The 2 lines at each groove end that hold only to the wall, with up to 2 shorter ones beside them at some ends.
- The lower edge of the walls across the groove ends, which must be level.

Then check that each box drops freely into a cell of the frame, and also over the crossing of the frame, half a cell off in both directions. Check that it stands flat and that the two boxes stack in both orders without rocking.

[examples/brim_ears.toml](examples/brim_ears.toml) is a test print for brim ears. It has a 2x2 frame, a ribbed 2x2 box and a 1x1 box, all with 12 mm ears and a gap of 0.05 mm, and a 1x1 box without ears to compare. Before printing, open each `.3mf` file on its own in Bambu Studio as a project, and then check that an ear sits at each of the four corners of the frame and of each box with ears. After printing, check that the corners stayed on the plate and that the ears come off cleanly.

The exported meshes of the 2x3 boxes of 1 unit, each with the default bevel of its floor, have these volumes:

| Floor and wall | Bevel | Volume |
|---|---|---|
| Flat, 1.2 mm | curved | 63.2 cm³ |
| Ribbed, 1.2 mm | straight | 31.3 cm³ |
| Ribbed, 0.8 mm | straight | 27.3 cm³ |

The flat box uses less filament than its volume suggests, because its thick floor is printed with infill.

The inner height of a box of 1 unit, measured to the level part of its floor, depends on the floor. Each further unit adds 20 mm.

| Floor | To the rim | Under a stacked box |
|---|---|---|
| Flat | 18.6 mm | 16.2 mm |
| Ribbed, between the ribs | 21.2 mm | 18.8 mm |

## Not proven

A print of boxes with earlier dimensions showed two things:

- The corners of the boxes lift from the plate.
- The boxes stack, but three boxes of 1 unit sat slightly below one box of 3 units.

No print has confirmed the following:

- Whether a line shows on the outside where the walls start.
- The fit of a box in the frame.
- The fit of the guidance pins in their slots, and the bridge over each slot.
- How the bridges over the grooves print, most of all where grooves cross and at their ends.
- That the straight sides carry a stack while the outer corners stay clear.
- How well the brim ears hold these parts and how cleanly they come off.
- How the painted seams look in the corners of a printed box, and whether they leave enough room there, in the grooves and in a stack.

## Credits

- [Assortment boxes](https://www.youtube.com/watch?v=VntGnLuwoeY) by Alexandre Chappel: the inspiration
