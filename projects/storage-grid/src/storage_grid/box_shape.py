"""The measures of a box that its solid and its painted seams follow.

They include the columns of feet where the wall seams run.

X and Y are measured from the centre of the area that the box covers: its cells, plus the leftover space of the frame in
the directions in which the box is widened. Heights are in Z, from the underside of the feet up.
"""

from dataclasses import dataclass

from .cell import CentreAndSize, Frame, cell_centres_and_sizes, cell_sizes
from .config import BoxConfig
from .parameters import (
    BOX_CLEARANCE_PER_SIDE,
    CELL_SIZE,
    FLOOR_STRAIGHT_BEVEL_HEIGHT,
    FOOT_BOTTOM_INSET,
    FOOT_FLOOR_THICKNESS,
    FOOT_SIDE_THICKNESS,
    GROOVE_EXTRA_CLEARANCE_PER_SIDE,
    HALF_CELL_SIZE,
    HEIGHT_UNIT,
    RIM_AND_RIDGE_HEIGHT,
    RIM_INNER_INSET,
    SEAT_HEIGHT_CORRECTION,
)


@dataclass(frozen=True)
class Footprint:
    """The lines that a foot or its hollow is inset from: their centre and the distances between them.

    It also holds the column and row of the foot. A hollow has the column and row of the foot that it is in.
    """

    centre_x: float
    centre_y: float
    width: float
    length: float
    column: int
    """The column of the foot, counted from the left, starting at zero."""
    row: int
    """The row of the foot, counted from the front, starting at zero."""


@dataclass(frozen=True)
class BoxShape:
    """The measures of a box that follow from its config and, for a widened box, from the frame.

    They include the columns of feet where the wall seams run.
    """

    config: BoxConfig
    frame: Frame

    @property
    def extra_width(self) -> float:
        """The leftover space of the frame that the box covers in X."""
        return self.frame.extra_width if self.config.widened in ("x", "both") else 0.0

    @property
    def extra_length(self) -> float:
        """The leftover space of the frame that the box covers in Y."""
        return self.frame.extra_length if self.config.widened in ("y", "both") else 0.0

    @property
    def cells_width(self) -> float:
        """The width of the area that the box covers, from outer cell line to outer cell line.

        This is not the width between the outside faces of the box. It includes the leftover space in X when the box is
        widened in that direction.
        """
        return self.config.size[0] * CELL_SIZE + self.extra_width

    @property
    def cells_length(self) -> float:
        """The length of the area that the box covers, from outer cell line to outer cell line.

        This is not the length between the outside faces of the box. It includes the leftover space in Y when the box is
        widened in that direction.
        """
        return self.config.size[1] * CELL_SIZE + self.extra_length

    @property
    def feet(self) -> list[Footprint]:
        """The feet of the box.

        A direction has half pitch feet when requested, or when its cells are not a whole number.
        """
        return self.footprints(GROOVE_EXTRA_CLEARANCE_PER_SIDE)

    @property
    def foot_column_count(self) -> int:
        """How many columns of feet the box has, where half pitch feet count."""
        columns, _ = self.footprint_grid(GROOVE_EXTRA_CLEARANCE_PER_SIDE)
        return len(columns)

    @property
    def foot_row_count(self) -> int:
        """How many rows of feet the box has, where half pitch feet count."""
        _, rows = self.footprint_grid(GROOVE_EXTRA_CLEARANCE_PER_SIDE)
        return len(rows)

    @property
    def has_grooves(self) -> bool:
        """Whether grooves run under the box, between its feet. A box with one foot has none."""
        return self.foot_column_count * self.foot_row_count > 1

    @property
    def outside_seam_column(self) -> int:
        """The column of feet where the seam of the outside wall runs up at the back.

        It is the middle column, or the left one of the two middle ones.
        """
        return (self.foot_column_count - 1) // 2

    @property
    def inside_seam_column(self) -> int:
        """The column of feet where the seam of the inside wall runs up at the front.

        It is the middle column, or the right one of the two middle ones.
        """
        return self.foot_column_count // 2

    @property
    def hollows(self) -> list[Footprint]:
        """The hollow in each foot of a ribbed floor."""
        # On a groove side, the line of a hollow lies this far outside that of its foot, which keeps the side of the
        # hollow FOOT_SIDE_THICKNESS from the side of the foot with the straight bevel. The curved bevel uses the same
        # line, so that the faces of the ribs and walls do not depend on the bevel.
        straight_bevel_top_z = FOOT_FLOOR_THICKNESS + FLOOR_STRAIGHT_BEVEL_HEIGHT
        beyond_foot_line = self.wall_inner_inset + straight_bevel_top_z - (FOOT_BOTTOM_INSET + FOOT_SIDE_THICKNESS)
        return self.footprints(GROOVE_EXTRA_CLEARANCE_PER_SIDE - beyond_foot_line)

    def footprints(self, groove_extra_clearance_per_side: float) -> list[Footprint]:
        """The footprint of each foot of the box, or of the hollow in each foot, column by column from the front.

        `groove_extra_clearance_per_side` is the distance from the middle of a groove to each footprint line on that
        groove.
        """
        columns, rows = self.footprint_grid(groove_extra_clearance_per_side)
        return [
            Footprint(centre_x, centre_y, width, length, column, row)
            for column, (centre_x, width) in enumerate(columns)
            for row, (centre_y, length) in enumerate(rows)
        ]

    def footprint_grid(self, groove_extra_clearance_per_side: float) -> tuple[list[CentreAndSize], list[CentreAndSize]]:
        """The `footprint_row` of the columns in X and that of the rows in Y."""
        cells_x, cells_y, _ = self.config.size
        is_half_pitch_requested = self.config.half_pitch_grooves
        columns = footprint_row(
            cells_x,
            groove_extra_clearance_per_side,
            is_half_pitch_requested=is_half_pitch_requested,
            extra=self.extra_width,
            is_last_widened=self.frame.is_right_column_widened,
        )
        rows = footprint_row(
            cells_y,
            groove_extra_clearance_per_side,
            is_half_pitch_requested=is_half_pitch_requested,
            extra=self.extra_length,
            is_last_widened=self.frame.is_back_row_widened,
        )
        return columns, rows

    @property
    def rim_z(self) -> float:
        """The height of the top of the rim."""
        return self.config.size[2] * HEIGHT_UNIT + RIM_AND_RIDGE_HEIGHT + SEAT_HEIGHT_CORRECTION

    @property
    def wall_inner_inset(self) -> float:
        """From the cell line to the inner face of the wall."""
        return BOX_CLEARANCE_PER_SIDE + self.config.wall

    @property
    def rim_chamfer_bottom_z(self) -> float:
        """Where the 45 degree chamfer from the inner face to the top of the rim starts."""
        return self.rim_z - (self.wall_inner_inset - RIM_INNER_INSET)


def footprint_row(
    cells: float,
    groove_extra_clearance_per_side: float,
    *,
    is_half_pitch_requested: bool,
    extra: float,
    is_last_widened: bool,
) -> list[CentreAndSize]:
    """For each foot in one direction, the centre of its two lines and the distance between them.

    The outlines of the foot or of its hollow are inset from these lines. The last foot, or else the first, is longer by
    `extra`. A line on an outer edge of the box's area stays there. A line on a groove is
    `groove_extra_clearance_per_side` from the middle of the groove, which lies on a cell line of the frame or, with
    half pitch grooves, also on a half cell line. A positive value of `groove_extra_clearance_per_side` puts the line
    inside the cell or half cell of its foot or hollow, and a negative value puts it beyond the middle of the groove.
    """
    pitch = HALF_CELL_SIZE if is_half_pitch_requested or not cells.is_integer() else CELL_SIZE
    count = round(cells * CELL_SIZE / pitch)
    sizes = cell_sizes(count, extra, is_last_widened=is_last_widened, size=pitch)
    row = []
    for index, (centre, size) in enumerate(cell_centres_and_sizes(sizes)):
        low = centre - size / 2
        high = centre + size / 2
        if index > 0:
            low += groove_extra_clearance_per_side
        if index < count - 1:
            high -= groove_extra_clearance_per_side
        row.append(((low + high) / 2, high - low))
    return row
