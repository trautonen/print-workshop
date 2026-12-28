"""The solid outside of a box: its feet and its body.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_profile import foot_side_profiles, outer_edge_profile
from .box_shape import BoxShape, Footprint
from .outline import CornerRadii, Side, all_sides, profile_stack
from .parameters import FOOT_GROOVE_CORNER_RADIUS, GROOVE_ROOF_Z, OUTSIDE_CORNER_RADIUS


def box_outside(shape: BoxShape) -> Shape:
    """The box without its cavity."""
    # The body starts at the roof of the grooves, so that the lower edge of its walls is level all round.
    body_profiles = all_sides(outer_edge_profile(shape, GROOVE_ROOF_Z))
    body_radii = CornerRadii.all_round(OUTSIDE_CORNER_RADIUS)
    body = profile_stack(shape.cells_width, shape.cells_length, body_profiles, body_radii)
    feet = [
        Pos(foot.centre_x, foot.centre_y)
        * profile_stack(foot.width, foot.length, foot_side_profiles(foot, GROOVE_ROOF_Z), foot_corner_radii(foot))
        for foot in shape.footprints
    ]
    return body + feet


def foot_corner_radii(foot: Footprint) -> CornerRadii:
    """The corner radii of a foot, of which a corner beside a groove has its own."""

    def radius(*sides: Side) -> float:
        return FOOT_GROOVE_CORNER_RADIUS if foot.groove_sides.intersection(sides) else OUTSIDE_CORNER_RADIUS

    return CornerRadii(
        front_right=radius(Side.FRONT, Side.RIGHT),
        back_right=radius(Side.BACK, Side.RIGHT),
        back_left=radius(Side.BACK, Side.LEFT),
        front_left=radius(Side.FRONT, Side.LEFT),
    )
