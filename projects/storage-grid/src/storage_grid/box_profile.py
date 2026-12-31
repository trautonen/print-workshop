"""The profiles of a box's surfaces, which its solid and its painted seams follow.

Heights are in Z, from the underside of the feet up, and insets are horizontal distances from the lines of an area.
"""

import math

from .box_shape import BoxShape
from .config import Bevel
from .outline import Profile, ProfilePoint
from .parameters import (
    BOX_BODY_BOTTOM_Z,
    BOX_CLEARANCE_PER_SIDE,
    FLOOR_CURVED_BEVEL_RADIUS,
    FLOOR_CURVED_BEVEL_SEGMENT_COUNT,
    FLOOR_STRAIGHT_BEVEL_HEIGHT,
    FOOT_BOTTOM_INSET,
    FOOT_FLOOR_THICKNESS,
    FOOT_OUTER_CORNER_EXTRA_RADIUS,
    RIM_AND_RIDGE_HEIGHT,
    RIM_INNER_INSET,
)


def outer_edge_profile(shape: BoxShape) -> Profile:
    """The outer edge of the box: the chamfer of the feet and the outside wall up to the rim."""
    return [
        ProfilePoint(0.0, FOOT_BOTTOM_INSET, FOOT_OUTER_CORNER_EXTRA_RADIUS),
        ProfilePoint(RIM_AND_RIDGE_HEIGHT, FOOT_BOTTOM_INSET - RIM_AND_RIDGE_HEIGHT, FOOT_OUTER_CORNER_EXTRA_RADIUS),
        ProfilePoint(BOX_BODY_BOTTOM_Z, BOX_CLEARANCE_PER_SIDE),
        ProfilePoint(shape.rim_z, BOX_CLEARANCE_PER_SIDE),
    ]


def foot_side_profile(top_z: float) -> Profile:
    """The 45 degree side of a foot at a groove, up to `top_z`."""
    return [ProfilePoint(0.0, FOOT_BOTTOM_INSET), ProfilePoint(top_z, FOOT_BOTTOM_INSET - top_z)]


def hollow_profile(shape: BoxShape, top_z: float) -> Profile:
    """The side of a hollow of a ribbed floor: the bevel and the straight face above it, up to `top_z`."""
    return [*floor_bevel_profile(shape, FOOT_FLOOR_THICKNESS), ProfilePoint(top_z, shape.wall_inner_inset)]


def inside_wall_profile(shape: BoxShape, floor_profile: Profile, *, overshoot: float = 0.0) -> Profile:
    """The inner face of the walls: `floor_profile`, the straight face and the 45 degree chamfer at the rim.

    The chamfer runs `overshoot` past the rim.
    """
    return [
        *floor_profile,
        ProfilePoint(shape.rim_chamfer_bottom_z, shape.wall_inner_inset),
        ProfilePoint(shape.rim_z + overshoot, RIM_INNER_INSET - overshoot),
    ]


def floor_bevel_profile(shape: BoxShape, floor_z: float) -> Profile:
    """The profile of the box's bevel round a floor at `floor_z`.

    It ends at the inner face of the wall, which on the groove sides of a hollow is the face of a rib. The curved bevel
    starts level with the floor and ends vertical.
    """
    wall_inner_inset = shape.wall_inner_inset
    if shape.config.bevel == Bevel.STRAIGHT:
        height = FLOOR_STRAIGHT_BEVEL_HEIGHT
        return [ProfilePoint(floor_z, wall_inner_inset + height), ProfilePoint(floor_z + height, wall_inner_inset)]
    radius = FLOOR_CURVED_BEVEL_RADIUS
    angles = [
        math.radians(90) * step / FLOOR_CURVED_BEVEL_SEGMENT_COUNT
        for step in range(FLOOR_CURVED_BEVEL_SEGMENT_COUNT + 1)
    ]
    # The last inset equals the inset of the inner face of the wall exactly, so that the layer above it is extruded
    # straight.
    return [
        ProfilePoint(floor_z + radius * (1 - math.cos(angle)), wall_inner_inset + radius * (1 - math.sin(angle)))
        for angle in angles
    ]
