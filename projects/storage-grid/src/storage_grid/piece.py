"""The pieces that a frame is printed in, split on cell lines. X is the width and Y is the length."""

from dataclasses import dataclass
from functools import cache

from workshop.error import WorkshopError
from workshop.printer import Printer

from .cell import Frame
from .parameters import CELL_SIZE, NOZZLE_REACH_TOLERANCE, PIN_REACH


@dataclass(frozen=True)
class Piece:
    """The columns and rows of the frame that one piece covers."""

    columns: range
    rows: range


def check_max_piece_cells(max_piece_cells: int | None, frame: Frame) -> None:
    """Stops with a message when `max_piece_cells` is too large to limit any piece."""
    columns, rows = len(frame.column_widths), len(frame.row_lengths)
    largest_count = max(columns, rows)
    if max_piece_cells is None or max_piece_cells < largest_count:
        return
    advice = "Remove max_piece_cells"
    if largest_count > 1:
        advice += f" or make it smaller than {largest_count}"
    raise WorkshopError(
        f"frame: max_piece_cells = {max_piece_cells} has no effect "
        f"because the frame is {columns}x{rows} cells. {advice}"
    )


def frame_pieces(frame: Frame, max_piece_cells: int | None, printer: Printer) -> list[Piece]:
    """The pieces of the frame, from left to right and then from front to back.

    Each piece fits the nozzle that reaches the largest area. Stops with a message when a cell does not fit it.
    """
    nozzle = max(printer.nozzles, key=lambda nozzle: nozzle.reach_width * nozzle.reach_length)
    column_groups = split_cells(frame.column_widths, "X", nozzle.reach_width, max_piece_cells)
    row_groups = split_cells(frame.row_lengths, "Y", nozzle.reach_length, max_piece_cells)
    return [Piece(columns, rows) for rows in row_groups for columns in column_groups]


def split_cells(sizes: list[float], direction: str, nozzle_reach: float, max_cells: int | None) -> list[range]:
    """The fewest groups of neighbouring cells that each fit `nozzle_reach` and `max_cells`.

    Of the splits with that many groups, this is the one with the smallest sum of squared group sizes. A group that
    another one follows is longer by its guidance pins. Stops with a message when a cell does not fit `nozzle_reach`.
    """

    def group_size(start: int, end: int) -> float:
        pin_reach = PIN_REACH if end < len(sizes) else 0.0
        return sum(sizes[start:end]) + pin_reach

    def fits(start: int, end: int) -> bool:
        is_few_enough = max_cells is None or end - start <= max_cells
        return is_few_enough and group_size(start, end) <= nozzle_reach + NOZZLE_REACH_TOLERANCE

    for index, size in enumerate(sizes):
        if fits(index, index + 1):
            continue
        pins = f" with its {PIN_REACH:g} mm guidance pins" if index < len(sizes) - 1 else ""
        advice = (
            "Use a smaller area or no widened side in that direction"
            if nozzle_reach >= CELL_SIZE + PIN_REACH
            else "Choose a larger printer with --printer or in settings.local.toml"
        )
        raise WorkshopError(
            f"frame: a cell of {size:g} mm in {direction}{pins} does not fit the printer, "
            f"which has room for {nozzle_reach:g} mm. {advice}"
        )

    # Without the cache the time grows exponentially with the number of cells.
    @cache
    def best_split(start: int) -> tuple[int, float, tuple[range, ...]]:
        """The group count, the sum of squared sizes and the groups of the cells from `start` on."""
        if start == len(sizes):
            return 0, 0.0, ()
        splits = []
        for end in range(start + 1, len(sizes) + 1):
            if fits(start, end):
                count, squared_sum, groups = best_split(end)
                splits.append((count + 1, squared_sum + group_size(start, end) ** 2, (range(start, end), *groups)))
        return min(splits, key=lambda split: split[:2])

    return list(best_split(0)[2])
