"""The positioning frame: ridges round open cells.

The origin is at the centre of the frame, on its underside. X is the width, Y is the length, and Z points up. The outer
sides of the frame lie on the outer cell lines. A widened cell is larger by the leftover space of its direction.
"""

from build123d import Pos
from build123d.topology import Shape

from .cell import Frame
from .outline import profile_stack
from .parameters import (
    CUT_OVERSHOOT,
    RIDGE_BOTTOM_INSET,
    RIDGE_TOP_INSET,
    RIDGE_VERTICAL_FACE_HEIGHT,
    RIM_AND_RIDGE_HEIGHT,
)


def build_frame(frame: Frame) -> Shape:
    """The frame with one opening in each of its cells."""
    slab = profile_stack(frame.width, frame.length, [(0.0, 0.0), (RIM_AND_RIDGE_HEIGHT, 0.0)])
    vertical_face_inset = RIDGE_BOTTOM_INSET - RIDGE_VERTICAL_FACE_HEIGHT
    # The sides of an opening are vertical at the plate and keep their 45 degrees past the top of the frame.
    opening_profile = [
        (-CUT_OVERSHOOT, vertical_face_inset),
        (RIDGE_VERTICAL_FACE_HEIGHT, vertical_face_inset),
        (RIM_AND_RIDGE_HEIGHT + CUT_OVERSHOOT, RIDGE_TOP_INSET - CUT_OVERSHOOT),
    ]
    openings = [
        Pos(cell.centre_x, cell.centre_y) * profile_stack(cell.width, cell.length, opening_profile)
        for cell in frame.cells
    ]
    return slab - openings
