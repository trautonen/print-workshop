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
    CUT_OVERSHOOT,
    GROOVE_BOTTOM_Z,
    GROOVE_DEPTH,
    GROOVE_TOP_Z,
    LABEL_CORNER_RADIUS,
    LABEL_THICKNESS,
    LIP_CHAMFER,
    TAB_KEEP_OUT,
    TAB_WIDTH,
)
from .profiles import as_sketch


def build_label(shape: BoxShape, label: str) -> tuple[Shape, Shape]:
    """The label's body with a tab that fills the finger notch, and the text that is inlaid in it."""
    outline, tab = label_outline(shape), tab_outline(shape)
    body = extrude(as_sketch(outline + tab), LABEL_THICKNESS)
    body = body - rib_groove(outline, tab) - lip_chamfer(outline, tab)
    text = label_text(shape, label)
    return Pos(0, 0, shape.label_bottom_z) * body - text, text


def tab_outline(shape: BoxShape) -> Sketch:
    """The tab that fills the finger notch, flush with the shelf's front."""
    length = shape.label_front_y + LABEL_CORNER_RADIUS - shape.shelf_front_y
    return Pos(0, shape.shelf_front_y) * Rectangle(TAB_WIDTH, length, align=(Align.CENTER, Align.MIN))


def rib_groove(outline: Sketch, tab: Sketch) -> Shape:
    """The groove that runs round the label except at its tab."""
    groove = outline - offset(outline, -GROOVE_DEPTH) - offset(tab, TAB_KEEP_OUT)
    return Pos(0, 0, GROOVE_BOTTOM_Z) * extrude(as_sketch(groove), GROOVE_TOP_Z - GROOVE_BOTTOM_Z)


def lip_chamfer(outline: Sketch, tab: Sketch) -> Shape:
    """The chamfer along the label's lower edge except at its tab, whose front is part of the shelf's front."""
    lower_edge = offset(outline, -LIP_CHAMFER)
    band = extrude(as_sketch(offset(outline, CUT_OVERSHOOT) - lower_edge), LIP_CHAMFER)
    kept = extrude(as_sketch(lower_edge), LIP_CHAMFER, taper=-45)
    return band - kept - extrude(as_sketch(offset(tab, TAB_KEEP_OUT)), LIP_CHAMFER)
