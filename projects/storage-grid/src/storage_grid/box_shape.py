"""The measures of a box that the parts of its solid share.

X and Y are measured from the centre of the box's cells. Heights are in Z, from the underside of the feet up.
"""

from dataclasses import dataclass

from .config import BoxConfig
from .parameters import (
    BOX_CLEARANCE_PER_SIDE,
    CELL_SIZE,
    GROOVE_MARGIN_PER_SIDE,
    HALF_CELL_SIZE,
    HEIGHT_UNIT,
    RIM_AND_RIDGE_HEIGHT,
    RIM_INNER_INSET,
    SEAT_HEIGHT_CORRECTION,
)


@dataclass(frozen=True)
class Foot:
    """The lines that the outline of one foot is inset from: their centre and the distances between them."""

    centre_x: float
    centre_y: float
    width: float
    length: float


@dataclass(frozen=True)
class BoxShape:
    """The measures of a box that follow from its config."""

    config: BoxConfig

    @property
    def cells_width(self) -> float:
        """The width from cell line to cell line, not between the outside faces of the box."""
        return self.config.size[0] * CELL_SIZE

    @property
    def cells_length(self) -> float:
        """The length from cell line to cell line, not between the outside faces of the box."""
        return self.config.size[1] * CELL_SIZE

    @property
    def feet(self) -> list[Foot]:
        """The feet of the box.

        A direction has half pitch feet when requested, or when its cells are not a whole number.
        """
        cells_x, cells_y, _ = self.config.size
        is_half_pitch_requested = self.config.half_pitch_grooves
        return [
            Foot(centre_x, centre_y, width, length)
            for centre_x, width in foot_row(cells_x, is_half_pitch_requested=is_half_pitch_requested)
            for centre_y, length in foot_row(cells_y, is_half_pitch_requested=is_half_pitch_requested)
        ]

    @property
    def rim_z(self) -> float:
        """The height of the top of the rim."""
        return self.config.size[2] * HEIGHT_UNIT + RIM_AND_RIDGE_HEIGHT + SEAT_HEIGHT_CORRECTION

    @property
    def inner_inset(self) -> float:
        """From the cell line to the inner face of the wall."""
        return BOX_CLEARANCE_PER_SIDE + self.config.wall

    @property
    def rim_chamfer_bottom_z(self) -> float:
        """Where the 45 degree chamfer from the inner face to the top of the rim starts."""
        return self.rim_z - (self.inner_inset - RIM_INNER_INSET)


def foot_row(cells: float, *, is_half_pitch_requested: bool) -> list[tuple[float, float]]:
    """The centre and width of each foot in one direction, between the two lines that its outline is inset from.

    A line on an outer cell line of the box stays there. A line on a groove lies the groove margin inside its foot.
    """
    pitch = HALF_CELL_SIZE if is_half_pitch_requested or not cells.is_integer() else CELL_SIZE
    count = round(cells * CELL_SIZE / pitch)
    row = []
    for index in range(count):
        low = (index - count / 2) * pitch
        high = low + pitch
        if index > 0:
            low += GROOVE_MARGIN_PER_SIDE
        if index < count - 1:
            high -= GROOVE_MARGIN_PER_SIDE
        row.append(((low + high) / 2, high - low))
    return row
