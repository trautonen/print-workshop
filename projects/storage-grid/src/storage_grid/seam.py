"""Where the seams of a box are painted.

Every seam follows the middle of a rounded corner. Outside, each foot has a seam on its back left corner. On the foot at
the back left corner of the box, it runs on up the back left corner of the outside wall. Inside, a seam runs up the
bevel and the wall at the front right corner of the cavity. In a ribbed box, it starts at the bottom of the hollow of
the front right foot, and every other hollow has a seam on its own front right corner.

The origin is at the centre of the area that the box covers, on the underside of the feet. X is the width, Y is the
length with the front at negative Y, and Z points up. Left and right are as seen from the front.
"""

import math

import numpy as np
from numpy.typing import NDArray

from workshop.model import SeamStroke

from .box_profile import (
    floor_bevel_profile,
    foot_side_profiles,
    hollow_side_profiles,
    inset_at,
    inside_wall_profile,
    outer_edge_profile,
)
from .box_shape import BoxShape, Footprint
from .config import Floor
from .outline import Profile, ProfilePoint, Side, SideProfiles, all_sides
from .outside import foot_corner_radii
from .parameters import (
    FLAT_FLOOR_TOP_Z,
    FOOT_FLOOR_THICKNESS,
    FOOT_SEAM_END_Z,
    HOLLOW_SEAM_END_Z,
    INSIDE_CORNER_RADIUS,
    INSIDE_WALL_SEAM_END_BELOW_RIM,
    OUTSIDE_WALL_SEAM_END_BELOW_RIM,
)

# The two sides that meet at a corner, the one in Y first.
BACK_LEFT = (Side.BACK, Side.LEFT)
FRONT_RIGHT = (Side.FRONT, Side.RIGHT)


def seam_strokes(vertices: NDArray[np.float64], triangles: NDArray[np.int64], *, shape: BoxShape) -> list[SeamStroke]:
    """One stroke along each seam of the box.

    A stroke may paint every triangle, because the painted strip is narrower than the walls are thick.
    """
    may_paint = np.ones(len(triangles), dtype=bool)
    lines = [*outside_lines(shape), *INSIDE_LINES[shape.config.floor](shape)]
    return [SeamStroke(may_paint, line=line) for line in lines]


def outside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The line on each foot, of which the one on the back left foot of the box runs on up the outside wall."""
    wall_profile = profile_up_to(outer_edge_profile(shape), shape.rim_z - OUTSIDE_WALL_SEAM_END_BELOW_RIM)
    lines = []
    for foot in shape.footprints:
        is_under_wall_corner = foot.groove_sides.isdisjoint(BACK_LEFT)
        profiles = all_sides(wall_profile) if is_under_wall_corner else foot_side_profiles(foot, FOOT_SEAM_END_Z)
        lines.append(corner_line(foot, BACK_LEFT, profiles, foot_corner_radii(foot).back_left))
    return lines


def flat_inside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The line up the corner of the cavity of a box with a flat floor."""
    return [inside_wall_line(shape, FLAT_FLOOR_TOP_Z)]


def ribbed_inside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The lines of the seams inside a ribbed box.

    The line up the corner of the cavity starts in the hollow of the front right foot. Every other hollow has one line.
    """
    lines = [inside_wall_line(shape, FOOT_FLOOR_THICKNESS)]
    for hollow in shape.footprints:
        # The line up the corner of the cavity starts in this hollow.
        if hollow.groove_sides.isdisjoint(FRONT_RIGHT):
            continue
        profiles = {
            side: profile_up_to(profile, HOLLOW_SEAM_END_Z)
            for side, profile in hollow_side_profiles(shape, hollow).items()
        }
        lines.append(corner_line(hollow, FRONT_RIGHT, profiles, INSIDE_CORNER_RADIUS))
    return lines


def inside_wall_line(shape: BoxShape, floor_z: float) -> NDArray[np.float64]:
    """The line up the bevel from the floor at `floor_z` and on up the front right corner of the cavity.

    It ends INSIDE_WALL_SEAM_END_BELOW_RIM below the rim.
    """
    front_right_foot = next(foot for foot in shape.footprints if foot.groove_sides.isdisjoint(FRONT_RIGHT))
    wall_profile = inside_wall_profile(shape, floor_bevel_profile(shape, floor_z))
    profile = profile_up_to(wall_profile, shape.rim_z - INSIDE_WALL_SEAM_END_BELOW_RIM)
    return corner_line(front_right_foot, FRONT_RIGHT, all_sides(profile), INSIDE_CORNER_RADIUS)


def profile_up_to(profile: Profile, top_z: float) -> Profile:
    """The part of `profile` up to `top_z`, which lies within its heights."""
    return [*(point for point in profile if point.z < top_z), ProfilePoint(top_z, inset_at(profile, top_z))]


def corner_line(
    footprint: Footprint, corner: tuple[Side, Side], profiles: SideProfiles, radius: float
) -> NDArray[np.float64]:
    """The points (k, 3) of a line along the middle of a rounded corner of `footprint`.

    `corner` is the two sides that meet there, the one in Y first. Each is inset by its own profile.
    """
    front_or_back, left_or_right = corner
    # From each side to the middle of the arc, on top of the inset of that side.
    arc_middle_inset = radius * (1 - 1 / math.sqrt(2))
    points = []
    for x_point, y_point in zip(profiles[left_or_right], profiles[front_or_back], strict=True):
        x_from_centre = footprint.width / 2 - x_point.inset - arc_middle_inset
        y_from_centre = footprint.length / 2 - y_point.inset - arc_middle_inset
        x = footprint.centre_x + left_or_right.value[0] * x_from_centre
        y = footprint.centre_y + front_or_back.value[1] * y_from_centre
        points.append((x, y, x_point.z))
    return np.array(points)


INSIDE_LINES = {Floor.FLAT: flat_inside_lines, Floor.RIBBED: ribbed_inside_lines}
