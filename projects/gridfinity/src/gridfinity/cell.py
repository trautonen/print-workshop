"""The cells that the baseplate and the boxes are made of.

The origin of a grid is its front left corner. X is its width and Y its length.
"""

from dataclasses import dataclass, replace
from itertools import accumulate, product
from typing import Self

from workshop.error import WorkshopError

from .config import BaseplateConfig, Floor, GridfinityConfig, Magnets, WidenedCells
from .parameters import (
    BASE_HEIGHT,
    CELL_SIZE,
    LEFTOVER_TOLERANCE,
    MAGNET_FLOOR_THICKNESS,
    MAGNET_FROM_CELL_EDGE,
    MAGNET_HOLE_DEPTH,
)

type Point = tuple[float, float]


@dataclass(frozen=True)
class Cell:
    """One rectangle of a grid, with its centre and size in mm."""

    centre_x: float
    centre_y: float
    width: float
    length: float

    @property
    def magnet_centres(self) -> list[Point]:
        from_centre_x = self.width / 2 - MAGNET_FROM_CELL_EDGE
        from_centre_y = self.length / 2 - MAGNET_FROM_CELL_EDGE
        return [
            (self.centre_x + side_x * from_centre_x, self.centre_y + side_y * from_centre_y)
            for side_x, side_y in product((-1, 1), repeat=2)
        ]


@dataclass(frozen=True)
class Grid:
    """The column widths from left to right and the row lengths from front to back, in mm."""

    column_widths: list[float]
    row_lengths: list[float]

    @property
    def width(self) -> float:
        return sum(self.column_widths)

    @property
    def length(self) -> float:
        return sum(self.row_lengths)

    @property
    def size_text(self) -> str:
        return f"{len(self.column_widths)} x {len(self.row_lengths)}"

    def fits_on(self, plate: "Grid") -> bool:
        """Whether the plate has enough columns and rows. A grid without widened cells can also be turned 90 degrees."""
        columns, rows = len(self.column_widths), len(self.row_lengths)
        plate_columns, plate_rows = len(plate.column_widths), len(plate.row_lengths)
        if columns <= plate_columns and rows <= plate_rows:
            return True
        has_widened_cells = max(*self.column_widths, *self.row_lengths) > CELL_SIZE
        return not has_widened_cells and rows <= plate_columns and columns <= plate_rows

    @property
    def column_edges(self) -> list[float]:
        """X of every line between columns, with the grid's left and right edge."""
        return list(accumulate(self.column_widths, initial=0.0))

    @property
    def row_edges(self) -> list[float]:
        """Y of every line between rows, with the grid's front and back edge."""
        return list(accumulate(self.row_lengths, initial=0.0))

    def cell(self, column: int, row: int) -> Cell:
        width, length = self.column_widths[column], self.row_lengths[row]
        return Cell(self.column_edges[column] + width / 2, self.row_edges[row] + length / 2, width, length)

    @property
    def cells(self) -> list[Cell]:
        return [
            self.cell(column, row)
            for column, row in product(range(len(self.column_widths)), range(len(self.row_lengths)))
        ]

    @property
    def centred_cells(self) -> list[Cell]:
        """The cells with the grid's centre on the origin."""
        return [
            replace(cell, centre_x=cell.centre_x - self.width / 2, centre_y=cell.centre_y - self.length / 2)
            for cell in self.cells
        ]


@dataclass(frozen=True)
class Baseplate:
    """The cells of the whole baseplate. The leftover space widens the column and row on the `widened` sides."""

    grid: Grid
    extra_width: float
    extra_length: float
    is_right_column_widened: bool
    is_back_row_widened: bool
    magnets: Magnets
    floor: Floor

    @classmethod
    def from_config(cls, config: BaseplateConfig) -> Self:
        if config.grid is None:
            assert config.area is not None
            width, length = (size - config.margin for size in config.area)
            columns, leftover_width = cell_count_and_leftover(width)
            rows, leftover_length = cell_count_and_leftover(length)
        else:
            columns, rows = config.grid
            leftover_width = leftover_length = 0.0
        is_right, is_back = "right" in config.widened, "back" in config.widened
        extra_width = leftover_width if is_right or "left" in config.widened else 0.0
        extra_length = leftover_length if is_back or "front" in config.widened else 0.0
        return cls(
            grid=Grid(
                cell_sizes(columns, extra_width, is_last_widened=is_right),
                cell_sizes(rows, extra_length, is_last_widened=is_back),
            ),
            extra_width=extra_width,
            extra_length=extra_length,
            is_right_column_widened=is_right,
            is_back_row_widened=is_back,
            magnets=config.magnets,
            floor=config.floor,
        )

    @property
    def base_height(self) -> float:
        """The height of the socket floor and of the magnet pads. It is 0 for a shallow baseplate, which has neither."""
        if self.floor == Floor.OPEN:
            return 0.0
        return BASE_HEIGHT if self.magnets == Magnets.NONE else MAGNET_FLOOR_THICKNESS + MAGNET_HOLE_DEPTH

    def box_grid(self, columns: int, rows: int, widened: WidenedCells | None) -> Grid:
        """The cells under a box, which can include the widened column or row."""
        extra_width = self.extra_width if widened in ("x", "both") else 0.0
        extra_length = self.extra_length if widened in ("y", "both") else 0.0
        return Grid(
            cell_sizes(columns, extra_width, is_last_widened=self.is_right_column_widened),
            cell_sizes(rows, extra_length, is_last_widened=self.is_back_row_widened),
        )


def check_widened(config: GridfinityConfig, baseplate: Baseplate) -> None:
    """Stops with a message when a box or the baseplate is widened in a direction without leftover space."""
    has_space = {"x": baseplate.extra_width > 0, "y": baseplate.extra_length > 0}
    # Boxes come first: a widened box needs a side in baseplate.widened, so advice on the side alone would not last.
    for number, box in enumerate(config.box, start=1):
        if box.widened is None:
            continue
        wanted = ("x", "y") if box.widened == "both" else (box.widened,)
        full = [direction.upper() for direction in wanted if not has_space[direction]]
        if not full:
            continue
        usable = [direction for direction in has_space if has_space[direction]]
        advice = f'Remove widened or use widened = "{usable[0]}"' if usable else "Remove widened"
        raise WorkshopError(
            f'box {number}: widened = "{box.widened}" has no leftover space in {" and ".join(full)}. {advice}'
        )
    if "widened" not in config.baseplate.model_fields_set:
        return
    for side in config.baseplate.widened:
        direction = "x" if side in ("left", "right") else "y"
        if not has_space[direction]:
            raise WorkshopError(
                f"baseplate: widened has {side}, but there is no leftover space in {direction.upper()}. "
                f"Remove {side} from baseplate.widened or change baseplate.area"
            )


def cell_count_and_leftover(size: float) -> tuple[int, float]:
    """The number of whole cells in `size` and the leftover space beside them."""
    nearest_count = round(size / CELL_SIZE)
    if abs(size - nearest_count * CELL_SIZE) <= LEFTOVER_TOLERANCE:
        return nearest_count, 0.0
    return int(size // CELL_SIZE), size % CELL_SIZE


def cell_sizes(count: int, extra: float, *, is_last_widened: bool) -> list[float]:
    """The sizes of `count` cells in mm along one direction, where the last or else the first cell takes `extra`."""
    sizes = [CELL_SIZE] * count
    sizes[-1 if is_last_widened else 0] += extra
    return sizes
