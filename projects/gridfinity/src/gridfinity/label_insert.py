"""The label insert and the pocket that holds it, both where they sit in the box."""

from build123d import Align, Box, Part, Plane, Polygon, Pos, Rectangle, RectangleRounded, Sketch, extrude, offset
from build123d.topology import Shape

from .box_shape import BoxShape
from .label_text import label_text
from .parameters import (
    CUT_OVERSHOOT,
    GROOVE_BOTTOM_Z,
    GROOVE_DEPTH,
    GROOVE_TOP_Z,
    LABEL_CLEARANCE_PER_SIDE,
    LABEL_CORNER_RADIUS,
    LABEL_THICKNESS,
    LIP_CHAMFER,
    NOTCH_BEHIND_RIB,
    NOTCH_WIDTH,
    RIB_ABOVE_FLOOR,
    RIB_HEIGHT,
    RIB_LEAD_IN,
    RIB_REACH,
    RIB_ROOT_DEPTH,
    TAB_KEEP_OUT,
    TAB_WIDTH,
)
from .profiles import as_sketch


def label_outline(shape: BoxShape, clearance_per_side: float = 0.0) -> Sketch:
    outline = RectangleRounded(
        shape.label_width + 2 * clearance_per_side,
        shape.label_length + 2 * clearance_per_side,
        LABEL_CORNER_RADIUS + clearance_per_side,
    )
    return Pos(0, (shape.label_front_y + shape.label_back_y) / 2) * outline


def build_label(shape: BoxShape, label: str) -> tuple[Shape, Shape]:
    """The label's body with a tab that fills the finger notch, and the text that is inlaid in it."""
    outline, tab = label_outline(shape), tab_outline(shape)
    body = extrude(as_sketch(outline + tab), LABEL_THICKNESS)
    body = body - rib_groove(outline, tab) - lip_chamfer(outline, tab)
    text = label_text(shape, label)
    return Pos(0, 0, shape.label_bottom_z) * body - text, text


def tab_outline(shape: BoxShape) -> Sketch:
    """Flush with the shelf's front."""
    length = shape.label_front_y + LABEL_CORNER_RADIUS - shape.shelf_front_y
    return Pos(0, shape.shelf_front_y) * Rectangle(TAB_WIDTH, length, align=(Align.CENTER, Align.MIN))


def rib_groove(outline: Sketch, tab: Sketch) -> Part:
    """Runs round the label except at its tab."""
    groove = outline - offset(outline, -GROOVE_DEPTH) - offset(tab, TAB_KEEP_OUT)
    return Pos(0, 0, GROOVE_BOTTOM_Z) * extrude(as_sketch(groove), GROOVE_TOP_Z - GROOVE_BOTTOM_Z)


def lip_chamfer(outline: Sketch, tab: Sketch) -> Shape:
    """Runs along the label's lower edge except at its tab, whose front is part of the shelf's front."""
    lower_edge = offset(outline, -LIP_CHAMFER)
    band = extrude(as_sketch(offset(outline, CUT_OVERSHOOT) - lower_edge), LIP_CHAMFER)
    kept = extrude(as_sketch(lower_edge), LIP_CHAMFER, taper=-45)
    return band - kept - extrude(as_sketch(offset(tab, TAB_KEEP_OUT)), LIP_CHAMFER)


def label_pocket(shape: BoxShape) -> Part:
    outline = label_outline(shape, LABEL_CLEARANCE_PER_SIDE)
    return Pos(0, 0, shape.label_bottom_z) * extrude(as_sketch(outline), shape.ledge_z - shape.label_bottom_z)


def pocket_ribs(shape: BoxShape) -> list[Part]:
    """One on the front wall of the pocket and one on the back wall."""
    front_wall_y = shape.label_front_y - LABEL_CLEARANCE_PER_SIDE
    back_wall_y = shape.label_back_y + LABEL_CLEARANCE_PER_SIDE
    return [pocket_rib(shape, front_wall_y, inward=1), pocket_rib(shape, back_wall_y, inward=-1)]


def pocket_rib(shape: BoxShape, wall_y: float, *, inward: int) -> Part:
    """A flat underside that the label's lip catches on, and a sloped top. `inward` is the sign of Y off the wall."""
    root_y, tip_y = wall_y - inward * RIB_ROOT_DEPTH, wall_y + inward * RIB_REACH
    bottom_z = shape.label_bottom_z + RIB_ABOVE_FLOOR
    top_z = bottom_z + RIB_HEIGHT
    profile = Polygon(
        (root_y, bottom_z), (tip_y, bottom_z), (tip_y, top_z - RIB_LEAD_IN), (wall_y, top_z), (root_y, top_z)
    )
    straight_width = shape.label_width - 2 * LABEL_CORNER_RADIUS
    return extrude(Plane.YZ * profile, straight_width / 2, both=True)


def finger_notch(shape: BoxShape) -> Part:
    """Cuts through the shelf's front and the front rib."""
    front_y = shape.shelf_front_y - CUT_OVERSHOOT
    back_y = shape.label_front_y - LABEL_CLEARANCE_PER_SIDE + RIB_REACH + NOTCH_BEHIND_RIB
    height = LABEL_THICKNESS + CUT_OVERSHOOT
    notch = Box(NOTCH_WIDTH, back_y - front_y, height, align=(Align.CENTER, Align.MIN, Align.MIN))
    return Pos(0, front_y, shape.label_bottom_z) * notch
