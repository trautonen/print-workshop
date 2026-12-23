"""Baseplate tiles, boxes and label inserts.

X is the width, Y the length and Z points up. The tiles lie next to each other as they are used, with the baseplate's
front left corner on the origin. The config does not say where a box stands on the baseplate, so every box and label is
centred on the origin. In assembly.step they are therefore all in the same place.
"""

from functools import partial

from build123d import Pos

from workshop.model import Model, Part
from workshop.printers import Printer

from .config import GridfinityConfig
from .gridfinity import (
    Base,
    BoxShape,
    box_seam,
    build_box,
    build_label,
    build_tile,
    check_box,
    filament_scale,
    filament_tag,
    plate_tiles,
    seam_mask,
)


def build(config: GridfinityConfig, printer: Printer) -> Model:
    base = Base.from_config(config.base)
    shapes = [BoxShape.from_spec(spec, base) for spec in config.box]
    for shape in shapes:
        check_box(shape)
    tiles = [
        Part(f"tile_{number}", build_tile(base, columns, rows))
        for number, (columns, rows) in enumerate(plate_tiles(base, printer), start=1)
    ]
    boxes = [box_part(number, spec, base) for number, spec in enumerate(config.box, start=1)]
    labels = [
        label_part(number, spec, base)
        for number, (spec, shape) in enumerate(zip(config.box, shapes, strict=True), start=1)
        if shape.is_insert and shape.label
    ]
    return Model(parts=[*tiles, *boxes, *labels])


def box_part(number: int, spec: dict, base: Base) -> Part:
    shape = BoxShape.from_spec(spec, base)
    tag = filament_tag(shape.filament)
    body, text = build_box(spec, base)
    return Part(
        f"box_{number}_{shape.filament}",
        body,
        inlays={} if text is None else {f"text {tag}": text},
        title=f"{spec.get('name', f'box {number}')} {tag}",
        body_label=f"box {tag}",
        xy_scale=filament_scale(shape.filament),
        seam=partial(seam_mask, seam=box_seam(shape.width, shape.length)),
    )


def label_part(number: int, spec: dict, base: Base) -> Part:
    """The label insert of a box, with its face on z = 0. It prints face down."""
    shape = BoxShape.from_spec(spec, base)
    tag = filament_tag(shape.label_filament)
    body, text = build_label(shape)
    bounds = body.bounding_box()
    centre = Pos(0, -(bounds.min.Y + bounds.max.Y) / 2, -shape.shelf_top)
    return Part(
        f"label_{number}_{shape.label_filament}",
        centre * body,
        print_rotation=(0, 180, 0),
        inlays={f"text {tag}": centre * text},
        title=f"{spec.get('name', f'box {number}')} label {tag}",
        body_label=f"label {tag}",
        xy_scale=filament_scale(shape.label_filament),
    )
