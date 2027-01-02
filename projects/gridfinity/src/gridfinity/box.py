"""Boxes, centred on the origin and standing on z = 0.

X is the width, Y is the length with the front at negative Y, and Z points up.
"""

import math

from build123d import Align, Axis, Cylinder, Plane, Polygon, Pos, extrude, fillet
from build123d.topology import Shape

from workshop.error import WorkshopError

from .box_shape import BoxShape
from .cell import Cell, Grid, Point
from .config import Magnets
from .label_pocket import finger_notch, label_pocket, pocket_ribs
from .label_text import label_text
from .parameters import (
    BOX_CLEARANCE_PER_SIDE,
    BOX_CORNER_RADIUS,
    CUT_OVERSHOOT,
    DEFAULT_WALL_THICKNESS,
    FLOOR_FILLET_RADIUS,
    FLOOR_FILLET_TOP_Z,
    FLOOR_TOP_Z,
    FOOT_PROFILE,
    HEIGHT_UNIT,
    LABEL_BACK_CORNER_RADIUS,
    LABEL_FRONT_CORNER_RADIUS,
    LEDGE_BELOW_RIM,
    LEDGE_INSET,
    LIP_PROFILE,
    MAGNET_HOLE_DEPTH,
    MAGNET_HOLE_DIAMETER,
    MIN_CAVITY_CORNER_RADIUS,
    MIN_SHELF_DEPTH_FOR_TEXT,
    SHELF_COMPARISON_DECIMALS,
    SHELF_DEPTH_STEPS_PER_MM,
    SHELF_UNDERSIDE_SLOPE,
)
from .profile import profile_stack, rounded_slab


def check_box(shape: BoxShape, plate: Grid) -> None:
    """Stops with a message when the box, its label shelf or its label is refused.

    A box is refused when it does not fit the baseplate or is too low for its floor. A label shelf is refused when it
    cannot be made or is hidden in the back wall, and when its front reaches the front edge of the opening at the top of
    the box, under the lip or at the front wall. A label is refused when it cannot be drawn or does not fit.
    """
    if not shape.grid.fits_on(plate):
        raise WorkshopError(
            f"box {shape.number}: a box of {shape.grid.size_text} cells does not fit the baseplate of "
            f"{plate.size_text} cells. Make size smaller or the baseplate larger"
        )
    if shape.rim_z < FLOOR_FILLET_TOP_Z:
        # A shelf needs a taller box than the floor does.
        height_units = (
            shape.height_units_for_shelf(MIN_SHELF_DEPTH_FOR_TEXT)
            if shape.has_shelf
            else math.ceil(FLOOR_FILLET_TOP_Z / HEIGHT_UNIT)
        )
        raise WorkshopError(
            f"box {shape.number}: {shape.height_units} height units leave no room for the rounded floor. "
            f"Use at least {height_units} height units"
        )
    if shape.has_shelf:
        check_shelf(shape)
    if shape.label:
        label_text(shape, shape.label)


def check_shelf(shape: BoxShape) -> None:
    """Stops with a message when the label shelf is refused.

    A shelf is refused when the box is too low for a shelf deep enough for printable text. It is refused when its front
    reaches the front edge of the opening at the top of the box, which leaves no opening in front of it. It is refused
    when it has no room for a label insert or is hidden in the back wall. It is also refused when it is too deep for the
    height of the box.
    """
    if shape.max_shelf_depth < MIN_SHELF_DEPTH_FOR_TEXT:
        raise WorkshopError(
            f"box {shape.number}: no label shelf with printable text fits {shape.height_units} height units. "
            f"Use at least {shape.height_units_for_shelf(MIN_SHELF_DEPTH_FOR_TEXT)} height units, "
            "or remove all of label, label_shelf, label_style, shelf_depth and text_height "
            "that the box sets"
        )
    # Down, so that a message names a depth that the height accepts.
    deepest_for_height = math.floor(shape.max_shelf_depth * SHELF_DEPTH_STEPS_PER_MM) / SHELF_DEPTH_STEPS_PER_MM
    # A shelf is refused when its front reaches the front edge of the opening, under the lip or at the front wall.
    # Rounded, so that floating-point noise does not accept a shelf that ends exactly there.
    if round(shape.front_shelf_depth_limit - shape.shelf_depth, SHELF_COMPARISON_DECIMALS) <= 0:
        limit_steps = round(shape.front_shelf_depth_limit * SHELF_DEPTH_STEPS_PER_MM, SHELF_COMPARISON_DECIMALS)
        # The last step below the limit, because a shelf that ends at the limit is refused.
        below_limit = (math.ceil(limit_steps) - 1) / SHELF_DEPTH_STEPS_PER_MM
        # The height of the box is checked after this, so the named depth has to respect it too.
        raise WorkshopError(
            f"box {shape.number}: a {shape.shelf_depth:g} mm label shelf leaves no opening at the front of the box. "
            f"Use a shelf_depth of at most {min(below_limit, deepest_for_height):g} mm"
        )
    if shape.holds_insert and shape.label_length <= LABEL_FRONT_CORNER_RADIUS + LABEL_BACK_CORNER_RADIUS:
        raise WorkshopError(
            f"box {shape.number}: a {shape.shelf_depth:g} mm shelf has no room for a label insert. "
            "Use a deeper shelf_depth"
        )
    # Rounded, so that floating-point noise does not accept a shelf that ends exactly at the inner face of the wall.
    if round(shape.cavity_back_y - shape.shelf_front_y, SHELF_COMPARISON_DECIMALS) <= 0:
        raise WorkshopError(
            f"box {shape.number}: a {shape.shelf_depth:g} mm label shelf is hidden in the {shape.wall_thickness:g} mm "
            "back wall. Use a deeper shelf_depth or a thinner wall"
        )
    if shape.shelf_depth > shape.max_shelf_depth:
        raise WorkshopError(
            f"box {shape.number}: a {shape.shelf_depth:g} mm label shelf is too deep for {shape.height_units} height "
            f"units, because the limit is judged for a {DEFAULT_WALL_THICKNESS:g} mm wall, whatever wall the box has, "
            "and there the underside would end below the top of the floor. Use a shelf_depth of at most "
            f"{deepest_for_height:g} mm, or at least {shape.height_units_for_shelf(shape.shelf_depth)} height units"
        )


def build_box(shape: BoxShape, magnets: Magnets) -> tuple[Shape, Shape | None]:
    """The body, and the text that is inlaid in its shelf."""
    inside = cavity(shape)
    if shape.has_shelf:
        inside = inside - label_shelf(shape)
    body = box_outside(shape) - magnet_holes(shape, magnets) - inside
    if shape.holds_insert:
        return body - label_pocket(shape) + pocket_ribs(shape) - finger_notch(shape), None
    if shape.label:
        text = label_text(shape, shape.label)
        return body - text, text
    return body, None


def box_outside(shape: BoxShape) -> Shape:
    """The solid box with its feet, before the cavity and the holes are cut."""
    foot_top_z = FOOT_PROFILE[-1][0]
    walls = rounded_slab(shape.width, shape.length, BOX_CORNER_RADIUS, foot_top_z, shape.top_z)
    return walls + [foot(cell) for cell in shape.cells]


def foot(cell: Cell) -> Shape:
    """The solid foot under one cell, on z = 0, smaller than the cell by the clearance on each side."""
    width, length = cell.width - 2 * BOX_CLEARANCE_PER_SIDE, cell.length - 2 * BOX_CLEARANCE_PER_SIDE
    return Pos(cell.centre_x, cell.centre_y) * profile_stack(width, length, BOX_CORNER_RADIUS, FOOT_PROFILE)


def magnet_holes(shape: BoxShape, magnets: Magnets) -> list[Shape]:
    """The magnet holes of a box, which open at its underside, z = 0."""
    hole = Cylinder(MAGNET_HOLE_DIAMETER / 2, MAGNET_HOLE_DEPTH, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return [Pos(x, y) * hole for x, y in magnet_centres(shape, magnets)]


def magnet_centres(shape: BoxShape, magnets: Magnets) -> list[Point]:
    """X and Y of each magnet hole: none, the four at the corners of the whole box, or four per cell."""
    match magnets:
        case Magnets.NONE:
            return []
        case Magnets.CORNERS:
            return Cell(0, 0, shape.grid.width, shape.grid.length).magnet_centres
        case Magnets.ALL:
            return [centre for cell in shape.cells for centre in cell.magnet_centres]


def cavity(shape: BoxShape) -> Shape:
    """The space inside the walls, which narrows under the lip and is open at the top."""
    wall = shape.wall_thickness
    width, length = shape.width - 2 * wall, shape.length - 2 * wall
    corner_radius = max(BOX_CORNER_RADIUS - wall, MIN_CAVITY_CORNER_RADIUS)
    # The lip leaves the wall at 45 degrees, so the narrowing starts as far below the ledge as it goes inwards.
    lip_start_z = -LEDGE_BELOW_RIM - (LEDGE_INSET - wall)  # Above the rim, as in the lip's profile.
    straight_top_z = shape.rim_z + (lip_start_z if shape.has_lip else CUT_OVERSHOOT)
    straight = rounded_slab(width, length, corner_radius, FLOOR_TOP_Z, straight_top_z)
    straight = fillet(straight.edges().group_by(Axis.Z)[0], FLOOR_FILLET_RADIUS)
    if not shape.has_lip:
        return straight
    # The profile passes the top of the box by LIP_CUT_DEPTH, so it also cuts the flat land on the lip.
    profile = [(lip_start_z, wall), *LIP_PROFILE]
    lip = profile_stack(shape.width, shape.length, BOX_CORNER_RADIUS, profile, shape.rim_z)
    return straight + lip


def label_shelf(shape: BoxShape) -> Shape:
    """A shelf along the back wall, with an underside that prints without supports."""
    back_y = shape.length / 2
    shelf_back_bottom_z = shape.shelf_front_bottom_z - (back_y - shape.shelf_front_y) * SHELF_UNDERSIDE_SLOPE
    outline = [
        (shape.shelf_front_y, shape.shelf_top_z),
        (back_y, shape.shelf_top_z),
        (back_y, shelf_back_bottom_z),
        (shape.shelf_front_y, shape.shelf_front_bottom_z),
    ]
    if shape.holds_insert:
        # Up to the rim behind the ledge, so a box without a lip still has the pocket's back wall and rib.
        outline[1:2] = [
            (shape.pocket_back_y, shape.shelf_top_z),
            (shape.pocket_back_y, shape.rim_z),
            (back_y, shape.rim_z),
        ]
    return extrude(Plane.YZ * Polygon(*outline), shape.width / 2, both=True)
