# Modelling rules

How the code of a project in `projects/` or `private/` is laid out.

These rules come from build123d's own guidance (work in 2D before 3D, fillet late, derive dimensions from parameters, choose the origin first) and from experience with printed parts.

## Files

Every project is a package from its first commit. `src/workshop/template/`, this document and every project follow one layout. A change to the layout changes all three together.

A module name is singular and names one subject. `parameters.py` is the exception.

```text
src/sd_card_box/
    __init__.py       empty
    parameters.py     every fixed value, with any source or reason, plus DEFAULT_, MIN_ and MAX_ limits
    config.py         Pydantic models for parametric projects only
    outline.py        helper shapes shared by several parts
    joint.py          screw joints that assembly passes to the parts they join
    body.py           one module per printed part
    lid.py
    latch.py          parts that only work together share a module
    assembly.py       build(): places the parts and returns Model, with no feature geometry
```

`config.py` takes its defaults and limits from `parameters.py`. Its models use `extra="forbid"` and `frozen=True`. The top model is named `<Project>Config`.

The `entry` in `project.toml` points at `<module>.assembly:build`.

The loader puts each project's `src/` on `sys.path`, and one process can build several projects. A top-level `parameters` module would be shared between projects through `sys.modules`. Keeping it inside the project's package gives it a distinct import name.

The dependency order is `parameters`, `config`, helper modules, part modules, then `assembly`. A module imports only from earlier layers. A part module may import helper modules but never another part module. Fixed values that two parts share live in `parameters.py`.

`joint.py` is a helper module. Its functions take the catalogue as an argument and return `Joint` objects. They make no geometry. Within the project, the module imports only from `parameters` and `config`. Every `Joint` lives there, also when both parts share one module such as `latch.py`.

## Module contents

Every module starts with a docstring. A module that makes geometry states its origin and what X, Y and Z mean in that docstring.

Contents follow this order:

1. Module docstring.
2. Imports.
3. Constants that are not dimensions, such as directions and alignments.
4. Types.
5. Public functions in the order that `assembly` calls them, with `check_*` before `build_*`.
6. Helpers below their first caller.
7. Lookup tables of functions.

A function named `check_*` stops with an error when it finds something wrong, and it does not return what it found. A Pydantic validator that raises is such a function, and it returns the value it validated. A function that returns the problems or results of a check has a noun name, such as `nut_problems`. The `check_*` functions that item 5 places before `build_*` are the ones that stop with an error.

A 3D result is typed `Shape`, imported from `build123d.topology`. A 2D outline is typed `Sketch`. Adding sketches gives a result typed `Compound | Wire`, and cutting sketches gives a result typed `Compound`. The return type of `offset` is `Curve | Sketch | Part | Compound`. None of these operations has a return type of just `Sketch`. Before returning or extruding such a result, rebuild it from its faces with `Sketch(outline.faces())`, as Gridfinity's `profile.as_sketch` does. This needs no cast. `Part` always means `workshop.model.Part`. Do not import build123d's `Part`, including under another name such as `Part as Solid`.

## What `build` returns

```python
def build() -> Model:
    """The body and its lid with an icon, and the SD card as hardware."""
    return Model(
        parts=[
            Part("body", build_body()),
            Part("lid", build_lid(), print_rotation=(180, 0, 0), inlays={"icon": build_lid_icon()}),
        ],
        hardware=[Hardware("sd card", build_sd_card())],
    )
```

A parametric project takes its Pydantic model as the first argument: `build(config: SdCardBoxConfig)`.

A project whose parts depend on the size of the printer adds a parameter named `printer`, for example `build(config: SdCardBoxConfig, printer: Printer)`. It gets the printer named by `--printer` on `workshop build`, `workshop check`, `workshop render` or `workshop slice`, or else the one the local settings choose. No project assumes a certain printer.

- Parts are modelled where they sit in the assembly. `print_rotation` turns each one onto the plate. A part printed separately and fitted afterwards, such as Gridfinity's label insert, may be modelled where it sits and then moved by the assembly to its own origin for printing. Export lowers each part only in Z, so a part left where it sits would also be offset on the plate in X and Y. Such a part therefore does not appear in its fitted position in `assembly.step`.
- `inlays` are the bodies that can print in a second colour.
- `hardware` holds cards, devices and other things that are not printed. They appear in `assembly.step` for interference checks and are never exported for printing. The joint checks also test the screws, nuts and washers of joints, see [Screw joints](#screw-joints).
- `xy_scale` enlarges a part in X and Y for filament shrinkage. `seam` is a function that returns the strokes of the painted seam, a list of `SeamStroke` from `workshop.model`, for example `[SeamStroke(mask, line=points)]`. A stroke paints the whole triangles that `mask` names or, with a `line`, a narrow strip along it on those triangles. The function gets the vertices and triangles of the body as it stands on the plate, before `xy_scale`, and `line` uses the same coordinates. `bodies` states how many separate bodies the mesh has, if it is not one.
- `brim_ears` paints brim ears (mouse ears), for example `brim_ears=BrimEars(diameter=12, gap=0.05)` with `BrimEars` from `workshop.model`. `diameter` is the diameter of each ear, from 5 to 20 mm. `gap` is the optional distance between the ear and the object, from 0 to 2 mm. The ears go on the outermost corners that touch the plate. A rounded corner has its ear in the middle of its arc. Sharp corners within about 2 mm of each other share one ear. A turn below 25 degrees is no corner. An outline without corners, such as a circle or a slot, gets four ears in the diagonal directions. A part that stands on an edge or a point stops the build. The export also writes [object settings](#object-settings-in-bambu-projects) for the ears.
- `bridge_direction` sets the direction of the lines in external bridges. Its one value, `BridgeDirection.DIAGONAL` from `workshop.model`, is 45 degrees from X on the plate, after `print_rotation`. The export writes it as an [object setting](#object-settings-in-bambu-projects).
- `wall_generator` sets the wall generator that slices the part. Its one value is `WallGenerator.ARACHNE` from `workshop.model`. Without it, the process preset decides. The export writes it as an [object setting](#object-settings-in-bambu-projects).
- `layer_height` and `first_layer_height` are the heights in mm with which `workshop check` measures the largest overhang and `workshop slice` slices the part. `layer_height` defaults to 0.2 mm, and `first_layer_height` defaults to the same as `layer_height`. `layer_height` is at least 0.001 mm, the accuracy of the meshes, and both commands refuse a smaller one. A parametric project may fill them from its config. They are not written into the Bambu project, so the user sets the layer height in the slicer. `workshop slice` takes the process profile that the printer file lists with the closest layer height as the base, and refuses a `layer_height` outside the limits of the machine profile. [Walls and overhangs](../README.md#walls-and-overhangs) in the README describes the measure, and [Slices](../README.md#slices) describes the slicing.
- `filament` is the filament of the part, a `Filament` from `workshop.filament`. It defaults to `Filament.PLA`. It only affects `workshop slice`, which slices the part with the filament profile for it. A parametric project may fill it from its config. It is not written into the Bambu project, so the user chooses the filament in the slicer.
- `joints` lists the screws that hold parts together, see [Screw joints](#screw-joints). `build` passes each `Joint` to the build functions of both parts it joins and lists the same objects in `joints`. The checks test the holes that the parts cut.
- `Model`, `Part` and `Hardware` come from `workshop.model`. The `workshop` commands do all exporting, checking and rendering, so project code does none of it.

## Object settings in Bambu projects

An exported 3MF file describes only its own parts: their names, shapes, painted seams, painted brim ears and object settings. It contains no G-code and no printer, filament or process presets, and it does not affect other parts on the plate. It opens in Bambu Studio without errors or warnings, except the general notice that the file is not from Bambu Lab.

Before adding a setting, check that the file still opens in Bambu Studio and slices well. Describe the setting and the reason for it in this section.

The export writes these object settings into a Bambu project:

- `brim_type = brim_ears`, on an object with painted ears.
- `brim_object_gap`, on an object with painted ears when the part gives a `gap`. A smaller gap makes the ear hold better and makes it harder to remove. Without a `gap`, the process preset decides.
- `bridge_angle = 45`, on an object whose part gives a `bridge_direction`. The lines of external bridges run at 45 degrees on the plate. Grooves can run in two directions, such as those between the feet of a box. Wherever Bambu Studio bridges such a groove, the lines cross it diagonally, in both groove directions. Without the setting, Bambu Studio chooses one direction itself, which can run along some of the grooves. The angle does not follow a turn of the object in Bambu Studio, so only quarter turns keep the lines diagonal to the grooves.
- `wall_generator = arachne`, on an object whose part gives a `wall_generator`. Bambu Studio prints the walls of the object with Arachne as whole loops. It does so also when the process preset is set to Classic. In a storage grid box, for example, Classic fills the middle of 1.2 mm walls with separate pieces, along the sides and in the corners. With 0.8 and 1.2 mm walls, it also splits the top layer of that box's rim at the corners.

Bambu Studio keeps these settings when it opens the 3MF file as a project. It drops them when the file is added to a project that is already open and, when several files are opened at once, for all files but the first.

## Rules

1. *Parameters.* Every dimension is a named value in millimetres. A constant has a comment when it has a source (a measurement, a standard, the catalogue or a printed fit test) or a reason that helps a reader. A plain design value needs no comment. A section comment may give the source for the values under it. Values that follow from others are calculated, not typed again.
2. *Fits.* A clearance comes from a named fit in `hardware/fits.toml`, is stated per side, and is never added silently to a nominal size. `uv run workshop hardware fits` lists the named fits. When a named fit is right for a clearance, do not type the clearance into a project. When no named fit is right, the clearance is its own parameter with a comment that says why. Every screw size comes from `hardware/`. Never type a screw size into a project.
3. *Two kinds of values.* Options that a user may change go in the Pydantic model with limits. Values that must stay fixed, such as the Gridfinity standard, are constants in `parameters.py`. That file also holds the `DEFAULT_`, `MIN_` and `MAX_` values that `config.py` uses.
4. *Impossible combinations* stop the build before any geometry is made. The message says what to change.
5. *Coordinates.* The origin sits on a mating face or an axis of symmetry. Document it as described in [Module contents](#module-contents).
6. *One function per feature*, named after it: `build_lid`, `hinge_hole`, `label_shelf`. A function takes values and returns a shape. It does not change shared state.
7. *No side effects.* Importing a module or calling `build` writes no files and prints nothing.
8. *2D first.* Draw the profile, then extrude or revolve it. Round corners in 2D where possible.
9. *3D fillets and chamfers last*, because they fail most often and change the edges that later steps select.
10. *Choose edges by geometry* (position, direction, type), never by index in an unsorted list.
11. *Cutting shapes overshoot* the surface they cut, so no zero-thickness skin remains.
12. *build123d algebra mode* (`body - hole`) everywhere, with explicit imports. Modules of one project import each other with relative imports.
13. *Reuse.* Move a helper to `src/workshop/` when a second project needs it, not before.
14. *Reference meshes* are for measuring and comparing. A part is not built from one, unless the project's README says so.
15. *Trust the exported mesh, not only the shape.* build123d has reported a valid solid whose exported mesh had holes.
16. *Read the measures.* `workshop check` reports the thinnest wall and the largest overhang in one layer of each part, both as information. Compare them with the values the part is meant to have. The [README](../README.md#walls-and-overhangs) lists what the measures cannot see.
17. *Look at a fit* in a cut with `uv run workshop render <project> --section <axis>=<position>`. Compare the gap with the clearance that the fit is meant to have. The [README](../README.md#cuts) says what the gap covers.
18. *Look at the sliced layers* of a part with bridges, overhanging walls or painted seams. The check is optional. `workshop slice` needs Docker and uses the machine profile and the plate that the printer file names. From the same file, it takes the filament profile that the filament of the part selects and the process profile that the layer height of the part selects. Look at its images, because a bridge without a warning can still fail in print. [Slices](../README.md#slices) in the README has the details.

## Naming variables

Pattern: *what it belongs to*, then *feature*, then *dimension*. The name should be clear without its comment.

Use these terms with one meaning:

- `plate` is the printer's build plate. `baseplate` is the Gridfinity base.
- `hardware` is the non-printed objects in an assembly. `catalogue` is the sizes and fits from `hardware/`. One catalogue file, `hardware/sizes.toml`, covers screws, nuts and washers.
- `label` is a printed label. Names that the slicer shows end in `_name`.
- The cut overshoot is `CUT_OVERSHOOT`.
- Names use British spelling for centre, except where they match build123d, such as `Align.CENTER`. Project names follow forms such as `centre_x`, `SLIDER_CENTRE_X` and `magnet_centres`.
- The project model key is `config` in `project.toml`.
- Gridfinity uses the `baseplate` table and `widened` keys.
- A joint's nut trap is `Joint.nut_trap`.
- The publish-check configuration key is `allowed_emails`.

Examples use the current API field names.

| Kind | Example | Rule |
|---|---|---|
| Fixed dimension | `LID_WALL_THICKNESS = 2.0` | Upper case, in `parameters.py`. Millimetres need no suffix. |
| Angle, count | `SHELF_UNDERSIDE_ANGLE`, `SD_SLOT_COUNT` | Degrees. Name other units: `SPRING_FORCE_NEWTONS`. |
| Round feature | `hinge_hole_diameter` | Say `diameter` or `radius`, never `size` or `d`. Prefer diameter, since that is what gets measured. |
| Clearance | `BUTTON_CLEARANCE_PER_SIDE` | Always `_PER_SIDE`, so nobody has to guess whether it is doubled. A total gap is a `margin`. |
| Measured object | `SD_CARD_WIDTH`, `SD_SLOT_WIDTH` | The real object and the space for it have different names. The second is calculated from the first. |
| Position | `shelf_top_z`, `latch_centre_x` | Ends in the axis. A distance does not: `shelf_depth`. |
| Extents | `width` X, `length` Y, `height` Z | The same meaning in every project. `depth` is how far a hole or pocket goes in. `thickness` is a wall or plate. |
| Side | `left`, `right`, `front`, `back` | As seen from the front, with the front at negative Y. |
| Shape | `lid`, `hinge_hole`, `label_outline` | Named by what it is. `outline` is 2D. Not `part2`, `result` or `temp`. |
| Yes or no | `has_lip`, `is_insert` | Reads as a statement. |

A good parameter block shows source and derivation:

```python
CATALOGUE = catalogue_for(__file__, Filament.PLA)  # Fits for PLA from hardware/.

SD_CARD_WIDTH = 24.0  # From the SD Association specification.
SD_SLOT_WIDTH = CATALOGUE.fitted(SD_CARD_WIDTH, "drop_in")  # The drop_in fit.
TONGUE_CLEARANCE_PER_SIDE = CATALOGUE.clearance("push_together")  # The push_together fit.
```

`fitted` adds the clearance on both sides, and `clearance` returns it for one side. Both come from `workshop.hardware`. When a fit prints too tight or too loose, correct it in `hardware/fits.toml`, not in the project.

Numbers may appear directly in code only when they are part of the geometry itself: `0`, `1`, `2 *` for both sides, `/ 2` for a centre, and 90 or 180 degrees.

## Common patterns

*Two parts that fit together* come from one outline function, so a change always reaches both:

```python
def tongue_outline(clearance_per_side: float = 0.0) -> Sketch:
    """The outline of the tongue, grown by `clearance_per_side` for its slot."""
    return RectangleRounded(
        TONGUE_WIDTH + 2 * clearance_per_side,
        TONGUE_LENGTH + 2 * clearance_per_side,
        TONGUE_CORNER_RADIUS + clearance_per_side,
    )


tongue = extrude(tongue_outline(), TONGUE_HEIGHT)
slot = extrude(tongue_outline(TONGUE_CLEARANCE_PER_SIDE), TONGUE_HEIGHT + SLOT_EXTRA_DEPTH)
```

*Repeated features* are made once and placed many times. Collect the cuts and subtract them together:

```python
screw_holes = [location * screw_hole for location in GridLocations(SCREW_SPACING_X, SCREW_SPACING_Y, 2, 2)]
body = body - screw_holes
```

### Screw joints

A joint is described once in `joint.py`. Its holes, its screw in the assembly and its checks all come from that description. Each part cuts its own hole. `assembly.py` passes the joint to both parts and to `Model`.

The following example shows the joint and its cuts by module in a box whose filament comes from its config. Dimensions and positions come from `parameters.py`, which has no `CATALOGUE` constant in this variant.

In `joint.py`:

```python
"""Screw joints between the lid and body."""

from build123d import Location

from workshop.hardware import Catalogue
from workshop.joint import Joint, NutTrap

from .parameters import LID_SCREW_X, LID_TOP_Z


def lid_left_joint(catalogue: Catalogue) -> Joint:
    """The screw joint between the lid and body on the left."""
    return Joint(
        name="lid left",
        catalogue=catalogue,
        screw=catalogue.screw("machine-button", diameter=3, length=14),
        at=Location((LID_SCREW_X, 0, LID_TOP_Z), (180, 0, 0)),  # On the lid's top, pointing down.
        head_part="lid",
        tip_part="body",
        nut_trap=NutTrap(catalogue.nut(diameter=3), seat=11, slot=(0, -1, 0)),  # Pushed in from the front.
    )
```

In `lid.py`:

```python
"""The lid and its screw cuts.

The origin is at the centre of the body's top face, where the lid rests.
X is the width, Y is the length with the front at negative Y, and Z is the height.
The lid's top is at LID_TOP_Z.
"""

from build123d import Align, Box, Pos
from build123d.topology import Shape

from workshop.joint import Joint

from .parameters import LID_LENGTH, LID_THICKNESS, LID_TOP_Z, LID_WIDTH


def build_lid(joint: Joint) -> Shape:
    """The lid with its screw head recess and clearance hole."""
    lid = Pos(0, 0, LID_TOP_Z) * Box(
        LID_WIDTH, LID_LENGTH, LID_THICKNESS, align=(Align.CENTER, Align.CENTER, Align.MAX)
    )
    return lid - joint.head_cut()
```

In `body.py`:

```python
"""The body and its screw cuts.

The origin is at the centre of the body's top face, where the lid rests.
X is the width, Y is the length with the front at negative Y, and Z is the height.
The body lies below z = 0.
"""

from build123d import Align, Box
from build123d.topology import Shape

from workshop.joint import Joint

from .parameters import BODY_HEIGHT, BODY_LENGTH, BODY_WIDTH


def build_body(joint: Joint) -> Shape:
    """The body with its screw hole and nut trap."""
    body = Box(BODY_WIDTH, BODY_LENGTH, BODY_HEIGHT, align=(Align.CENTER, Align.CENTER, Align.MAX))
    return body - joint.tip_cut()
```

In `assembly.py`:

```python
"""The lid and body assembly with its shared screw joint."""

from workshop.hardware import catalogue_for
from workshop.model import Model, Part

from .body import build_body
from .config import SdCardBoxConfig
from .joint import lid_left_joint
from .lid import build_lid


def build(config: SdCardBoxConfig) -> Model:
    """The lid and body with their shared screw joint."""
    catalogue = catalogue_for(__file__, config.filament)
    lid_joint = lid_left_joint(catalogue)
    return Model(
        parts=[
            Part("lid", build_lid(lid_joint), filament=config.filament),
            Part("body", build_body(lid_joint), filament=config.filament),
        ],
        joints=[lid_joint],
    )
```

- A project with one filament has a `CATALOGUE` constant in `parameters.py`, as in the parameter block above. A project whose filament comes from its config calls `catalogue_for` in `build` in `assembly.py`. It passes the catalogue to `joint.py` and to every part that needs a fit. It passes the filament to every `Part`, with or without a fit. Joint functions take the catalogue as an argument in both cases.
- Without `nut_trap`, the screw cuts its thread into a pilot hole. Only wood screws can do that.
- `workshop build` and `workshop check` report a screw, washer or nut that runs into plastic, a nut that cannot be pushed in, a screw that is too short for its nut, a tip that comes out, less than 2.5 mm of plastic round a hole or nut, a head or nut with no plastic to rest on, and a head that a screwdriver cannot reach. They also report hardware that runs into other hardware.
- Set `tip_may_show=True` when the tip may come out, for example with a nut that is pushed in along the screw.

### Edges

*Edges to round* are found by a named position:

```python
top_outer_edges = lid.faces().sort_by(Axis.Z)[-1].outer_wire().edges()
lid = chamfer(top_outer_edges, LID_EDGE_CHAMFER)
```

### Other patterns

- *Symmetric parts:* model one half or one feature, then `mirror` it. Do not type the coordinates twice.
- *Related values that travel together* go in a frozen dataclass, for example `Hinge(pin_diameter, knuckle_diameter, width)`.
- *Values calculated from a config* are properties on the shape's dataclass. They are not calculated again in each function.
- *Building a part* reads top to bottom: outer shape, hollow, added features, cuts, edge finishing.
- *Moving parts* take their position as an argument, for example `build_lid(open_angle=0)`, so both end positions can be checked for interference.
- *Variants* are parameters or config files. A copied module is never a variant, and old versions live in git.
- *A small test piece* for a critical fit imports the same outline functions as the real part.

## Project README

Sections follow this order:

1. Title and purpose, with the build command.
2. Config, for parametric projects only. Use a table with `Key`, `Default` and `Meaning` columns. Every meaning says what the value is, its unit and what it is measured from.
3. Print settings. Use plain bullets with one fact each, in this order: filament, nozzle and layer height, print position, supports, brim, walls and infill, then what the `.3mf` file sets.
4. Assembly, including the hardware.
5. Project-specific sections. Give each longer explanation, such as seams, brim ears or stacking, its own section here and not in Print settings.
6. Examples, for parametric projects only. List each example file with one line on what it shows.
7. Credits, in the form `[Name](link) by Author, licence: what was taken from it`. Leave out the licence when the source was only an inspiration.

A project README has no test prints, fit tests, remarks that something is not proven, or lists of what to check on a print or in the slicer preview. These belong in the pull request. `fit-test-plate` is exempt only from the part about fit tests, because testing fits is its purpose.

A project README names no printer and states facts such as the required plate size instead.
