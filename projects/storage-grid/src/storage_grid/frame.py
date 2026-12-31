"""The positioning frame: ridges round open cells, in one part or in pieces that are glued together.

The origin is at the centre of the frame, on its underside. X is the width, Y is the length, and Z points up. The outer
sides of the frame lie on the outer cell lines, and its four outer corners are rounded or square. A widened cell is
larger by the leftover space of its direction. A piece lies where it sits in the frame. Its joint faces are on cell
lines, with guidance pins on the right and back faces and slots for them in the left and front faces.
"""

from build123d import Align, Box, Location, Polygon, Pos, Rectangle, Rot, Sketch, extrude
from build123d.topology import Shape

from .cell import Frame
from .config import Corners
from .outline import CornerRadii, ProfilePoint, all_sides, profile_stack
from .parameters import (
    CUT_OVERSHOOT,
    INSIDE_CORNER_RADIUS,
    OUTSIDE_CORNER_RADIUS,
    PIN_CENTRE_FROM_JOINT_END,
    PIN_CLEARANCE_PER_SIDE,
    PIN_HEIGHT,
    PIN_REACH,
    PIN_ROOT_DEPTH,
    PIN_SLOT_EXTRA_DEPTH,
    PIN_SLOT_HEIGHT,
    PIN_TIP_CHAMFER,
    PIN_WIDTH,
    RIDGE_SLOPE_INSET_AT_PLATE,
    RIDGE_TOP_INSET,
    RIDGE_VERTICAL_FACE_HEIGHT,
    RIM_AND_RIDGE_HEIGHT,
)
from .piece import Piece


def build_frame(frame: Frame, corners: Corners) -> Shape:
    """The frame with one opening in each of its cells. `corners` shapes its outer corners, not those of an opening."""
    if corners == Corners.SQUARE:
        slab = extrude(Rectangle(frame.width, frame.length), RIM_AND_RIDGE_HEIGHT)
    else:
        slab_profile = [ProfilePoint(0.0, 0.0), ProfilePoint(RIM_AND_RIDGE_HEIGHT, 0.0)]
        slab_radii = CornerRadii.all_round(OUTSIDE_CORNER_RADIUS)
        slab = profile_stack(frame.width, frame.length, all_sides(slab_profile), slab_radii)
    vertical_face_inset = RIDGE_SLOPE_INSET_AT_PLATE - RIDGE_VERTICAL_FACE_HEIGHT
    # The sides of an opening are vertical at the plate and keep their 45 degrees past the top of the frame.
    opening_profile = [
        ProfilePoint(-CUT_OVERSHOOT, vertical_face_inset),
        ProfilePoint(RIDGE_VERTICAL_FACE_HEIGHT, vertical_face_inset),
        ProfilePoint(RIM_AND_RIDGE_HEIGHT + CUT_OVERSHOOT, RIDGE_TOP_INSET - CUT_OVERSHOOT),
    ]
    opening_radii = CornerRadii.all_round(INSIDE_CORNER_RADIUS)
    openings = [
        Pos(cell.centre_x, cell.centre_y)
        * profile_stack(cell.width, cell.length, all_sides(opening_profile), opening_radii)
        for cell in frame.cells
    ]
    return slab - openings


def build_frame_piece(frame: Frame, whole_frame: Shape, piece: Piece) -> Shape:
    """The share of `whole_frame` that the piece covers, where it lies, with the pins and slots of its joints."""
    left_x, right_x = frame.column_edges[piece.columns.start], frame.column_edges[piece.columns.stop]
    front_y, back_y = frame.row_edges[piece.rows.start], frame.row_edges[piece.rows.stop]
    share = Box(right_x - left_x, back_y - front_y, RIM_AND_RIDGE_HEIGHT, align=Align.MIN)
    body = (Pos(left_x, front_y) * share) & whole_frame

    pin = extrude(pin_outline(PIN_ROOT_DEPTH), PIN_HEIGHT)
    slot_outline = pin_outline(CUT_OVERSHOOT, PIN_CLEARANCE_PER_SIDE, PIN_SLOT_EXTRA_DEPTH)
    slot = Pos(0, 0, -CUT_OVERSHOOT) * extrude(slot_outline, PIN_SLOT_HEIGHT + CUT_OVERSHOOT)
    pin_places, slot_places = [], []
    if piece.columns.stop < len(frame.column_widths):
        pin_places += x_face_pin_places(right_x, front_y, back_y)
    if piece.rows.stop < len(frame.row_lengths):
        pin_places += y_face_pin_places(back_y, left_x, right_x)
    if piece.columns.start > 0:
        slot_places += x_face_pin_places(left_x, front_y, back_y)
    if piece.rows.start > 0:
        slot_places += y_face_pin_places(front_y, left_x, right_x)
    return body + [place * pin for place in pin_places] - [place * slot for place in slot_places]


def pin_outline(root_depth: float, clearance_per_side: float = 0.0, extra_depth: float = 0.0) -> Sketch:
    """The outline of a pin that points right from a joint face at x = 0.

    It starts `root_depth` to the left of the face. For its slot, it is grown by the clearance per side and the extra
    depth.
    """
    half_width = PIN_WIDTH / 2 + clearance_per_side
    tip_x = PIN_REACH + extra_depth
    return Polygon(
        (-root_depth, -half_width),
        (tip_x - PIN_TIP_CHAMFER, -half_width),
        (tip_x, -half_width + PIN_TIP_CHAMFER),
        (tip_x, half_width - PIN_TIP_CHAMFER),
        (tip_x - PIN_TIP_CHAMFER, half_width),
        (-root_depth, half_width),
    )


def x_face_pin_places(face_x: float, front_y: float, back_y: float) -> list[Location]:
    """Where the two pins stand on a joint face that runs along Y, pointing right."""
    return [Pos(face_x, y) for y in (front_y + PIN_CENTRE_FROM_JOINT_END, back_y - PIN_CENTRE_FROM_JOINT_END)]


def y_face_pin_places(face_y: float, left_x: float, right_x: float) -> list[Location]:
    """Where the two pins stand on a joint face that runs along X, pointing back."""
    return [
        Pos(x, face_y) * Rot(0, 0, 90)
        for x in (left_x + PIN_CENTRE_FROM_JOINT_END, right_x - PIN_CENTRE_FROM_JOINT_END)
    ]
