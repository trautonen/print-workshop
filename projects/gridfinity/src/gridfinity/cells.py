"""The cells that the baseplate and the boxes are made of.

The origin of a grid is its front left corner. X is its width and Y its length.
"""

from dataclasses import dataclass, replace
from itertools import accumulate, product
from typing import Self

from .config import BaseConfig, Magnets, WidenedCells
from .parameters import CELL_SIZE, MAGNET_FROM_CELL_EDGE

type Point = tuple[float, float]


@dataclass(frozen=True)
class Cell:
    center_x: float
    center_y: float
    width: float
    length: float

    @property
    def magnet_centers(self) -> list[Point]:
        from_center_x = self.width / 2 - MAGNET_FROM_CELL_EDGE
        from_center_y = self.length / 2 - MAGNET_FROM_CELL_EDGE
        return [
            (self.center_x + side_x * from_center_x, self.center_y + side_y * from_center_y)
            for side_x, side_y in product((-1, 1), repeat=2)
        ]


@dataclass(frozen=True)
class Grid:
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
    def centered_cells(self) -> list[Cell]:
        """The cells with the grid's centre on the origin."""
        return [
            replace(cell, center_x=cell.center_x - self.width / 2, center_y=cell.center_y - self.length / 2)
            for cell in self.cells
        ]


@dataclass(frozen=True)
class Baseplate:
    """The cells of the whole baseplate. The leftover space widens the column and row at the config's `edge_sides`."""

    grid: Grid
    extra_width: float
    extra_length: float
    is_right_column_widened: bool
    is_back_row_widened: bool
    magnets: Magnets

    @classmethod
    def from_config(cls, config: BaseConfig) -> Self:
        width, length = (size - config.clearance for size in config.area)
        is_right, is_back = "right" in config.edge_sides, "back" in config.edge_sides
        extra_width = width % CELL_SIZE if is_right or "left" in config.edge_sides else 0.0
        extra_length = length % CELL_SIZE if is_back or "front" in config.edge_sides else 0.0
        return cls(
            grid=Grid(
                cell_sizes(int(width // CELL_SIZE), extra_width, is_last_widened=is_right),
                cell_sizes(int(length // CELL_SIZE), extra_length, is_last_widened=is_back),
            ),
            extra_width=extra_width,
            extra_length=extra_length,
            is_right_column_widened=is_right,
            is_back_row_widened=is_back,
            magnets=config.magnets,
        )

    def box_grid(self, columns: int, rows: int, widened: WidenedCells | None) -> Grid:
        """The cells under a box, which can include the widened column or row."""
        extra_width = self.extra_width if widened in ("x", "both") else 0.0
        extra_length = self.extra_length if widened in ("y", "both") else 0.0
        return Grid(
            cell_sizes(columns, extra_width, is_last_widened=self.is_right_column_widened),
            cell_sizes(rows, extra_length, is_last_widened=self.is_back_row_widened),
        )


def cell_sizes(count: int, extra: float, *, is_last_widened: bool) -> list[float]:
    sizes = [CELL_SIZE] * count
    sizes[-1 if is_last_widened else 0] += extra
    return sizes
