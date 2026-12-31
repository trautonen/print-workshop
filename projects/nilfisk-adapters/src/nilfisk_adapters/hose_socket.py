"""The socket for the Nilfisk Attix hose.

The origin is at the centre of the mating face at z = 0, where the spigots join, and the socket opens towards +Z. The
socket is drawn with its two clip pockets and its two throat lips at +Y and -Y, and its two key grooves at +X and -X.
Each lip has one flat side towards the axis. The Bosch adapter turns the socket by 90 degrees about Z, which puts the
pockets at +X and -X, on the side of the clips of its spigot.
"""

import math

from build123d import (
    CenterArc,
    Line,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    Sketch,
    extrude,
    loft,
    make_face,
)
from build123d.topology import Shape

from .outline import revolved_solid
from .parameters import (
    BORE_DIAMETER,
    CLIP_POCKET_DIAMETER,
    CLIP_POCKET_FLAT_FROM_AXIS,
    CLIP_POCKET_START_ANGLE,
    CLIP_POCKET_WIDENING_PER_SIDE,
    CLIP_RAMP_BOTTOM_Z,
    CLIP_RAMP_TOP_DIAMETER,
    CLIP_WINDOW_BOTTOM_Z,
    CLIP_WINDOW_TOP_Z,
    CLIP_WINDOW_WIDTH,
    CUT_OVERSHOOT,
    HOSE_STOP_THROAT_DIAMETER,
    HOSE_STOP_Z,
    KEY_GROOVE_FLOOR_DIAMETER_AT_HOSE_STOP,
    KEY_GROOVE_WIDTH,
    MOUTH_BORE_DIAMETER,
    MOUTH_STEP_Z,
    SOCKET_HEIGHT,
    SOCKET_OUTER_DIAMETER,
    SOCKET_OUTER_PROFILE,
    THROAT_DIAMETER,
)


def build_hose_socket(throat_lip_from_axis: float, throat_lip_from_axis_at_hose_stop: float) -> Shape:
    """The socket for the hose, from the mating face to its mouth.

    The arguments are the distances from the axis to the flat side of each throat lip, at the mating face and at the
    hose stop.
    """
    pocket = clip_pocket()
    socket = socket_wall() - [pocket, pocket.mirror(Plane.XZ), key_grooves()]
    lip = throat_lip(throat_lip_from_axis, throat_lip_from_axis_at_hose_stop)
    return socket + lip + lip.mirror(Plane.XZ) - clip_windows()


def socket_wall() -> Shape:
    """The round wall with its throat, hose stop, bore and mouth step."""
    return revolved_solid(
        (THROAT_DIAMETER / 2, 0),
        *SOCKET_OUTER_PROFILE,
        (MOUTH_BORE_DIAMETER / 2, SOCKET_HEIGHT),
        (MOUTH_BORE_DIAMETER / 2, MOUTH_STEP_Z),
        (BORE_DIAMETER / 2, MOUTH_STEP_Z),
        (BORE_DIAMETER / 2, HOSE_STOP_Z),
        (HOSE_STOP_THROAT_DIAMETER / 2, HOSE_STOP_Z),
    )


def clip_pocket() -> Shape:
    """The cut for the clip at +Y, from the hose stop up through the mouth."""
    lower_outline = clip_pocket_outline(CLIP_POCKET_DIAMETER, has_flat=True)
    upper_outline = clip_pocket_outline(CLIP_RAMP_TOP_DIAMETER, has_flat=False)
    lower = Pos(0, 0, HOSE_STOP_Z) * extrude(lower_outline, CLIP_RAMP_BOTTOM_Z - HOSE_STOP_Z)
    ramp = loft([Pos(0, 0, CLIP_RAMP_BOTTOM_Z) * lower_outline, Pos(0, 0, MOUTH_STEP_Z) * upper_outline], ruled=True)
    upper = Pos(0, 0, MOUTH_STEP_Z) * extrude(upper_outline, SOCKET_HEIGHT + CUT_OVERSHOOT - MOUTH_STEP_Z)
    return lower + ramp + upper


def clip_pocket_outline(diameter: float, *, has_flat: bool) -> Sketch:
    """The outline of a clip pocket, with five edges so that two of these outlines loft into each other.

    Each straight side lies CLIP_POCKET_WIDENING_PER_SIDE outside the line from the axis at CLIP_POCKET_START_ANGLE
    from a key groove, so the two sides meet a little beyond the axis. The curved side is split where the flat of the
    lower pocket meets the diameter of the lower pocket. With `has_flat`, the middle edge is that flat, and otherwise it
    is an arc.
    """
    split_angle = math.degrees(math.asin(CLIP_POCKET_FLAT_FROM_AXIS / (CLIP_POCKET_DIAMETER / 2)))
    # The angle at which a shifted side meets the diameter, and the point on the Y axis where both sides meet.
    start_angle = CLIP_POCKET_START_ANGLE - math.degrees(math.asin(CLIP_POCKET_WIDENING_PER_SIDE / (diameter / 2)))
    apex = (0, -CLIP_POCKET_WIDENING_PER_SIDE / math.cos(math.radians(CLIP_POCKET_START_ANGLE)))
    first_arc = arc(diameter, start_angle, split_angle)
    last_arc = arc(diameter, 180 - split_angle, 180 - start_angle)
    middle = Line(first_arc @ 1, last_arc @ 0) if has_flat else arc(diameter, split_angle, 180 - split_angle)
    return make_face([Line(apex, first_arc @ 0), first_arc, middle, last_arc, Line(last_arc @ 1, apex)])


def arc(diameter: float, start_angle: float, end_angle: float) -> CenterArc:
    """The arc round the origin from `start_angle` to `end_angle`."""
    return CenterArc((0, 0), diameter / 2, start_angle, end_angle - start_angle)


def key_grooves() -> Shape:
    """The cut for the two grooves that take the keys of the hose, from the hose stop through the mouth step.

    The floor of each groove slopes outwards from the hose stop to the mouth step. From there it lies on the cylinder of
    the mouth wall, so the groove and the mouth form one wall.
    """
    top_z = MOUTH_STEP_Z + CUT_OVERSHOOT
    # The slab reaches past the floor, so that only the floor ends the grooves.
    slab_outline = Rectangle(SOCKET_OUTER_DIAMETER, KEY_GROOVE_WIDTH)
    slab = Pos(0, 0, HOSE_STOP_Z) * extrude(slab_outline, top_z - HOSE_STOP_Z)
    within_floor = revolved_solid(
        (0, HOSE_STOP_Z),
        (KEY_GROOVE_FLOOR_DIAMETER_AT_HOSE_STOP / 2, HOSE_STOP_Z),
        (MOUTH_BORE_DIAMETER / 2, MOUTH_STEP_Z),
        (MOUTH_BORE_DIAMETER / 2, top_z),
        (0, top_z),
    )
    return slab & within_floor


def throat_lip(throat_lip_from_axis: float, throat_lip_from_axis_at_hose_stop: float) -> Shape:
    """The lip at +Y, flat towards the axis, which fills the throat out to the outer surface of the wall.

    Its flat side is `throat_lip_from_axis` from the axis at the mating face and `throat_lip_from_axis_at_hose_stop` at
    the hose stop.
    """
    side_outline = Polygon(
        (throat_lip_from_axis, 0),
        (SOCKET_OUTER_DIAMETER / 2, 0),
        (SOCKET_OUTER_DIAMETER / 2, HOSE_STOP_Z),
        (throat_lip_from_axis_at_hose_stop, HOSE_STOP_Z),
        align=None,
    )
    slab = extrude(Plane.YZ * side_outline, SOCKET_OUTER_DIAMETER / 2, both=True)
    outer_body = revolved_solid((0, 0), *SOCKET_OUTER_PROFILE, (0, SOCKET_HEIGHT))
    return slab & outer_body


def clip_windows() -> Shape:
    """The cut for the two windows through the wall, at +Y and -Y."""
    outline = Rectangle(CLIP_WINDOW_WIDTH, SOCKET_OUTER_DIAMETER + 2 * CUT_OVERSHOOT)
    return Pos(0, 0, CLIP_WINDOW_BOTTOM_Z) * extrude(outline, CLIP_WINDOW_TOP_Z - CLIP_WINDOW_BOTTOM_Z)
