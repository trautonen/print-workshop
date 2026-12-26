"""The positioning frame: ridges round open cells.

The origin is at the centre of the frame, on its underside. X is the width, Y is the length, and Z points up. The outer
sides of the frame lie on the outer cell lines.
"""

from build123d import GridLocations
from build123d.topology import Shape

from .outline import profile_stack
from .parameters import (
    CELL_SIZE,
    CUT_OVERSHOOT,
    RIDGE_BOTTOM_INSET,
    RIDGE_TOP_INSET,
    RIDGE_VERTICAL_FACE_HEIGHT,
    RIM_AND_RIDGE_HEIGHT,
)


def build_frame(cells_x: int, cells_y: int) -> Shape:
    """A frame of `cells_x` by `cells_y` cells."""
    frame = profile_stack(cells_x * CELL_SIZE, cells_y * CELL_SIZE, [(0.0, 0.0), (RIM_AND_RIDGE_HEIGHT, 0.0)])
    vertical_face_inset = RIDGE_BOTTOM_INSET - RIDGE_VERTICAL_FACE_HEIGHT
    # The sides of an opening are vertical at the plate and keep their 45 degrees past the top of the frame.
    opening = profile_stack(
        CELL_SIZE,
        CELL_SIZE,
        [
            (-CUT_OVERSHOOT, vertical_face_inset),
            (RIDGE_VERTICAL_FACE_HEIGHT, vertical_face_inset),
            (RIM_AND_RIDGE_HEIGHT + CUT_OVERSHOOT, RIDGE_TOP_INSET - CUT_OVERSHOOT),
        ],
    )
    openings = [location * opening for location in GridLocations(CELL_SIZE, CELL_SIZE, cells_x, cells_y)]
    return frame - openings
