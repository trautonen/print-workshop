"""The solid outside of a box: its feet and its body.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_shape import BoxShape
from .outline import ProfilePoint, profile_stack
from .parameters import (
    BOX_BODY_BOTTOM_Z,
    BOX_CLEARANCE_PER_SIDE,
    CUT_OVERSHOOT,
    FLOOR_TOP_Z,
    FOOT_BOTTOM_INSET,
    FOOT_OUTER_CORNER_EXTRA_RADIUS,
    RIM_AND_RIDGE_HEIGHT,
)


def box_outside(shape: BoxShape) -> Shape:
    """The box without its cavity."""
    # One stack makes the whole outer edge, on the feet and on the body. Only this stack has the extra corner radius,
    # because the outlines of the feet also shape the corners at the grooves.
    edge_profile = [
        ProfilePoint(0.0, FOOT_BOTTOM_INSET, FOOT_OUTER_CORNER_EXTRA_RADIUS),
        ProfilePoint(RIM_AND_RIDGE_HEIGHT, FOOT_BOTTOM_INSET - RIM_AND_RIDGE_HEIGHT, FOOT_OUTER_CORNER_EXTRA_RADIUS),
        ProfilePoint(BOX_BODY_BOTTOM_Z, BOX_CLEARANCE_PER_SIDE),
        ProfilePoint(shape.rim_z, BOX_CLEARANCE_PER_SIDE),
    ]
    floor_block_profile = [ProfilePoint(-CUT_OVERSHOOT, 0.0), ProfilePoint(FLOOR_TOP_Z, 0.0)]
    below_floor_top = profile_stack(shape.cells_width, shape.cells_length, floor_block_profile)
    # Neighbouring feet meet below the floor top, which closes each groove as a V. The feet run past the floor top,
    # where their block ends, so that the cut leaves no skin there.
    foot_top_z = FLOOR_TOP_Z + CUT_OVERSHOOT
    foot_profile = [ProfilePoint(0.0, FOOT_BOTTOM_INSET), ProfilePoint(foot_top_z, FOOT_BOTTOM_INSET - foot_top_z)]
    feet = [
        Pos(foot.centre_x, foot.centre_y) * profile_stack(foot.width, foot.length, foot_profile) for foot in shape.feet
    ]
    grooves = below_floor_top - feet
    return profile_stack(shape.cells_width, shape.cells_length, edge_profile) - grooves
