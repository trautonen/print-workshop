"""The measures of a box that the parts of its solid share.

X and Y are measured from the centre of the box's cells. Heights are in Z, from the underside of the feet up.
"""

from dataclasses import dataclass

from .config import BoxConfig
from .parameters import (
    BOX_CLEARANCE_PER_SIDE,
    CELL_SIZE,
    FLOOR_TOP_Z,
    FOOT_BOTTOM_INSET,
    FOOT_SIDE_THICKNESS,
    GROOVE_MARGIN_PER_SIDE,
    HALF_CELL_SIZE,
    HEIGHT_UNIT,
    RIM_AND_RIDGE_HEIGHT,
    RIM_INNER_INSET,
    SEAT_HEIGHT_CORRECTION,
)


@dataclass(frozen=True)
class Footprint:
    """The lines that a foot or its hollow is inset from: their centre and the distances between them."""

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
    def feet(self) -> list[Footprint]:
        """The feet of the box.

        A direction has half pitch feet when requested, or when its cells are not a whole number.
        """
        return self.footprints(GROOVE_MARGIN_PER_SIDE)

    @property
    def hollows(self) -> list[Footprint]:
        """The hollow in each foot of a ribbed floor."""
        # On a groove side, the line of a hollow lies this far outside that of its foot, which keeps the side of the
        # hollow FOOT_SIDE_THICKNESS from the side of the foot.
        beyond_foot_line = self.inner_inset + FLOOR_TOP_Z - (FOOT_BOTTOM_INSET + FOOT_SIDE_THICKNESS)
        return self.footprints(GROOVE_MARGIN_PER_SIDE - beyond_foot_line)

    def footprints(self, groove_margin_per_side: float) -> list[Footprint]:
        """The footprint of each foot of the box, or of the hollow in each foot.

        `groove_margin_per_side` is the distance from the middle of a groove to each footprint line on that groove.
        """
        cells_x, cells_y, _ = self.config.size
        is_half_pitch_requested = self.config.half_pitch_grooves
        row_x, row_y = (
            footprint_row(cells, groove_margin_per_side, is_half_pitch_requested=is_half_pitch_requested)
            for cells in (cells_x, cells_y)
        )
        return [Footprint(centre_x, centre_y, width, length) for centre_x, width in row_x for centre_y, length in row_y]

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


def footprint_row(
    cells: float, groove_margin_per_side: float, *, is_half_pitch_requested: bool
) -> list[tuple[float, float]]:
    """For each foot in one direction, the centre of its two lines and the distance between them.

    The outlines of the foot or of its hollow are inset from these lines. A line on an outer cell line of the box stays
    there. A line on a groove is `groove_margin_per_side` from the middle of the groove, which lies on a cell line or,
    with half pitch grooves, also on a half cell line. A positive margin puts the line inside the cell or half cell of
    its foot or hollow, and a negative margin puts it beyond the middle of the groove.
    """
    pitch = HALF_CELL_SIZE if is_half_pitch_requested or not cells.is_integer() else CELL_SIZE
    count = round(cells * CELL_SIZE / pitch)
    row = []
    for index in range(count):
        low = (index - count / 2) * pitch
        high = low + pitch
        if index > 0:
            low += groove_margin_per_side
        if index < count - 1:
            high -= groove_margin_per_side
        row.append(((low + high) / 2, high - low))
    return row
