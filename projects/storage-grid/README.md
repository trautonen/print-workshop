# Storage grid

A storage system on a shared grid of 50 mm cells: a positioning frame and stackable boxes. The frame is open and only positions the boxes, which stand on the surface below it. It is its own system and does not fit Gridfinity parts. One config file describes a frame and its boxes:

```sh
uv run workshop build storage-grid --config projects/storage-grid/examples/first_test.toml
```

## Config

`[frame]` describes the frame:

| Key | Default | Meaning |
|---|---|---|
| `size` | required | Cells in X and Y, as whole numbers |

Each `[[box]]` makes one box. A config without `[[box]]` makes only the frame.

| Key | Default | Meaning |
|---|---|---|
| `size` | required | Cells in X, cells in Y, and height in units of 20 mm. X and Y go in steps of 0.5 cells, and the height in whole units. The box must fit the frame in one of its two orientations |
| `floor` | `"flat"` | `"flat"` or `"ribbed"`. A ribbed floor has a hollow in each foot, with ribs between the hollows. Both floors have the same 45 degree chamfer. On a flat floor it rises to the walls. In each hollow of a ribbed floor it rises to the walls at the outer sides and to the rib tops at the grooves |
| `wall` | `1.2` | Thickness of the walls in mm: `1.2` or `0.8` |
| `half_pitch_grooves` | `false` | `true` adds grooves at half cell pitch to the feet in a direction with a whole number of cells. The key is refused when neither direction has a whole number of cells. See [Stacking](#stacking) for when a box needs it |

## Print settings

- 0.4 mm nozzle and 0.2 mm layers, with adaptive layer height off.
- The parts print as they stand, without supports.
- A 4x4 frame is 200 mm wide. The largest frame for the X2D is 5x5, which is 250 mm wide and fits only its Direct Drive nozzle.

Before printing a box, open its `.3mf` file in Bambu Studio, slice it, and check these in the preview:

- The 0.4 mm wide rim on the top layer has no gaps.
- The chamfers at the rim and round the foot step evenly from layer to layer.
- The walls of 0.8 or 1.2 mm have no gaps.
- The ceilings of the grooves, 3.4 mm above the underside, are printed in full.

## Assembly

Lay the frame on a flat surface and stand the boxes in its openings. A box goes through the frame and stands on the surface, except in some half cell positions, see [Stacking](#stacking). Nothing is glued or screwed, and the boxes also stand and stack without the frame.

The config does not say where a box stands, so the parts overlap in `assembly.step`.

## Stacking

A box normally rests with its outer edge on the chamfer inside the rim below. The grooves between its feet have more space and then do not touch.

A box of one unit adds 20 mm, and the rim of the top box is 3.0 mm above the total. Stacks with the same total units end at the same height when every box rests this normal way: 3+1, 2+2, 1+3, 1+1+2 and a single box of 4 units. A 1x1 box with half pitch grooves, standing half a cell off in both directions on four 1x1 boxes, is carried by its grooves and rests one 0.2 mm layer lower, so that stack ends lower. Floor designs and wall thicknesses can be mixed. The heights hold for 0.2 mm layers only, so adaptive layer height must be off.

Whether a box needs `half_pitch_grooves` depends on each of its directions:

- A direction of 0.5 cells needs no grooves.
- A direction with a half cell and more than 0.5 cells, such as 1.5 or 2.5, has them without the key.
- A direction with a whole number of cells needs the key when the box stands half a cell off in the frame, or when a rim of a box below lies on one of its half cell lines, such as a 3x1 box on two 1.5x1 boxes.

A box rests on a ridge, 3 mm above the surface, when it stands half a cell off in the frame in a direction with a whole number of cells and has no grooves at half cell pitch in that direction.

Examples of empty boxes that do not stay seated, as measured on the meshes:

- A 1x1 or 1x2 box in a corner of a 2x3 box.
- A 1x1 box at the side of a 2x3 box, in its middle row.
- A 1x1 box in the middle of a 3x3 box, which drops in.
- A 2x1 box on one 1x1 box, with half of its width past the support on one side.

A 2x1 box in the middle row of a 2x3 box, with rims under two opposite sides only, or at its end, with rims under three sides, stays level but can slide.

When a small box under a corner of a 2x3 box shifts towards the middle of the large box by more than about 0.1 mm, it can lift the large box by one 0.2 mm layer, and by more when it shifts further. This is the worst case for rigid boxes that do not move, and the first print has to show the real behaviour.

The frame leaves a clearance of 0.35 mm between a ridge and the outer edge of a box.

## Examples

[examples/first_test.toml](examples/first_test.toml) is a small first print. It has a 4x4 frame and these boxes:

- 1x1 boxes of 1 unit in all four combinations of floor and wall.
- A 1x1 box of 2 units with 1.2 mm walls and half pitch grooves, and a 1x1 box of 3 units with 1.2 mm walls.
- 2x3 boxes of 1 unit: flat 1.2, ribbed 1.2 and ribbed 0.8.
- A 0.5x1 box of 1 unit.

Check that the boxes drop into the frame freely, stand flat and keep their corners down. Compare the floor designs and the wall thicknesses. Stack 1+1 units against the 2 unit box, and 1+2 against the 3 unit box. Check that each upper box rests on the rim without rocking and that the stacks end at the same height.

Also stand a 2x3 box on small boxes in the frame, for example on four 1x1 boxes of 1 unit under its corners. See whether the 2x3 boxes need more clearance in the frame. If they do, make the ridge of the frame narrower and keep the foot of the box, because the outer edge of a box also sets its height in a stack.

[examples/full_set.toml](examples/full_set.toml) is a fuller set to try the stack. It has a 4x4 frame, 1x1 boxes of 1, 2, 3 and 4 units, and boxes of other sizes: 0.5x1, 1.5x1, 2x1 and 3x2. Compare the heights of the stacks listed in [Stacking](#stacking).

The exported meshes of the 2x3 boxes of 1 unit have these volumes:

| Floor and wall | Volume |
|---|---|
| Flat, 1.2 mm | 68.0 cm³ |
| Ribbed, 1.2 mm | 27.2 cm³ |
| Ribbed, 0.8 mm | 23.2 cm³ |

The flat box uses less filament than its volume suggests, because its thick floor is printed with infill.

The inner height of a box of 1 unit depends on its floor. Each further unit adds 20 mm.

| Floor | To the rim | Under a stacked box |
|---|---|---|
| Flat | 18.8 mm | 15.8 mm |
| Ribbed, between the ribs | 22.0 mm | 19.0 mm |

## Not proven

No print has confirmed the following:

- Whether the corners of the boxes lift from the plate.
- Whether a line shows on the outside where the walls start.
- The fit of a box in the frame and on another box.
- The seat of a box on the rim chamfer of the box below.
- Possible sag of the groove ceilings. Where grooves cross, a ceiling has room for a 5.2 mm circle. Where a groove meets the outside, the edge of its ceiling is 10.4 mm long.

## Credits

- [Assortment boxes](https://www.youtube.com/watch?v=VntGnLuwoeY) by Alexandre Chappel: the inspiration
