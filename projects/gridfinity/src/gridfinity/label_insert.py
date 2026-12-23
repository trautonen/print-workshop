"""Label inserts, where they sit in the box."""

from build123d import Pos, Rectangle, RectangleRounded, extrude, offset
from build123d.topology import Shape

from .box_shape import BoxShape
from .label_text import label_outline, label_text
from .parameters import (
    GROOVE_BOTTOM,
    GROOVE_DEPTH,
    GROOVE_TOP,
    LABEL_CORNER_RADIUS,
    LABEL_THICKNESS,
    LIP_CHAMFER,
    NOTCH_FILLER_WIDTH,
)
from .profiles import as_sketch


def build_label(shape: BoxShape, label: str) -> tuple[Shape, Shape]:
    """Label insert in its place in the box, with a block that fills the finger notch. Returns (body, text)."""
    width, front_y, back_y = label_outline(shape)
    floor = shape.insert_floor_z
    plate = RectangleRounded(width, back_y - front_y, LABEL_CORNER_RADIUS).moved(Pos(0, (front_y + back_y) / 2))
    # A block filling the finger notch, flush with the shelf's front face.
    filler_back = front_y + LABEL_CORNER_RADIUS
    filler = Rectangle(NOTCH_FILLER_WIDTH, filler_back - shape.shelf_front_y).moved(
        Pos(0, (shape.shelf_front_y + filler_back) / 2)
    )
    body = Pos(0, 0, floor) * extrude(as_sketch(plate + filler), LABEL_THICKNESS)
    groove_outline = plate - offset(plate, -GROOVE_DEPTH) - offset(filler, 0.01)
    groove = Pos(0, 0, floor + GROOVE_BOTTOM) * extrude(as_sketch(groove_outline), GROOVE_TOP - GROOVE_BOTTOM)
    # 45 degree chamfer round the lip's lower edge, but not on the notch filler, whose front is the shelf's face.
    edge_band = offset(plate, 1.0) - offset(plate, -LIP_CHAMFER)
    chamfer = (
        Pos(0, 0, floor) * extrude(as_sketch(edge_band), LIP_CHAMFER)
        - Pos(0, 0, floor) * extrude(as_sketch(offset(plate, -LIP_CHAMFER)), LIP_CHAMFER, taper=-45)
        - Pos(0, 0, floor) * extrude(as_sketch(offset(filler, 0.01)), LIP_CHAMFER)
    )
    body = body - groove - chamfer
    text = label_text(shape, label)
    return body - text, text
