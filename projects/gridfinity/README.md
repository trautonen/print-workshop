# Gridfinity

Baseplates for a rectangular area of any size or with a given number of cells, and boxes and labels that fit them. One config file describes a baseplate and its boxes:

```sh
uv run workshop build gridfinity --config projects/gridfinity/examples/widened_cells.toml
```

A baseplate either fills a rectangular area or has a given number of 42 mm cells. A baseplate for an area widens one outer column and row by the leftover space. Both kinds are split into tiles that fit the printer. The tiles of a normal baseplate lock together. `floor = "open"` makes a shallow baseplate, which is a frame without a floor, and the pins between its tiles only position them.

## Config

An option is refused when the rest of the config leaves it unused, such as `text_height` on a box without a label. This also holds when the option is set to its default value, so leave the key out. `label_shelf = false` on a box without a label is accepted and only states that the box has no shelf.

One key applies to the whole config. Put it above `[baseplate]`, because TOML assigns a key below a table heading to that table:

| Key | Default | Meaning |
|---|---|---|
| `nozzle_diameter` | `0.4` | Diameter in mm of the nozzle that the boxes are printed with: `0.4` or `0.2`. It is one value for all boxes of the config, and it is refused when the config has no box |

`[baseplate]` describes the baseplate:

| Key | Default | Meaning |
|---|---|---|
| `area` | none | Width in X and length in Y, in mm, of the space for the baseplate, such as the inside of a drawer or a box. Exactly one of `area` and `grid` must be set |
| `grid` | none | Columns in X and rows in Y, as whole numbers of 42 mm cells: `[3, 3]` makes a baseplate of 126 by 126 mm. Exactly one of `area` and `grid` must be set |
| `widened` | `["right", "back"]` | Sides where the cells are widened by the leftover space: `"left"` or `"right"`, and `"front"` or `"back"`. Without a side in one direction, the leftover space there stays empty. A side that you set in a direction without leftover space is refused. The key is refused with `grid` |
| `margin` | `0.5` | Total amount in mm by which the baseplate is smaller than `area` in each direction. Half of it is left free on each side. The key is refused with `grid` |
| `magnets` | `"none"` | `"corners"` makes magnet holes in every cell of the plate and in the outer corners of the boxes. `"all"` makes them in all corners of every cell of a box. `"corners"` and `"all"` need `floor = "solid"` |
| `floor` | `"solid"` | `"solid"` makes a normal baseplate. Its floor has an opening in the middle of every cell, which saves filament, so that a ring of floor remains under the edge of each box foot. With magnets, a pad also remains round each magnet. `"open"` makes a shallow baseplate: a frame of the ridges only, without a floor, in which the boxes stand on the surface below. The frame is 4.4 mm high from that surface, instead of the 7.25 mm of a normal baseplate without magnets. `"open"` is refused when `magnets` is not `"none"` |
| `filament` | `"pla"` | `"pla"` or `"petg"`. `workshop slice` slices the baseplate tiles with it, and it is the filament of the boxes that set none of their own. PETG boxes and labels are made 0.8 % larger in X and Y, because PETG shrinks more than PLA. The baseplate tiles are not scaled. The 0.8 % is a published starting value that no print has measured yet |
| `brim_ear_diameter` | none | Diameter in mm, from 5 to 20, of the painted brim ears, which help when corners lift from the plate. The ears go on the outermost corners of each tile that touch the plate. Without the key there are no ears. After printing, cut the ears off each tile before you use the baseplate or join its tiles, because the ears reach past the outline of the tile. On a shallow tile, an ear can also cover part of the open cell at the corner. Cut this part off as well, so that the box can stand on the surface below. `workshop check` does not count the ears, and each ear reaches up to half its diameter past the outline, so the tile plus one ear diameter must fit the plate in X and Y. Tiles are split without room for the ears. For example, on the 256 mm plate of the X2D, `grid = [6, 6]` makes one 252 mm tile whose 12 mm ears reach past the plate, and `grid = [5, 5]` leaves room |
| `brim_ear_gap` | none | Distance in mm, from 0 to 2, between each ear and the tile. A smaller gap holds better and makes the ear harder to remove. Without the key, the process preset in the slicer decides. Needs `brim_ear_diameter` |

Each `[[box]]` makes one box:

| Key | Default | Meaning |
|---|---|---|
| `size` | required | Cells in X, cells in Y, and height in units of 7 mm. The box must fit the baseplate |
| `name` | `box 1`, `box 2`, ... | Name in the slicer |
| `widened` | none | `"x"`, `"y"` or `"both"`: the box covers the widened column, row or corner. Needs leftover space in that direction and a side in `baseplate.widened` for it: `"left"` or `"right"` for x, `"front"` or `"back"` for y. `"both"` needs the two conditions in x and in y. A baseplate with `grid` has no leftover space |
| `stacking_lip` | `true` | Lip that another box stands on |
| `label` | none | Text, with symbols such as `{screw socket hex}`, `{nut}` and `{washer}` |
| `label_shelf` | `true` with a label | Shelf at the back that carries the label |
| `label_style` | `"inlay"` | `"inlay"` puts the text in the shelf. `"insert"` makes a separate label that snaps into the shelf. Needs a shelf |
| `label_filament` | the box's filament | Filament of a separate label. `workshop slice` slices the label with it. Needs a label with `label_style = "insert"` |
| `shelf_depth` | `12` | How far the label shelf reaches forward, in mm. It is measured from the inner face of a 1.2 mm back wall, whatever `wall` is. The height of the box limits the depth, see [Labels](#labels). A shelf that would reach the stacking lip at the front, or the front wall without a lip, is refused. Needs a shelf |
| `text_height` | `5` | Height of the capitals in mm, at least 3. Needs a label |
| `wall` | `1.2` | Thickness of the box walls in mm, from 0.8 to 2.0: a whole multiple of `nozzle_diameter`, so it goes in steps of 0.4 mm or 0.2 mm |
| `filament` | the baseplate's filament | `"pla"` or `"petg"`. `workshop slice` slices the box with it |
| `brim_ear_diameter` | none | Diameter in mm, from 5 to 20, of the painted brim ears, which help when corners lift from the plate. The ears go on the outermost corners of the box that touch the plate. A label insert gets no ears. Without the key there are no ears. After printing, cut the ears off the box before you put it in the baseplate, because the ears reach past the feet of the box and it does not stand properly in its cells. `workshop check` does not count the ears. An ear reaches up to half its diameter past the outline, so the box plus one ear diameter must fit the plate in X and Y |
| `brim_ear_gap` | none | Distance in mm, from 0 to 2, between each ear and the box. A smaller gap holds better and makes the ear harder to remove. Without the key, the process preset in the slicer decides. Needs `brim_ear_diameter` |

A screw symbol is `{screw <head> <drive>}`. Heads are `button`, `socket`, `countersunk`, `pan`, `flange` and `hex`. Drives are `hex`, `torx`, `phillips`, `pozidriv`, `slot` and `square`. A hex head takes no drive.

## Print settings

- 0.4 mm nozzle by default. A config whose boxes are printed with a 0.2 mm nozzle sets `nozzle_diameter = 0.2`, and a config without boxes leaves the key out. Walls are whole multiples of the nozzle diameter. Labels are whole numbers of 0.4 mm lines for both nozzles, so a label insert has the same size for both.
- Boxes print as they stand, labels face down. Neither needs supports.
- Print boxes at 0.2 mm layers and label inserts at 0.08 mm layers with a first layer of 0.16 mm. The snap of a label insert is made for these layer heights and a 0.4 mm nozzle. A 0.2 mm nozzle cannot print 0.2 mm layers, and the snap is not set for boxes printed with it.
- Give the text of a box or label its own filament for a second colour.
- The seam is painted along the back corners of each box.
- The `.3mf` file of every box with more than one foot sets the direction of the lines in external bridges to 45 degrees on the plate, diagonal to the grooves between the feet. Bambu Studio keeps this setting only when the file is opened as a project, not when it is added to a project that is already open. When several files are opened at once, it keeps the setting only for the first one.

## Assembly

The tiles of a normal baseplate lock together with their dovetail connectors.

The tiles of a shallow baseplate have guidance pins, which only position them and do not hold them together. The pins point right and back, and the slots for them are open below. Start with the front left tile, and lower each next tile from above onto the pins. Shallow tiles do not lie level with normal ones.

Joined tiles of both kinds have a gap of 0.1 mm between them. The gap is intended: it leaves room for extra width in the print, so the cells stay on the 42 mm grid from one tile to the next. A box stands with its flat feet on the floor of the cells, or on the surface below in a shallow baseplate. The 45 degree chamfers of the feet and the cells do not touch. A label insert snaps into its shelf: put its back edge in first, then press its front down on both sides of the tab. The tab lifts the label out.

Hardware: one magnet per hole when `magnets` is `"corners"` or `"all"`. The magnet is 6 mm in diameter and 2 mm high, as the Gridfinity specification gives it. The hole is 6.5 mm in diameter and 2.4 mm deep, as in Gridfinity Rebuilt. That leaves 0.25 mm of clearance on each side of the magnet and two 0.2 mm layers below it.

## Labels

Text uses Roboto Condensed Bold, which is in `src/workshop/font/` with its license. `text_height` is the height of the capitals. The build refuses a character that the font cannot draw and names it. A pair of curly brackets always encloses a symbol name, so text such as `{M3}` cannot be printed in curly brackets. On a 1x1 box, a shelf has about 35 mm of room for text at the default `wall`. A label insert has 33.8 mm on a 1x1 box without widened cells and 75.8 mm on the widest label. A label insert is at most 78 mm wide, which is the size for a box 2 cells wide. On a wider box, the label sits in the middle of the shelf.

A label shelf needs a box of at least 3 height units, because a 2 unit box is too low for a shelf with printable text. At 3 units the deepest shelf is 12.2 mm for `"inlay"` and 12 mm for `"insert"`, and the underside of the shelf runs into the rounded floor.

The following is about depth at the default `shelf_depth` and the default 5 mm `text_height`. On an inlay shelf, capitals, digits, accented letters, descenders, round and square brackets, single curly brackets and symbols fit, also together. A few rare characters do not, such as some capitals with two stacked accents.

On a label insert, capitals, digits, common accented letters, descenders and symbols each fit on their own, and so does a single curly bracket. Round and square brackets need more depth, as do some combinations, such as a descender with an accent or a symbol. Such a label needs a smaller `text_height` or a deeper `shelf_depth`, and a deeper shelf for an insert needs a box of at least 4 height units. The build refuses any label that does not fit and says what to change.

`label_shelf = true` with `label_style = "insert"` and no `label` makes a box with an empty pocket. A label that you print later fits it when you make it for a box with the same `shelf_depth` and the same width in X. All boxes at least 2 cells wide take the same 78 mm label at the same `shelf_depth`.

## Credits

- [Gridfinity](https://www.youtube.com/watch?v=ra_9zU-mnl8) by Zack Freedman, MIT
- [Gridfinity Documentation](https://github.com/Stu142/Gridfinity-Documentation) by Stu142, CC BY-NC-SA 4.0: the profile of the baseplate socket
- [Gridfinity Rebuilt](https://github.com/kennetek/gridfinity-rebuilt-openscad) by Kenneth Hodson, MIT: the standard's other dimensions
- [Cullenect Labels](https://github.com/CullenJWebb/Cullenect-Labels) by Cullen J Webb, MIT: the snap-in label
- [GridFlock](https://github.com/yawkat/GridFlock) by Jonas Konrad, MIT or CC BY 4.0: the dovetail connectors between the tiles of a normal baseplate
- [FusionGridfinityGenerator](https://github.com/Le0Michine/FusionGridfinityGenerator) by Le0Michine, CC BY-NC-SA 4.0: the size of the gap between tiles
- [Roboto](https://github.com/googlefonts/roboto-2) by Google, Apache License 2.0: the font of the labels
