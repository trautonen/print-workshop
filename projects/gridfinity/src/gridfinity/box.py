"""Boxes, centred on the origin and standing on z = 0, with their front at negative Y."""

import math
from itertools import pairwise

from build123d import Axis, Box, Cylinder, Part, Plane, Polygon, Pos, RectangleRounded, extrude, fillet
from build123d.topology import Shape

from workshop.errors import WorkshopError

from .box_shape import BoxShape
from .cells import Base, edges_of, magnet_positions
from .config import Magnets
from .label_text import label_text
from .parameters import (
    BOX_RADIUS,
    CELL_GAP,
    FINGER_NOTCH_WIDTH,
    FLOOR_FILLET,
    FLOOR_TOP,
    FOOT_PROFILE,
    HEIGHT_UNIT,
    LABEL_CLEARANCE_PER_SIDE,
    LABEL_CORNER_RADIUS,
    LIP_INNER,
    MAGNET_DEPTH,
    MAGNET_DIAMETER,
    RIB_HEIGHT,
    RIB_LEAD_IN,
    RIB_LIFT,
    RIB_REACH,
    SHELF_FRONT_FACE,
    SHELF_UNDERSIDE_ANGLE,
    Profile,
)
from .profiles import profile_stack, rounded_frustum, rounded_slab


def check_box(shape: BoxShape) -> None:
    """Stop with a message when the floor, the label shelf or its text does not fit the box."""
    lowest = FLOOR_TOP + FLOOR_FILLET
    if shape.rim < lowest:
        raise WorkshopError(
            f"{shape.name}: {shape.units} height units leave no room for the rounded floor. "
            f"Use at least {math.ceil(lowest / HEIGHT_UNIT)} height units."
        )
    if not shape.has_shelf:
        return
    if shape.shelf_front_y <= shape.wall - shape.length / 2:
        raise WorkshopError(
            f"{shape.name}: a {shape.shelf_depth:g} mm label shelf is deeper than the box. Use a smaller shelf_depth."
        )
    if shape.is_insert and shape.label_depth <= 2 * LABEL_CORNER_RADIUS:
        raise WorkshopError(
            f"{shape.name}: a {shape.shelf_depth:g} mm shelf has no room for a label insert. Use a deeper shelf_depth."
        )
    if shape.shelf_wall_z < lowest:
        needed = math.ceil((shape.rim + lowest - shape.shelf_wall_z) / HEIGHT_UNIT)
        raise WorkshopError(
            f"{shape.name}: {shape.units} height units is too short for a {shape.shelf_depth:g} mm label shelf, "
            f"its underside would end {lowest - shape.shelf_wall_z:.1f} mm below the top of the floor fillet. "
            f"Use at least {needed} height units, a shallower shelf_depth, or no label shelf."
        )
    if shape.label:
        label_text(shape, shape.label)


def build_box(shape: BoxShape, base: Base) -> tuple[Shape, Shape | None]:
    """Returns (body, inlaid text or None)."""
    widths_x, widths_y = shape.widths_x, shape.widths_y
    span_w, span_d = sum(widths_x), sum(widths_y)
    width, length, rim, has_lip = shape.width, shape.length, shape.rim, shape.has_lip
    top = rim + LIP_INNER[-1][0] if has_lip else rim

    body: Shape = rounded_slab(width, length, 0, FOOT_PROFILE[-1][0], top, BOX_RADIUS)
    edges_x, edges_y = edges_of(widths_x), edges_of(widths_y)
    for i, w in enumerate(widths_x):
        for j, d in enumerate(widths_y):
            cx, cy = edges_x[i] + w / 2 - span_w / 2, edges_y[j] + d / 2 - span_d / 2
            body = body + Pos(cx, cy, 0) * profile_stack(w - CELL_GAP, d - CELL_GAP, FOOT_PROFILE, BOX_RADIUS)
            if base.magnets != Magnets.NONE:
                for mx, my in magnet_positions(w, d, base.magnets, cx, cy, span_w, span_d):
                    body = body - Pos(mx, my, MAGNET_DEPTH / 2) * Cylinder(MAGNET_DIAMETER / 2, MAGNET_DEPTH)

    inside = cavity(width, length, rim, has_lip, shape.wall)
    if shape.has_shelf:
        inside = inside - label_shelf(shape)
    body = body - inside

    if shape.has_shelf and shape.is_insert:
        pocket, ribs, notch = insert_pocket(shape)
        body = body - pocket + ribs - notch
        return body, None

    text = None
    if shape.has_shelf and shape.label:
        text = label_text(shape, shape.label)
        body = body - text
    return body, text


def cavity(width: float, length: float, rim: float, has_lip: bool, wall: float) -> Shape:
    corner_radius = wall + cavity_corner_radius(wall)
    if not has_lip:
        lower = rounded_slab(width, length, wall, FLOOR_TOP, rim + 1, corner_radius)
        return fillet(lower.edges().group_by(Axis.Z)[0], FLOOR_FILLET)
    profile = [(rim + z, d) for z, d in lip_inner(wall)]
    lower = rounded_slab(width, length, wall, FLOOR_TOP, profile[0][0], corner_radius)
    lower = fillet(lower.edges().group_by(Axis.Z)[0], FLOOR_FILLET)
    upper = [rounded_frustum(width, length, d0, z0, d1, z1, BOX_RADIUS) for (z0, d0), (z1, d1) in pairwise(profile)]
    top_z, top_inset = profile[-1]
    inside: Shape = lower
    for part in [*upper, rounded_slab(width, length, top_inset, top_z, top_z + 1, BOX_RADIUS)]:
        inside = inside + part
    return inside


def cavity_corner_radius(wall: float) -> float:
    """Inside corners from the floor up to the lip. The floor fillet runs round a corner only when the corner is
    rounder than the fillet: at equal radii the floor's corner shrinks to a point, which meshes with open edges."""
    return max(BOX_RADIUS - wall, FLOOR_FILLET + 0.25)


def lip_inner(wall: float) -> Profile:
    """The lip's inner surface, starting where it leaves the wall and widens at 45 degrees to the ledge."""
    ledge_z, ledge_inset = LIP_INNER[0]
    return [(ledge_z - (ledge_inset - wall), wall), *LIP_INNER]


def label_shelf(shape: BoxShape) -> Part:
    top, wall_z, front_y = shape.shelf_top, shape.shelf_wall_z, shape.shelf_front_y
    slope = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
    if shape.is_insert:
        # Up to the rim behind the lip edge, so a box without a lip still has the pocket's back wall and rib.
        top_edge = [(front_y, top), (shape.ledge_y, top), (shape.ledge_y, shape.rim), (shape.length / 2, shape.rim)]
    else:
        top_edge = [(front_y, top), (shape.length / 2, top)]
    outline = [
        *top_edge,
        (shape.length / 2, wall_z - shape.wall * slope),
        (front_y, top - SHELF_FRONT_FACE),
    ]
    return extrude(Plane.YZ * Polygon(*outline, align=None), shape.width / 2, both=True)


def insert_pocket(shape: BoxShape) -> tuple[Shape, Shape, Shape]:
    """Material to remove from the shelf for the label insert, and the ribs to add back."""
    radius = LABEL_CORNER_RADIUS + LABEL_CLEARANCE_PER_SIDE
    front_y, back_y, floor = shape.pocket_front_y, shape.ledge_y, shape.insert_floor_z
    footprint = RectangleRounded(shape.pocket_width, back_y - front_y, radius).moved(Pos(0, (front_y + back_y) / 2))
    pocket = Pos(0, 0, floor) * extrude(footprint, shape.ledge_z - floor)

    rib_length = shape.pocket_width - 2 * radius
    rib_bottom, rib_top = floor + RIB_LIFT, floor + RIB_LIFT + RIB_HEIGHT

    def rib(wall_y: float, inward: int) -> Part:
        """Flat underside that the label's lip catches on, sloped top; 0.1 mm into the wall to join it."""
        tip_y = wall_y + inward * RIB_REACH
        return yz_prism(
            [
                (wall_y - inward * 0.1, rib_bottom),
                (tip_y, rib_bottom),
                (tip_y, rib_top - RIB_LEAD_IN),
                (wall_y, rib_top),
                (wall_y - inward * 0.1, rib_top),
            ],
            rib_length / 2,
        )

    ribs = rib(front_y, 1) + rib(back_y, -1)

    notch_front = shape.shelf_front_y - 1.0
    notch_back = front_y + RIB_REACH + 0.05
    notch_bottom = floor
    notch_height = shape.shelf_top + 1.0 - notch_bottom
    notch = Pos(0, (notch_front + notch_back) / 2, notch_bottom + notch_height / 2) * Box(
        FINGER_NOTCH_WIDTH, notch_back - notch_front, notch_height
    )
    return pocket, ribs, notch


def yz_prism(points: list[tuple[float, float]], half_width: float) -> Part:
    return extrude(Plane.YZ * Polygon(*points, align=None), half_width, both=True)
