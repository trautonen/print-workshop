"""Baseplate tiles, boxes and label inserts.

X is the width, Y the length and Z points up. The tiles lie next to each other as they are used, with the baseplate's
front left corner on the origin. The config does not say where a box stands on the baseplate, so every box and label is
centred on the origin. In assembly.step they are therefore all in the same place.
"""

from functools import partial

from build123d import Pos

from workshop.filament import Filament
from workshop.model import BridgeDirection, Model, Part
from workshop.printer import Printer

from .baseplate import build_tile, check_baseplate, plate_tiles
from .box import build_box, check_box
from .box_shape import BoxShape
from .cell import Baseplate, check_widened
from .config import GridfinityConfig, Magnets
from .label_insert import build_label
from .parameters import EXTRA_SHRINKAGE_PERCENT, LABEL_FIRST_LAYER_HEIGHT, LABEL_LAYER_HEIGHT
from .seam import seam_strokes


def build(config: GridfinityConfig, printer: Printer) -> Model:
    """The tiles for the printer, every box, and a label insert for each box that holds one and has a label."""
    baseplate = Baseplate.from_config(config.baseplate)
    check_baseplate(baseplate)
    check_widened(config, baseplate)
    shapes = [
        BoxShape.from_config(number, box, baseplate, config.baseplate.filament)
        for number, box in enumerate(config.box, start=1)
    ]
    for shape in shapes:
        check_box(shape, baseplate.grid)
    tiles = [
        Part(
            f"tile_{number}",
            build_tile(baseplate, tile),
            brim_ears=config.baseplate.brim_ears,
            filament=config.baseplate.filament,
        )
        for number, tile in enumerate(plate_tiles(baseplate.grid, printer), start=1)
    ]
    boxes = [box_part(shape, baseplate.magnets) for shape in shapes]
    labels = [label_part(shape, shape.label) for shape in shapes if shape.holds_insert and shape.label]
    return Model(parts=[*tiles, *boxes, *labels])


def box_part(shape: BoxShape, magnets: Magnets) -> Part:
    """The part of a box, with its filament, shelf text as an inlay, slicer names, shrinkage scale, painted seam,
    brim ears and bridge direction.
    """
    filament = shape.filament
    tag = filament_tag(filament)
    body, text = build_box(shape, magnets)
    return Part(
        f"box_{shape.number}_{filament}",
        body,
        inlays={} if text is None else {f"text {tag}": text},
        object_name=f"{shape.name} {tag}",
        body_name=f"box {tag}",
        xy_scale=filament_scale(filament),
        seam=partial(seam_strokes, width=shape.width, length=shape.length),
        brim_ears=shape.brim_ears,
        bridge_direction=BridgeDirection.DIAGONAL if len(shape.cells) > 1 else None,
        filament=filament,
    )


def label_part(shape: BoxShape, label: str) -> Part:
    """The label insert of a box, with its face on z = 0. It prints face down."""
    filament = shape.label_filament
    tag = filament_tag(filament)
    body, text = build_label(shape, label)
    to_origin = Pos(0, -(shape.shelf_front_y + shape.label_back_y) / 2, -shape.shelf_top_z)
    return Part(
        f"label_{shape.number}_{filament}",
        to_origin * body,
        print_rotation=(0, 180, 0),
        inlays={f"text {tag}": to_origin * text},
        object_name=f"{shape.name} label {tag}",
        body_name=f"label {tag}",
        xy_scale=filament_scale(filament),
        layer_height=LABEL_LAYER_HEIGHT,
        first_layer_height=LABEL_FIRST_LAYER_HEIGHT,
        filament=filament,
    )


def filament_tag(filament: Filament) -> str:
    """The mark of the filament in the names that the slicer shows."""
    return f"({filament.upper()})"


def filament_scale(filament: Filament) -> float:
    """X and Y scale that makes a part of this filament print at the size of the model."""
    return 1 + EXTRA_SHRINKAGE_PERCENT[filament] / 100
