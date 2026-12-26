"""The solid outside of a box: its feet and its body.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_shape import BoxShape
from .outline import profile_stack
from .parameters import (
    BODY_BOTTOM_Z,
    BOX_CLEARANCE_PER_SIDE,
    CUT_OVERSHOOT,
    FOOT_BOTTOM_INSET,
    FOOT_TOP_INSET,
    GROOVE_CEILING_Z,
)


def box_outside(shape: BoxShape) -> Shape:
    """The box without its cavity."""
    # One stack makes the whole outer edge. Separate chamfers on the feet and on the body leave faces on the same cones,
    # which build123d cannot merge.
    edge_profile = [
        (0.0, FOOT_BOTTOM_INSET),
        (BODY_BOTTOM_Z, BOX_CLEARANCE_PER_SIDE),
        (shape.rim_z, BOX_CLEARANCE_PER_SIDE),
    ]
    below_ceiling = profile_stack(
        shape.cells_width, shape.cells_length, [(-CUT_OVERSHOOT, 0.0), (GROOVE_CEILING_Z, 0.0)]
    )
    # The sides of a foot keep their 45 degrees past the groove ceiling.
    foot_profile = [(0.0, FOOT_BOTTOM_INSET), (GROOVE_CEILING_Z + CUT_OVERSHOOT, FOOT_TOP_INSET - CUT_OVERSHOOT)]
    feet = [
        Pos(foot.centre_x, foot.centre_y) * profile_stack(foot.width, foot.length, foot_profile) for foot in shape.feet
    ]
    grooves = below_ceiling - feet
    return profile_stack(shape.cells_width, shape.cells_length, edge_profile) - grooves
