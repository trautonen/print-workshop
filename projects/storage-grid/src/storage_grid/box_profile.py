"""The profiles of a box's surfaces, which its solid and its painted seams follow.

Heights are in Z, from the underside of the feet up, and insets are horizontal distances from the lines of an area.
"""

import math

import numpy as np

from .box_shape import BoxShape, Footprint
from .config import Bevel
from .outline import Profile, ProfilePoint, Side, SideProfiles
from .parameters import (
    BEVEL_HEIGHT,
    BOX_BODY_BOTTOM_Z,
    BOX_CLEARANCE_PER_SIDE,
    CURVED_BEVEL_SEGMENT_COUNT,
    CURVED_RIB_TOP_RADIUS,
    FOOT_BOTTOM_INSET,
    FOOT_FLOOR_THICKNESS,
    GROOVE_EXTRA_CLEARANCE_PER_SIDE,
    HEIGHT_MERGE_TOLERANCE,
    MIN_CURVED_BEVEL_THICKNESS,
    MIN_CURVED_RIB_HALF_WIDTH,
    RIB_TOP_Z,
    RIM_INNER_INSET,
    STRAIGHT_RIB_TOP_HALF_WIDTH,
)


def outer_edge_profile(shape: BoxShape, bottom_z: float = 0.0) -> Profile:
    """The outer edge of the box from `bottom_z` to the rim: the 45 degree chamfer and the straight wall.

    `bottom_z` lies on the chamfer.
    """
    return [
        ProfilePoint(bottom_z, FOOT_BOTTOM_INSET - bottom_z),
        ProfilePoint(BOX_BODY_BOTTOM_Z, BOX_CLEARANCE_PER_SIDE),
        ProfilePoint(shape.rim_z, BOX_CLEARANCE_PER_SIDE),
    ]


def foot_side_profiles(foot: Footprint, top_z: float) -> SideProfiles:
    """The 45 degree sides of a foot up to `top_z`. A side at a groove is inset further."""
    profiles = {}
    for side in Side:
        groove_extra_clearance_per_side = GROOVE_EXTRA_CLEARANCE_PER_SIDE if side in foot.groove_sides else 0.0
        inset = FOOT_BOTTOM_INSET + groove_extra_clearance_per_side
        profiles[side] = [ProfilePoint(0.0, inset), ProfilePoint(top_z, inset - top_z)]
    return profiles


def hollow_side_profiles(shape: BoxShape, hollow: Footprint) -> SideProfiles:
    """The sides of a hollow of a ribbed floor up to the rib tops.

    A side at a wall follows the bevel of the box, and a side at a groove follows the side of a rib.
    """
    bevel_profile = floor_bevel_profile(shape, FOOT_FLOOR_THICKNESS)
    rib_side_profile = rib_profile(shape)
    heights = merged_heights([point.z for point in [*bevel_profile, *rib_side_profile]])
    wall_side_profile = [ProfilePoint(z, inset_at(bevel_profile, z)) for z in heights]
    groove_side_profile = [ProfilePoint(z, inset_at(rib_side_profile, z)) for z in heights]
    return {side: groove_side_profile if side in hollow.groove_sides else wall_side_profile for side in Side}


def rib_profile(shape: BoxShape) -> Profile:
    """One side of a rib, with its inset from the line in the middle of the groove.

    With the curved bevel, an arc at the floor and the round top join a 45 degree side.
    """
    if shape.config.bevel == Bevel.STRAIGHT:
        return [
            ProfilePoint(FOOT_FLOOR_THICKNESS, STRAIGHT_RIB_TOP_HALF_WIDTH + BEVEL_HEIGHT),
            ProfilePoint(RIB_TOP_Z, STRAIGHT_RIB_TOP_HALF_WIDTH),
        ]
    radius = CURVED_RIB_TOP_RADIUS
    line_height_plus_inset = RIB_TOP_Z + radius * (math.sqrt(2) - 1)
    top_angles_radians = [math.radians(45) + angle for angle in arc_angles_radians(45)]
    return [
        *floor_arc_to_line(FOOT_FLOOR_THICKNESS, line_height_plus_inset),
        *(
            ProfilePoint(
                RIB_TOP_Z - radius * (1 - math.sin(angle)),
                max(radius * math.cos(angle), MIN_CURVED_RIB_HALF_WIDTH),
            )
            for angle in top_angles_radians
        ),
    ]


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
    """The profile of the box's bevel from a floor at `floor_z` up to the inner face of the wall.

    The curved bevel starts level with the floor and ends vertical. It is a quarter circle where that leaves the plastic
    to the outer chamfer of the box thick enough, and else two arcs with a 45 degree line between them.
    """
    wall_inner_inset = shape.wall_inner_inset
    top_z = floor_z + BEVEL_HEIGHT
    if shape.config.bevel == Bevel.STRAIGHT:
        return [ProfilePoint(floor_z, wall_inner_inset + BEVEL_HEIGHT), ProfilePoint(top_z, wall_inner_inset)]
    # The outer chamfer is where height plus inset is FOOT_BOTTOM_INSET. The centre of the quarter circle is one radius
    # from the floor and from the wall.
    centre_distance = (wall_inner_inset + floor_z + 2 * BEVEL_HEIGHT - FOOT_BOTTOM_INSET) / math.sqrt(2)
    if centre_distance - BEVEL_HEIGHT >= MIN_CURVED_BEVEL_THICKNESS:
        return floor_arc(floor_z, wall_inner_inset + BEVEL_HEIGHT, 90)
    line_height_plus_inset = FOOT_BOTTOM_INSET + MIN_CURVED_BEVEL_THICKNESS * math.sqrt(2)
    wall_radius = (top_z - (line_height_plus_inset - wall_inner_inset)) / (math.sqrt(2) - 1)
    return [
        *floor_arc_to_line(floor_z, line_height_plus_inset),
        *(
            ProfilePoint(top_z - wall_radius * math.sin(angle), wall_inner_inset + wall_radius * (1 - math.cos(angle)))
            for angle in reversed(arc_angles_radians(45))
        ),
    ]


def floor_arc_to_line(floor_z: float, line_height_plus_inset: float) -> Profile:
    """The arc from level with the floor at `floor_z` to a 45 degree line, with a radius of BEVEL_HEIGHT.

    On that line, height plus inset is `line_height_plus_inset`.
    """
    centre_inset = line_height_plus_inset - floor_z + BEVEL_HEIGHT * (math.sqrt(2) - 1)
    return floor_arc(floor_z, centre_inset, 45)


def floor_arc(floor_z: float, centre_inset: float, arc_angle: int) -> Profile:
    """The arc of `arc_angle` degrees from level with the floor at `floor_z`, with a radius of BEVEL_HEIGHT.

    Its centre is at the inset `centre_inset`. An arc of 45 degrees runs into a 45 degree line, and an arc of 90 degrees
    is a quarter circle that ends vertical.
    """
    return [
        ProfilePoint(floor_z + BEVEL_HEIGHT * (1 - math.cos(angle)), centre_inset - BEVEL_HEIGHT * math.sin(angle))
        for angle in arc_angles_radians(arc_angle)
    ]


def arc_angles_radians(arc_angle: int) -> list[float]:
    """The angles in radians from 0 to `arc_angle` degrees, in the steps of the segments of a quarter circle."""
    count = CURVED_BEVEL_SEGMENT_COUNT * arc_angle // 90
    return [math.radians(arc_angle) * step / count for step in range(count + 1)]


def merged_heights(heights: list[float]) -> list[float]:
    """`heights` from the bottom up, without those that are within HEIGHT_MERGE_TOLERANCE below a kept one."""
    merged = [max(heights)]
    for z in sorted(heights, reverse=True):
        if merged[-1] - z > HEIGHT_MERGE_TOLERANCE:
            merged.append(z)
    return merged[::-1]


def inset_at(profile: Profile, z: float) -> float:
    """The inset of `profile` at the height `z`."""
    return float(np.interp(z, [point.z for point in profile], [point.inset for point in profile]))
