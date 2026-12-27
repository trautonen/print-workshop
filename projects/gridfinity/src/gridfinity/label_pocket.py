"""The pocket in the shelf that holds the label insert, and the outline that the label and its pocket share.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

from build123d import Align, Box, Plane, Polygon, Pos, RectangleRounded, Sketch, extrude
from build123d.topology import Shape

from .box_shape import BoxShape
from .parameters import (
    CUT_OVERSHOOT,
    LABEL_CLEARANCE_FRONT_AND_BACK,
    LABEL_CLEARANCE_PER_SIDE,
    LABEL_CORNER_RADIUS,
    LABEL_THICKNESS,
    MAX_FRONT_RIB_WIDTH,
    NOTCH_BEHIND_RIB,
    NOTCH_WIDTH,
    RIB_ABOVE_FLOOR,
    RIB_HEIGHT,
    RIB_LEAD_IN,
    RIB_REACH,
    RIB_ROOT_DEPTH,
)


def label_pocket(shape: BoxShape) -> Shape:
    """The space from the underside of the label up to the ledge, larger than the label by the clearance."""
    outline = label_outline(shape, LABEL_CLEARANCE_PER_SIDE, LABEL_CLEARANCE_FRONT_AND_BACK)
    return Pos(0, 0, shape.label_bottom_z) * extrude(outline, shape.ledge_z - shape.label_bottom_z)


def label_outline(shape: BoxShape, end_clearance: float = 0.0, front_and_back_clearance: float = 0.0) -> Sketch:
    """The outline where the label sits in the box, grown by the clearances for its pocket."""
    outline = RectangleRounded(
        shape.label_width + 2 * end_clearance,
        shape.label_length + 2 * front_and_back_clearance,
        LABEL_CORNER_RADIUS + front_and_back_clearance,
    )
    return Pos(0, (shape.label_front_y + shape.label_back_y) / 2) * outline


def pocket_ribs(shape: BoxShape) -> list[Shape]:
    """The ribs that hold the label: one on the back wall of the pocket and two on its front wall.

    The label goes in with its back edge first, under the back rib, and its front is then pressed down on both sides of
    the tab. The back rib has the full straight width of the label. Each front rib is centred between the finger notch
    and the end of the straight front wall.
    """
    front_wall_y = shape.label_front_y - LABEL_CLEARANCE_FRONT_AND_BACK
    back_wall_y = shape.label_back_y + LABEL_CLEARANCE_FRONT_AND_BACK
    straight_width = shape.label_width - 2 * LABEL_CORNER_RADIUS
    front_width = min((straight_width - NOTCH_WIDTH) / 2, MAX_FRONT_RIB_WIDTH)
    front_centre_x = (straight_width + NOTCH_WIDTH) / 4
    front_rib = pocket_rib(shape, front_wall_y, front_width, inward=1)
    return [
        Pos(-front_centre_x, 0, 0) * front_rib,
        Pos(front_centre_x, 0, 0) * front_rib,
        pocket_rib(shape, back_wall_y, straight_width, inward=-1),
    ]


def pocket_rib(shape: BoxShape, wall_y: float, width: float, *, inward: int) -> Shape:
    """A rib of this width, centred on X = 0, with a flat underside that the label's lip catches on and a sloped top.

    `inward` is the sign of Y off the wall.
    """
    root_y, tip_y = wall_y - inward * RIB_ROOT_DEPTH, wall_y + inward * RIB_REACH
    bottom_z = shape.label_bottom_z + RIB_ABOVE_FLOOR
    top_z = bottom_z + RIB_HEIGHT
    profile = Polygon(
        (root_y, bottom_z), (tip_y, bottom_z), (tip_y, top_z - RIB_LEAD_IN), (wall_y, top_z), (root_y, top_z)
    )
    return extrude(Plane.YZ * profile, width / 2, both=True)


def finger_notch(shape: BoxShape) -> Shape:
    """The notch that cuts through the shelf's front between the front ribs."""
    # No further forward than the opening, so that the notch cuts neither the front wall nor the lip.
    front_y = max(shape.shelf_front_y - CUT_OVERSHOOT, shape.opening_front_y)
    back_y = shape.label_front_y - LABEL_CLEARANCE_FRONT_AND_BACK + RIB_REACH + NOTCH_BEHIND_RIB
    height = LABEL_THICKNESS + CUT_OVERSHOOT
    notch = Box(NOTCH_WIDTH, back_y - front_y, height, align=(Align.CENTER, Align.MIN, Align.MIN))
    return Pos(0, front_y, shape.label_bottom_z) * notch
