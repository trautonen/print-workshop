# Modeling rules

How the code of a project in `projects/` or `private/` is laid out.

These rules come from build123d's own guidance (work in 2D before 3D, fillet late, derive dimensions from parameters, choose the origin first) and from experience with printed parts.

## Files

A project starts as one file with its sections in the order below. It becomes a package when it has several distinct parts or passes about 400 lines.

```
src/sd_card_box/
    __init__.py
    parameters.py     every dimension, with its source
    body.py           one module per printed part
    lid.py
    latch.py          parts that only work together share a module
    assembly.py       build(): puts the parts together
```

Imports go one way: `assembly` uses parts, parts use `parameters`. Parts never import each other. A dimension that two parts share lives in `parameters.py`.

## What `build` returns

```python
def build() -> Model:
    return Model(
        parts=[
            Part("body", build_body()),
            Part("lid", build_lid(), print_rotation=(180, 0, 0), inlays={"icon": build_lid_icon()}),
        ],
        hardware=[Hardware("sd card", build_sd_card())],
    )
```

A parametric project takes its Pydantic model as the first argument: `build(config: BoxConfig)`.

A project whose parts depend on the size of the printer adds a parameter named `printer`, for example `build(config: BoxConfig, printer: Printer)`. It gets the printer named by `--printer` on `workshop build` or `workshop check`, or else the one the local settings choose. No project assumes a certain printer.

- Parts are modeled where they sit in the assembly. `print_rotation` turns each one onto the plate.
- `inlays` are the bodies that can print in a second colour.
- `hardware` holds cards, devices and other things that aren't printed. They appear in `assembly.step` for interference checks. They are never exported for printing or checked by `workshop check`.
- `xy_scale` enlarges a part in X and Y for filament shrinkage. `seam` paints where the seam goes. `bodies` states how many separate bodies the mesh has, if it is not one.
- `joints` lists the screws that hold parts together, see [Screw joints](#screw-joints).
- `Model`, `Part` and `Hardware` come from `workshop.model`. `workshop build` and `workshop check` do all exporting and checking.

## Rules

1. *Parameters.* Every dimension is a named value in millimetres. A comment gives its source: measured, a standard, the hardware, or a printed fit test. Values that follow from others are calculated, not typed again.
2. *Fits.* A clearance comes from a named fit in `hardware/fits.toml`, is stated per side, and is never added silently to a nominal size. If no fit is right, it is its own parameter with a comment that says why.
3. *Two kinds of values.* Options that a user may change go in the Pydantic model with limits. Values that must stay fixed, such as the Gridfinity standard, are constants.
4. *Impossible combinations* stop the build before any geometry is made. The message says what to change.
5. *Coordinates.* The module's first lines state the origin and what X, Y and Z mean. The origin sits on a mating face or an axis of symmetry.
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

## Naming variables

Pattern: *what it belongs to*, then *feature*, then *dimension*. The name should be clear without its comment.

| Kind | Example | Rule |
|---|---|---|
| Fixed dimension | `LID_WALL_THICKNESS = 2.0` | Upper case, in `parameters.py`. Millimetres need no suffix. |
| Angle, count | `SHELF_UNDERSIDE_ANGLE`, `SD_SLOT_COUNT` | Degrees. Name other units: `SPRING_FORCE_NEWTONS`. |
| Round feature | `hinge_hole_diameter` | Say `diameter` or `radius`, never `size` or `d`. Prefer diameter, since that is what gets measured. |
| Clearance | `BUTTON_CLEARANCE_PER_SIDE` | Always `_PER_SIDE`, so nobody has to guess whether it is doubled. |
| Measured object | `SD_CARD_WIDTH`, `SD_SLOT_WIDTH` | The real object and the space for it have different names. The second is calculated from the first. |
| Position | `shelf_top_z`, `latch_center_x` | Ends in the axis. A distance does not: `shelf_depth`. |
| Extents | `width` X, `length` Y, `height` Z | The same meaning in every project. `depth` is how far a hole or pocket goes in, and `thickness` is a wall or plate. |
| Side | `left`, `right`, `front`, `back` | As seen from the front, with the front at negative Y. |
| Shape | `lid`, `hinge_hole`, `label_outline` | Named by what it is. `outline` is 2D. Not `part2`, `result` or `temp`. |
| Yes or no | `has_lip`, `is_insert` | Reads as a statement. |

A good parameter block shows source and derivation:

```python
HARDWARE = catalogue_for(__file__, Filament.PLA)

SD_CARD_WIDTH = 24.0  # From the SD Association specification.
SD_SLOT_WIDTH = HARDWARE.fitted(SD_CARD_WIDTH, "drop_in")
TONGUE_CLEARANCE_PER_SIDE = HARDWARE.clearance("push_together")
```

`fitted` adds the clearance on both sides, and `clearance` returns it for one side. Both come from `workshop.hardware`. When a fit prints too tight or too loose, correct it in `hardware/fits.toml`, not in the project.

Numbers may appear directly in code only when they are part of the geometry itself: `0`, `1`, `2 *` for both sides, `/ 2` for a centre, and 90 or 180 degrees.

## Common patterns

*Two parts that fit together* come from one outline function, so a change always reaches both:

```python
def tongue_outline(clearance_per_side: float = 0.0) -> Sketch:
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
plate = plate - screw_holes
```

### Screw joints

A joint is described once. Its holes, its screw in the assembly and its checks all come from that description:

```python
HARDWARE = catalogue_for(__file__, Filament.PETG)

lid_joint = Joint(
    name="lid left",
    catalogue=HARDWARE,
    screw=HARDWARE.screw("machine-button", diameter=3, length=14),
    at=Location((LID_SCREW_X, 0, LID_TOP_Z), (180, 0, 0)),  # On the lid's top, pointing down.
    head_part="lid",
    tip_part="body",
    nut=NutTrap(HARDWARE.nut(diameter=3), seat=11, slot=(0, -1, 0)),  # Pushed in from the front.
)
lid = lid - lid_joint.head_cut()
body = body - lid_joint.tip_cut()
model = Model(parts=[Part("lid", lid), Part("body", body)], joints=[lid_joint])
```

- A part that prints in several filaments takes the filament from its config, and calls `catalogue_for` in `build`.
- Without `nut`, the screw cuts its thread into a pilot hole. Only wood screws can do that.
- `workshop build` and `workshop check` report a screw, washer or nut that runs into plastic, a nut that can't be pushed in, a screw that is too short for its nut, a tip that comes out, less than 2.5 mm of plastic around a hole or nut, a head or nut with no plastic to rest on, and a head that a screwdriver can't reach. They also report hardware that runs into other hardware.
- Set `tip_may_show=True` when the tip may come out, for example with a nut that is pushed in along the screw.

### Edges

*Edges to round* are found by a named position:

```python
top_outer_edges = lid.faces().sort_by(Axis.Z)[-1].outer_wire().edges()
lid = chamfer(top_outer_edges, LID_EDGE_CHAMFER)
```

### Other patterns

- *Symmetric parts:* model one half or one feature, then `mirror` it. Don't type the coordinates twice.
- *Related values that travel together* go in a frozen dataclass, for example `Hinge(pin_diameter, knuckle_diameter, width)`.
- *Values calculated from a config* are properties on the shape's dataclass. They are not calculated again in each function.
- *Building a part* reads top to bottom: outer shape, hollow, added features, cuts, edge finishing.
- *Moving parts* take their position as an argument, for example `build_lid(open_angle=0)`, so both end positions can be checked for interference.
- *Variants* are parameters or config files. A copied module is never a variant, and old versions live in git.
- *A small test piece* for a critical fit imports the same outline functions as the real part.
