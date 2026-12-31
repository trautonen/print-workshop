"""The solid outside of a box: its feet and its body.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_profile import foot_side_profile, outer_edge_profile
from .box_shape import BoxShape
from .outline import ProfilePoint, profile_stack
from .parameters import CUT_OVERSHOOT, FLOOR_TOP_Z


def box_outside(shape: BoxShape) -> Shape:
    """The box without its cavity."""
    floor_block_profile = [ProfilePoint(-CUT_OVERSHOOT, 0.0), ProfilePoint(FLOOR_TOP_Z, 0.0)]
    below_floor_top = profile_stack(shape.cells_width, shape.cells_length, floor_block_profile)
    # Neighbouring feet meet below the floor top, which closes each groove as a V. The feet run past the floor top,
    # where their block ends, so that the cut leaves no skin there.
    foot_profile = foot_side_profile(FLOOR_TOP_Z + CUT_OVERSHOOT)
    feet = [
        Pos(foot.centre_x, foot.centre_y) * profile_stack(foot.width, foot.length, foot_profile) for foot in shape.feet
    ]
    grooves = below_floor_top - feet
    # One stack makes the whole outer edge, on the feet and on the body. Only this stack has the extra corner radius,
    # because the outlines of the feet also shape the corners at the grooves.
    return profile_stack(shape.cells_width, shape.cells_length, outer_edge_profile(shape)) - grooves
