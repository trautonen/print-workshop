"""Baseplate tiles, boxes and label inserts for one drawer.

The parts overlap in the assembly: every box and label is centred on the origin, and the tiles sit where they are in
the plate, with the plate's front left corner on the origin. X is the drawer's width, Y its depth and Z points up.
"""

from functools import partial

from build123d import Pos

from workshop.model import Model, Part
from workshop.projects import Filament

from .baseplate import build_tile, plate_tiles
from .box import build_box, check_box
from .box_shape import BoxShape
from .cells import Base
from .config import DrawerConfig
from .label_insert import build_label
from .parameters import FILAMENT_SHRINK
from .seam import seam_mask


def build(config: DrawerConfig) -> Model:
    base = Base.from_config(config.base)
    shapes = [
        BoxShape.from_config(number, box, base, config.base.filament) for number, box in enumerate(config.box, start=1)
    ]
    for shape in shapes:
        check_box(shape)
    tiles = [
        Part(f"tile_{number}", build_tile(base, columns, rows))
        for number, (columns, rows) in enumerate(plate_tiles(base), start=1)
    ]
    boxes = [box_part(number, shape, base) for number, shape in enumerate(shapes, start=1)]
    labels = [
        label_part(number, shape, shape.label)
        for number, shape in enumerate(shapes, start=1)
        if shape.is_insert and shape.label
    ]
    return Model(parts=[*tiles, *boxes, *labels])


def box_part(number: int, shape: BoxShape, base: Base) -> Part:
    tag = filament_tag(shape.filament)
    body, text = build_box(shape, base)
    return Part(
        f"box_{number}_{shape.filament}",
        body,
        inlays={} if text is None else {f"text {tag}": text},
        title=f"{shape.name} {tag}",
        body_label=f"box {tag}",
        xy_scale=filament_scale(shape.filament),
        seam=partial(seam_mask, width=shape.width, length=shape.length),
    )


def label_part(number: int, shape: BoxShape, label: str) -> Part:
    """The label insert of a box, with its face on z = 0. It prints face down."""
    tag = filament_tag(shape.label_filament)
    body, text = build_label(shape, label)
    bounds = body.bounding_box()
    centre = Pos(0, -(bounds.min.Y + bounds.max.Y) / 2, -shape.shelf_top)
    return Part(
        f"label_{number}_{shape.label_filament}",
        centre * body,
        print_rotation=(0, 180, 0),
        inlays={f"text {tag}": centre * text},
        title=f"{shape.name} label {tag}",
        body_label=f"label {tag}",
        xy_scale=filament_scale(shape.label_filament),
    )


def filament_scale(filament: Filament) -> float:
    """X and Y scale that makes a part of this filament print at the size of the model."""
    return 1 + FILAMENT_SHRINK[filament] / 100


def filament_tag(filament: Filament) -> str:
    return f"({filament.upper()})"
