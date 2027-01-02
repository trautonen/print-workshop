"""The pocket in the shelf that holds the label insert, and the outline that the label and its pocket share.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

from build123d import Align, Axis, Box, Polygon, Pos, Rectangle, Sketch, extrude, fillet
from build123d.topology import Shape

from .box_shape import BoxShape
from .parameters import (
    BACK_RIB_END_MARGIN,
    BACK_RIB_REACH,
    CUT_OVERSHOOT,
    FRONT_RIB_REACH,
    LABEL_BACK_CORNER_RADIUS,
    LABEL_FRONT_CORNER_RADIUS,
    LABEL_LENGTH_CLEARANCE_PER_SIDE,
    MAX_FRONT_RIB_WIDTH,
    MIN_FRONT_RIB_END_MARGIN,
    NOTCH_WIDTH,
    POCKET_DEPTH,
    RIB_CATCH_BOTTOM_ABOVE_POCKET_FLOOR,
    RIB_CATCH_TOP_ABOVE_POCKET_FLOOR,
    RIB_ROOT_DEPTH,
    RIB_STEP_BOTTOM_ABOVE_POCKET_FLOOR,
    RIB_TAPER_WIDTH,
    RibReach,
)
from .profile import as_sketch


def label_pocket(shape: BoxShape) -> Shape:
    """The space from the pocket floor up to the ledge, in which the label sits."""
    outline = label_shaped_outline(
        shape.pocket_width,
        shape.pocket_length,
        shape.pocket_centre_y,
        LABEL_FRONT_CORNER_RADIUS + LABEL_LENGTH_CLEARANCE_PER_SIDE,
        LABEL_BACK_CORNER_RADIUS + LABEL_LENGTH_CLEARANCE_PER_SIDE,
    )
    return Pos(0, 0, shape.pocket_floor_z) * extrude(outline, shape.ledge_z - shape.pocket_floor_z)


def label_outline(shape: BoxShape) -> Sketch:
    """The outline of the label where it sits in the box."""
    return label_shaped_outline(
        shape.label_width,
        shape.label_length,
        shape.label_centre_y,
        LABEL_FRONT_CORNER_RADIUS,
        LABEL_BACK_CORNER_RADIUS,
    )


def label_shaped_outline(
    width: float, length: float, centre_y: float, front_radius: float, back_radius: float
) -> Sketch:
    """The form that the label and its pocket share, centred on X = 0 and on `centre_y`."""
    outline = Pos(0, centre_y) * Rectangle(width, length)
    outline = fillet(outline.vertices().group_by(Axis.Y)[0], front_radius)
    return as_sketch(fillet(outline.vertices().group_by(Axis.Y)[-1], back_radius))


def pocket_ribs(shape: BoxShape) -> list[Shape]:
    """The ribs that hold the label: one on the back wall of the pocket and two on its front wall.

    The label goes in with its back edge first, under the back rib, and its front is then pressed down on both sides of
    the tab. The back rib ends well before the corners of the pocket. Each front rib has a step under its catch and is
    centred between the finger notch and the end of the straight front wall.
    """
    straight_front_width = shape.label_width - 2 * LABEL_FRONT_CORNER_RADIUS
    front_width = min((straight_front_width - NOTCH_WIDTH) / 2 - 2 * MIN_FRONT_RIB_END_MARGIN, MAX_FRONT_RIB_WIDTH)
    front_centre_x = (straight_front_width + NOTCH_WIDTH) / 4
    front_rib = pocket_rib(shape, shape.pocket_front_y, front_width, FRONT_RIB_REACH, inward=1)
    back_width = shape.label_width - 2 * BACK_RIB_END_MARGIN
    back_rib = pocket_rib(shape, shape.pocket_back_y, back_width, BACK_RIB_REACH, inward=-1)
    return [Pos(-front_centre_x, 0, 0) * front_rib, Pos(front_centre_x, 0, 0) * front_rib, back_rib]


def pocket_rib(shape: BoxShape, wall_y: float, width: float, reach: RibReach, *, inward: int) -> Shape:
    """A rib of this width, centred on X = 0: a catch with a flat underside, which the label's lip catches on, and a
    flat top.

    A step of a smaller reach lies under the catch where `reach` has one. The reach of both tapers to nothing at both
    ends. `inward` is the sign of Y off the wall.
    """

    def tapered_slab(slab_reach: float, bottom_above_pocket_floor: float, top_above_pocket_floor: float) -> Shape:
        root_y, tip_y = wall_y - inward * RIB_ROOT_DEPTH, wall_y + inward * slab_reach
        end_x, tip_x = width / 2, width / 2 - RIB_TAPER_WIDTH
        outline = Polygon(
            (-end_x, root_y), (-end_x, wall_y), (-tip_x, tip_y), (tip_x, tip_y), (end_x, wall_y), (end_x, root_y)
        )
        # Upward whatever way the outline runs, which depends on `inward`.
        slab = extrude(outline, top_above_pocket_floor - bottom_above_pocket_floor, dir=(0, 0, 1))
        return Pos(0, 0, shape.pocket_floor_z + bottom_above_pocket_floor) * slab

    catch = tapered_slab(reach.catch, RIB_CATCH_BOTTOM_ABOVE_POCKET_FLOOR, RIB_CATCH_TOP_ABOVE_POCKET_FLOOR)
    if reach.step is None:
        return catch
    return catch + tapered_slab(reach.step, RIB_STEP_BOTTOM_ABOVE_POCKET_FLOOR, RIB_CATCH_BOTTOM_ABOVE_POCKET_FLOOR)


def finger_notch(shape: BoxShape) -> Shape:
    """The notch that cuts through the shelf's front between the front ribs."""
    # No further forward than the opening, so that the notch cuts neither the front wall nor the lip.
    front_y = max(shape.shelf_front_y - CUT_OVERSHOOT, shape.opening_front_y)
    back_y = shape.pocket_front_y + CUT_OVERSHOOT
    height = POCKET_DEPTH + CUT_OVERSHOOT
    notch = Box(NOTCH_WIDTH, back_y - front_y, height, align=(Align.CENTER, Align.MIN, Align.MIN))
    return Pos(0, front_y, shape.pocket_floor_z) * notch
