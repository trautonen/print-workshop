"""The label insert, where it sits in the box.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

from build123d import Align, Pos, Rectangle, Sketch, extrude, offset
from build123d.topology import Shape

from .box_shape import BoxShape
from .label_pocket import label_outline
from .label_text import label_text
from .parameters import (
    BACK_GROOVE_DEPTH_AT_LIP_EDGE,
    BACK_GROOVE_DEPTH_AT_LIP_ROOT,
    CUT_OVERSHOOT,
    FRONT_GROOVE_DEPTH_AT_LIP_EDGE,
    FRONT_GROOVE_DEPTH_AT_LIP_ROOT,
    GROOVE_TOP_ABOVE_LABEL_BOTTOM,
    LABEL_FRONT_CORNER_RADIUS,
    LABEL_LIP_EDGE_THICKNESS,
    LABEL_LIP_ROOT_THICKNESS,
    LABEL_LOWER_EDGE_CHAMFER,
    LABEL_THICKNESS,
    TAB_KEEP_OUT,
    TAB_WIDTH,
)
from .profile import as_sketch


def build_label(shape: BoxShape, label: str) -> tuple[Shape, Shape]:
    """The label's body with a tab that fills the finger notch, and the text that is inlaid in it."""
    outline, tab = label_outline(shape), tab_outline(shape)
    body = extrude(as_sketch(outline + tab), LABEL_THICKNESS)
    body = body - rib_grooves(shape, tab) - lower_edge_chamfer(outline, tab)
    text = label_text(shape, label)
    return Pos(0, 0, shape.label_bottom_z) * body - text, text


def tab_outline(shape: BoxShape) -> Sketch:
    """The tab that fills the finger notch, flush with the shelf's front."""
    length = shape.label_front_y + LABEL_FRONT_CORNER_RADIUS - shape.shelf_front_y
    return Pos(0, shape.shelf_front_y) * Rectangle(TAB_WIDTH, length, align=(Align.CENTER, Align.MIN))


def rib_grooves(shape: BoxShape, tab: Sketch) -> list[Shape]:
    """The grooves along the front and back edges of the label, which leave the tab whole."""
    width = shape.label_width + 2 * CUT_OVERSHOOT
    keep_out = offset(tab, TAB_KEEP_OUT)

    def strip(edge_y: float, depth: float, bottom_above_label_bottom: float, *, inward: int) -> Shape:
        length = depth + CUT_OVERSHOOT
        centre_y = edge_y + inward * (depth - CUT_OVERSHOOT) / 2
        outline = Pos(0, centre_y) * Rectangle(width, length) - keep_out
        return Pos(0, 0, bottom_above_label_bottom) * extrude(
            as_sketch(outline), GROOVE_TOP_ABOVE_LABEL_BOTTOM - bottom_above_label_bottom
        )

    front_y, back_y = shape.label_front_y, shape.label_back_y
    return [
        strip(front_y, FRONT_GROOVE_DEPTH_AT_LIP_EDGE, LABEL_LIP_EDGE_THICKNESS, inward=1),
        strip(front_y, FRONT_GROOVE_DEPTH_AT_LIP_ROOT, LABEL_LIP_ROOT_THICKNESS, inward=1),
        strip(back_y, BACK_GROOVE_DEPTH_AT_LIP_EDGE, LABEL_LIP_EDGE_THICKNESS, inward=-1),
        strip(back_y, BACK_GROOVE_DEPTH_AT_LIP_ROOT, LABEL_LIP_ROOT_THICKNESS, inward=-1),
    ]


def lower_edge_chamfer(outline: Sketch, tab: Sketch) -> Shape:
    """The chamfer along the label's lower edge except at its tab, whose front is part of the shelf's front."""
    lower_edge = offset(outline, -LABEL_LOWER_EDGE_CHAMFER)
    band = extrude(as_sketch(offset(outline, CUT_OVERSHOOT) - lower_edge), LABEL_LOWER_EDGE_CHAMFER)
    kept = extrude(as_sketch(lower_edge), LABEL_LOWER_EDGE_CHAMFER, taper=-45)
    return band - kept - extrude(as_sketch(offset(tab, TAB_KEEP_OUT)), LABEL_LOWER_EDGE_CHAMFER)
