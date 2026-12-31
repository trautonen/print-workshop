"""The spigot for the dust port of the Bosch GCM 8 SJL mitre saw.

The origin is at the centre of the mating face at z = 0, where the spigot joins the hose socket. Z is the axis of the
adapter, and the spigot points towards -Z. X points through the two clips, which are at +X and -X. Y runs across the
width of the clips, their hooks and their channels. Each clip moves in a channel, which a wall closes off from the
airway. A channel reaches past the mating face, so it also cuts into the hose socket. The clip pockets of the hose
socket are also at +X and -X, and the flat face of each wall continues into the flat side of one of the two throat lips.

The function at_mating_face returns a shape placed at the mating face, and so do build_bosch_channels and
build_bosch_spigot, which return its result. The other functions draw and return their shapes with z counted from the
tip of the sleeve.
"""

import math

from build123d import (
    CenterArc,
    EllipticalCenterArc,
    Plane,
    Polygon,
    Polyline,
    Pos,
    Sketch,
    extrude,
    make_face,
)
from build123d.topology import Shape

from .outline import revolved_outline, revolved_solid
from .parameters import (
    BOSCH_AIRWAY_WIDTH,
    BOSCH_BORE_DIAMETER,
    BOSCH_BORE_NARROWING_Z,
    BOSCH_CHANNEL_FLOOR_FROM_AXIS,
    BOSCH_CHANNEL_RAMP_BOTTOM_Z,
    BOSCH_CHANNEL_RAMP_TOP_Z,
    BOSCH_CHANNEL_TOP_RADIUS,
    BOSCH_CHANNEL_TOP_SKIN_ROUNDING_WIDTH,
    BOSCH_CLIP_END_INNER_FROM_AXIS,
    BOSCH_CLIP_END_Z,
    BOSCH_CLIP_INNER_FROM_AXIS_AT_HOOK_TOP,
    BOSCH_CLIP_INNER_FROM_AXIS_AT_ROOT_CURVE,
    BOSCH_CLIP_ROOT_CURVE_HEIGHT,
    BOSCH_CLIP_ROOT_CURVE_START_Z,
    BOSCH_CLIP_ROOT_INNER_GROWTH,
    BOSCH_CLIP_ROOT_OUTER_GROWTH,
    BOSCH_CLIP_ROOT_Z,
    BOSCH_CLIP_TOP_Z,
    BOSCH_CLIP_WIDTH,
    BOSCH_CLIP_WIDTH_SLOPE,
    BOSCH_CLIP_WIDTH_Z,
    BOSCH_COLLAR_DIAMETER,
    BOSCH_COLLAR_EDGE_Z,
    BOSCH_COLLAR_TOP_DIAMETER,
    BOSCH_HOOK_DIAMETER,
    BOSCH_HOOK_END_DIAMETER,
    BOSCH_HOOK_NARROWING_Z,
    BOSCH_HOOK_SLOPE_DIAMETER,
    BOSCH_HOOK_SLOPE_Z,
    BOSCH_HOOK_TOP_CORNER_RADIUS,
    BOSCH_HOOK_TOP_WIDTH,
    BOSCH_HOOK_TOP_Z,
    BOSCH_MATING_FACE_Z,
    BOSCH_SKIN_INNER_DIAMETER,
    BOSCH_SLEEVE_DIAMETER,
    BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT,
    BOSCH_SLEEVE_TIP_DIAMETER,
    BOSCH_SLIT_WIDTH,
    CUT_OVERSHOOT,
    THROAT_DIAMETER,
)


def build_bosch_channels() -> Shape:
    """The cut for the channels of both clips, from the sleeve tip to their rounded top."""
    return at_mating_face(channels())


def build_bosch_spigot() -> Shape:
    """The sleeve with its collar, closed walls and two clips."""
    clip = clip_with_hook()
    spigot = sleeve_with_collar() - airway() - channels()
    return at_mating_face(spigot + clip + clip.mirror(Plane.YZ))


def at_mating_face(shape: Shape) -> Shape:
    """The shape moved from its z levels above the sleeve tip to its place below the mating face."""
    return Pos(0, 0, -BOSCH_MATING_FACE_Z) * shape


def sleeve_with_collar() -> Shape:
    """The sleeve and the collar, without the airway below the mating face."""
    collar_radius = BOSCH_COLLAR_DIAMETER / 2
    top_radius = BOSCH_COLLAR_TOP_DIAMETER / 2
    top_z = BOSCH_CLIP_ROOT_Z + collar_radius - top_radius  # The slope is at 45 degrees.
    # Above the mating face, the inside of the collar lies within the wall of the hose socket.
    inner_radius = BOSCH_BORE_DIAMETER / 2
    return revolved_solid(
        (0, 0),
        (tip_chamfer_inner_radius(), 0),
        (sleeve_radius(BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT), BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT),
        (sleeve_radius(BOSCH_COLLAR_EDGE_Z), BOSCH_COLLAR_EDGE_Z),
        (collar_radius, BOSCH_COLLAR_EDGE_Z),
        (collar_radius, BOSCH_CLIP_ROOT_Z),
        (top_radius, top_z),
        (inner_radius, top_z),
        (inner_radius, BOSCH_MATING_FACE_Z),
        (0, BOSCH_MATING_FACE_Z),
    )


def airway() -> Shape:
    """The cut for the airway: the bore between the flat faces of the two walls."""
    bore_radius = BOSCH_BORE_DIAMETER / 2
    throat_radius = THROAT_DIAMETER / 2
    face_from_axis = BOSCH_AIRWAY_WIDTH / 2
    top_z = BOSCH_MATING_FACE_Z + CUT_OVERSHOOT
    bore = revolved_solid(
        (0, -CUT_OVERSHOOT),
        (bore_radius, -CUT_OVERSHOOT),
        (bore_radius, BOSCH_BORE_NARROWING_Z),
        (throat_radius, BOSCH_MATING_FACE_Z),
        (throat_radius, top_z),
        (0, top_z),
    )
    between_walls = symmetric_outline((face_from_axis, -CUT_OVERSHOOT), (face_from_axis, top_z))
    return extrude(Plane.XZ * between_walls, bore_radius, both=True) & bore


def channels() -> Shape:
    """The channels of both clips, whose floor ramps outwards and runs straight to the tip face of the sleeve."""
    skin_radius = BOSCH_SKIN_INNER_DIAMETER / 2
    outside = skin_radius + CUT_OVERSHOOT
    mouth_half_width = clip_half_width(BOSCH_CLIP_END_Z) + BOSCH_SLIT_WIDTH
    # The floor meets the tip face in a straight line, whose two ends lie on the inner edge of the chamfer.
    tip_floor_from_axis = math.sqrt(tip_chamfer_inner_radius() ** 2 - mouth_half_width**2)
    top_floor_z = BOSCH_CLIP_ROOT_Z - BOSCH_CHANNEL_TOP_RADIUS
    rounding = CenterArc(
        (BOSCH_CHANNEL_FLOOR_FROM_AXIS + BOSCH_CHANNEL_TOP_RADIUS, top_floor_z),
        BOSCH_CHANNEL_TOP_RADIUS,
        180,
        arc_size=-90,
    )
    floor = Polyline(
        (outside, -CUT_OVERSHOOT),
        (tip_floor_from_axis, -CUT_OVERSHOOT),
        (tip_floor_from_axis, BOSCH_CHANNEL_RAMP_BOTTOM_Z),
        (BOSCH_CHANNEL_FLOOR_FROM_AXIS, BOSCH_CHANNEL_RAMP_TOP_Z),
        rounding @ 0,
    )
    top = Polyline(rounding @ 1, (outside, BOSCH_CLIP_ROOT_Z), (outside, -CUT_OVERSHOOT))
    side_outline = make_face([floor, rounding, top])
    root_half_width = clip_half_width(BOSCH_CLIP_ROOT_Z) + BOSCH_SLIT_WIDTH
    width_outline = symmetric_outline(
        (mouth_half_width, -CUT_OVERSHOOT),
        (mouth_half_width, BOSCH_CLIP_END_Z),
        (root_half_width, BOSCH_CLIP_ROOT_Z),
    )
    channel = (
        extrude(Plane.XZ * side_outline, root_half_width + CUT_OVERSHOOT, both=True)
        & extrude(Plane.YZ * width_outline, outside, both=True)
        & within_skin()
    )
    return channel + channel.mirror(Plane.YZ)


def within_skin() -> Shape:
    """The solid within the inner face of the skin, up to the rounded top of the channels."""
    skin_radius = BOSCH_SKIN_INNER_DIAMETER / 2
    rounding = EllipticalCenterArc(
        (skin_radius - BOSCH_CHANNEL_TOP_SKIN_ROUNDING_WIDTH, BOSCH_CLIP_ROOT_Z - BOSCH_CHANNEL_TOP_RADIUS),
        BOSCH_CHANNEL_TOP_SKIN_ROUNDING_WIDTH,
        BOSCH_CHANNEL_TOP_RADIUS,
        0,
    )
    side = Polyline((0, -CUT_OVERSHOOT), (skin_radius, -CUT_OVERSHOOT), rounding @ 0)
    top = Polyline(rounding @ 1, (0, BOSCH_CLIP_ROOT_Z), (0, -CUT_OVERSHOOT))
    return revolved_outline(make_face([side, rounding, top]))


def clip_with_hook() -> Shape:
    """The clip at +X, from its free end to a little past its root."""
    end_z = BOSCH_CLIP_END_Z
    outside = BOSCH_HOOK_DIAMETER / 2 + CUT_OVERSHOOT
    body_width = symmetric_outline(
        (clip_half_width(end_z), end_z),
        (clip_half_width(BOSCH_CLIP_TOP_Z), BOSCH_CLIP_TOP_Z),
    )
    hook_width = symmetric_outline(
        (clip_half_width(end_z), end_z),
        (clip_half_width(BOSCH_HOOK_NARROWING_Z), BOSCH_HOOK_NARROWING_Z),
        (BOSCH_HOOK_TOP_WIDTH / 2, BOSCH_HOOK_TOP_Z),
        (BOSCH_HOOK_TOP_WIDTH / 2, BOSCH_HOOK_TOP_Z + BOSCH_HOOK_TOP_CORNER_RADIUS),
    )
    body = extrude(Plane.YZ * body_width, outside, both=True) & clip_outer_body()
    hook = extrude(Plane.YZ * hook_width, outside, both=True) & hook_outer_body()
    inner_side = clip_inner_outline(outside)
    half_depth = clip_half_width(BOSCH_CLIP_TOP_Z) + CUT_OVERSHOOT
    return extrude(Plane.XZ * inner_side, half_depth, both=True) & (body + hook)


def clip_outer_body() -> Shape:
    """The solid within the outer face of the clip, which follows the sleeve and widens into the root."""
    curve_start_radius = sleeve_radius(BOSCH_CLIP_ROOT_CURVE_START_Z)
    curve = EllipticalCenterArc(
        (curve_start_radius + BOSCH_CLIP_ROOT_OUTER_GROWTH, BOSCH_CLIP_ROOT_CURVE_START_Z),
        BOSCH_CLIP_ROOT_OUTER_GROWTH,
        BOSCH_CLIP_ROOT_CURVE_HEIGHT,
        180,
        arc_size=-90,
    )
    face = Polyline(
        (0, BOSCH_CLIP_TOP_Z),
        (0, BOSCH_CLIP_END_Z),
        (sleeve_radius(BOSCH_CLIP_END_Z), BOSCH_CLIP_END_Z),
        curve @ 0,
    )
    top = Polyline(curve @ 1, ((curve @ 1).X, BOSCH_CLIP_TOP_Z), (0, BOSCH_CLIP_TOP_Z))
    return revolved_outline(make_face([face, curve, top]))


def hook_outer_body() -> Shape:
    """The solid within the outer face of the hook, from the free end of the clip to the flat top.

    A rounded corner leads from the flat top to the outer face of the clip above it.
    """
    corner_top_z = BOSCH_HOOK_TOP_Z + BOSCH_HOOK_TOP_CORNER_RADIUS
    clip_radius = sleeve_radius(corner_top_z)
    corner = CenterArc(
        (clip_radius + BOSCH_HOOK_TOP_CORNER_RADIUS, corner_top_z),
        BOSCH_HOOK_TOP_CORNER_RADIUS,
        270,
        arc_size=-90,
    )
    face = Polyline(
        (0, BOSCH_CLIP_END_Z),
        (BOSCH_HOOK_END_DIAMETER / 2, BOSCH_CLIP_END_Z),
        (BOSCH_HOOK_SLOPE_DIAMETER / 2, BOSCH_HOOK_SLOPE_Z),
        (BOSCH_HOOK_DIAMETER / 2, BOSCH_HOOK_TOP_Z),
        corner @ 0,
    )
    top = Polyline(corner @ 1, (0, corner_top_z), (0, BOSCH_CLIP_END_Z))
    return revolved_outline(make_face([face, corner, top]))


def clip_inner_outline(outside: float) -> Sketch:
    """The side view of the clip from its inner face out to `outside`, from its free end to its top."""
    root_from_axis = BOSCH_CLIP_INNER_FROM_AXIS_AT_ROOT_CURVE - BOSCH_CLIP_ROOT_INNER_GROWTH
    curve = EllipticalCenterArc(
        (root_from_axis, BOSCH_CLIP_ROOT_CURVE_START_Z),
        BOSCH_CLIP_ROOT_INNER_GROWTH,
        BOSCH_CLIP_ROOT_CURVE_HEIGHT,
        0,
    )
    face = Polyline(
        (BOSCH_CLIP_END_INNER_FROM_AXIS, BOSCH_CLIP_END_Z),
        (BOSCH_CLIP_INNER_FROM_AXIS_AT_HOOK_TOP, BOSCH_HOOK_TOP_Z),
        curve @ 0,
    )
    rest = Polyline(
        curve @ 1,
        (root_from_axis, BOSCH_CLIP_TOP_Z),
        (outside, BOSCH_CLIP_TOP_Z),
        (outside, BOSCH_CLIP_END_Z),
        face @ 0,
    )
    return make_face([face, curve, rest])


def symmetric_outline(*points: tuple[float, float]) -> Sketch:
    """The outline through the (half width, z) `points`, from the bottom up, and their mirror images."""
    mirrored = [(-half_width, z) for half_width, z in reversed(points)]
    return Polygon(*points, *mirrored, align=None)


def sleeve_radius(z: float) -> float:
    """The outer radius of the sleeve at a z level, which grows evenly from the tip."""
    growth = (BOSCH_SLEEVE_DIAMETER - BOSCH_SLEEVE_TIP_DIAMETER) * z / BOSCH_MATING_FACE_Z
    return (BOSCH_SLEEVE_TIP_DIAMETER + growth) / 2


def tip_chamfer_inner_radius() -> float:
    """The radius of the inner edge of the 45 degree chamfer on the tip face of the sleeve."""
    return sleeve_radius(BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT) - BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT


def clip_half_width(z: float) -> float:
    """Half the width of the clip along Y at a z level, which grows evenly towards the root."""
    return (BOSCH_CLIP_WIDTH + BOSCH_CLIP_WIDTH_SLOPE * (z - BOSCH_CLIP_WIDTH_Z)) / 2
