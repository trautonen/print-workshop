"""Where the seams of a box are painted.

Outside, each foot has a seam on one side of its chamfer: at the back in the outside seam column, and else on the side
towards that column. The seam on the back foot in that column runs on up the back wall. Inside, a seam runs up the front
wall. In a ribbed box, it starts in the front hollow of the inside seam column, and every remaining hollow has its seam
on the side opposite to the seam of its foot.

The origin is at the centre of the area that the box covers, on the underside of the feet. X is the width, Y is the
length with the front at negative Y, and Z points up. Left and right are as seen from the front.
"""

import numpy as np
from numpy.typing import NDArray

from workshop.model import SeamStroke

from .box_profile import (
    floor_bevel_profile,
    foot_side_profile,
    hollow_profile,
    inside_wall_profile,
    outer_edge_profile,
)
from .box_shape import BoxShape, Footprint
from .config import Floor
from .outline import Profile, ProfilePoint
from .parameters import (
    BOX_BODY_BOTTOM_Z,
    FLOOR_TOP_Z,
    FOOT_FLOOR_THICKNESS,
    FOOT_SEAM_END_Z,
    HOLLOW_SEAM_END_Z,
    INSIDE_WALL_SEAM_END_BELOW_RIM,
    OUTSIDE_WALL_SEAM_END_BELOW_RIM,
)

# The sides of a foot or hollow, as the direction in X and Y from its centre.
FRONT = (0, -1)
BACK = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)
# The direction in X and Y in which a seam leans, going down, by the side of the seam on the foot. The line in the front
# hollow of the inside seam column is the inside wall line: it is always at the front and leans as a seam at the back of
# a foot does. Only the seam of every other hollow leans as the seam of its foot does.
SEAM_LEANS = {BACK: (1, 0), RIGHT: (0, -1), LEFT: (0, 1)}

type Direction = tuple[int, int]


def seam_strokes(vertices: NDArray[np.float64], triangles: NDArray[np.int64], *, shape: BoxShape) -> list[SeamStroke]:
    """One stroke along each seam of the box.

    A stroke may paint every triangle, because the painted strip is narrower than the walls are thick.
    """
    may_paint = np.ones(len(triangles), dtype=bool)
    lines = [*outside_lines(shape), *INSIDE_LINES[shape.config.floor](shape)]
    return [SeamStroke(may_paint, line=line) for line in lines]


def outside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The line on each foot, of which the one on the back foot in the outside seam column runs on up the back wall."""
    foot_profile = foot_side_profile(FOOT_SEAM_END_Z)
    wall_profile = profile_up_to(outer_edge_profile(shape), shape.rim_z - OUTSIDE_WALL_SEAM_END_BELOW_RIM)
    lines = []
    for foot in shape.feet:
        side = foot_seam_side(shape, foot.column)
        runs_up_wall = foot.column == shape.outside_seam_column and foot.row == shape.foot_row_count - 1
        profile = wall_profile if runs_up_wall else foot_profile
        lines.append(side_line(foot, side, profile, SEAM_LEANS[side], BOX_BODY_BOTTOM_Z))
    return lines


def flat_inside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The line up the front wall of a box with a flat floor."""
    return [inside_wall_line(shape, FLOOR_TOP_Z)]


def ribbed_inside_lines(shape: BoxShape) -> list[NDArray[np.float64]]:
    """The lines of the seams inside a ribbed box.

    The line up the front wall starts in the front hollow of the inside seam column. Every remaining hollow has one
    line.
    """
    profile = hollow_profile(shape, HOLLOW_SEAM_END_Z)
    bevel_top_z = floor_bevel_profile(shape, FOOT_FLOOR_THICKNESS)[-1].z
    lines = [inside_wall_line(shape, FOOT_FLOOR_THICKNESS)]
    for hollow in shape.hollows:
        # The line up the front wall starts in this hollow.
        if hollow.column == shape.inside_seam_column and hollow.row == 0:
            continue
        foot_side = foot_seam_side(shape, hollow.column)
        opposite_side = (-foot_side[0], -foot_side[1])
        lines.append(side_line(hollow, opposite_side, profile, SEAM_LEANS[foot_side], bevel_top_z))
    return lines


def foot_seam_side(shape: BoxShape, column: int) -> Direction:
    """The side of the seam on a foot in `column`."""
    if column == shape.outside_seam_column:
        return BACK
    return RIGHT if column < shape.outside_seam_column else LEFT


def inside_wall_line(shape: BoxShape, floor_z: float) -> NDArray[np.float64]:
    """The line up the bevel from the floor at `floor_z` and on up the inner face of the front wall.

    It ends INSIDE_WALL_SEAM_END_BELOW_RIM below the rim. It is at the front foot in the inside seam column. It is on
    the front wherever the seam of that foot is, and leans as a seam at the back of a foot does.
    """
    front_foot = next(foot for foot in shape.feet if foot.column == shape.inside_seam_column and foot.row == 0)
    floor_profile = floor_bevel_profile(shape, floor_z)
    profile = profile_up_to(inside_wall_profile(shape, floor_profile), shape.rim_z - INSIDE_WALL_SEAM_END_BELOW_RIM)
    return side_line(front_foot, FRONT, profile, SEAM_LEANS[BACK], floor_profile[-1].z)


def profile_up_to(profile: Profile, top_z: float) -> Profile:
    """The part of `profile` up to `top_z`, which lies within its heights."""
    heights = [point.z for point in profile]
    top_inset = float(np.interp(top_z, heights, [point.inset for point in profile]))
    return [*(point for point in profile if point.z < top_z), ProfilePoint(top_z, top_inset)]


def side_line(
    footprint: Footprint, side: Direction, profile: Profile, lean: Direction, lean_top_z: float
) -> NDArray[np.float64]:
    """The points (k, 3) of a line that follows `profile` on one side of `footprint`.

    From `lean_top_z` up, the line is at the middle of the side. Below it, the line moves towards `lean` by as much as
    it goes down.
    """
    points = []
    for point in profile:
        shift = max(lean_top_z - point.z, 0.0)
        x = footprint.centre_x + side[0] * (footprint.width / 2 - point.inset) + lean[0] * shift
        y = footprint.centre_y + side[1] * (footprint.length / 2 - point.inset) + lean[1] * shift
        points.append((x, y, point.z))
    return np.array(points)


INSIDE_LINES = {Floor.FLAT: flat_inside_lines, Floor.RIBBED: ribbed_inside_lines}
