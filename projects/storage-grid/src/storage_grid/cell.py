"""The cells of the frame, where the outer column and row on the widened sides take the leftover space of an area.

The origin is at the centre of the cells. X is the width and Y is the length.
"""

from dataclasses import dataclass
from itertools import accumulate, product
from typing import Self

from workshop.error import WorkshopError

from .config import FrameConfig, StorageGridConfig
from .parameters import CELL_SIZE, LEFTOVER_TOLERANCE

type CentreAndSize = tuple[float, float]


@dataclass(frozen=True)
class Cell:
    """One rectangle of the frame, with its centre and size in mm."""

    centre_x: float
    centre_y: float
    width: float
    length: float


@dataclass(frozen=True)
class Frame:
    """The column widths from left to right and the row lengths from front to back of the frame, in mm."""

    column_widths: list[float]
    row_lengths: list[float]
    extra_width: float
    """The leftover space in mm that the widened column takes.

    It is 0 with `grid`, and when `widened` names neither left nor right, even if the area has leftover space in X.
    """
    extra_length: float
    """The leftover space in mm that the widened row takes.

    It is 0 with `grid`, and when `widened` names neither front nor back, even if the area has leftover space in Y.
    """
    is_right_column_widened: bool
    """Whether `extra_width`, which can be 0, goes to the right column or else to the left one."""
    is_back_row_widened: bool
    """Whether `extra_length`, which can be 0, goes to the back row or else to the front one."""

    @classmethod
    def from_config(cls, config: FrameConfig) -> Self:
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
            column_widths=cell_sizes(columns, extra_width, is_last_widened=is_right),
            row_lengths=cell_sizes(rows, extra_length, is_last_widened=is_back),
            extra_width=extra_width,
            extra_length=extra_length,
            is_right_column_widened=is_right,
            is_back_row_widened=is_back,
        )

    @property
    def width(self) -> float:
        return sum(self.column_widths)

    @property
    def length(self) -> float:
        return sum(self.row_lengths)

    @property
    def column_edges(self) -> list[float]:
        """X of every line between columns and of the two outer edges, from left to right."""
        return centred_edges(self.column_widths)

    @property
    def row_edges(self) -> list[float]:
        """Y of every line between rows and of the two outer edges, from front to back."""
        return centred_edges(self.row_lengths)

    @property
    def cells(self) -> list[Cell]:
        """The cells column by column, and in each column row by row."""
        columns = cell_centres_and_sizes(self.column_widths)
        rows = cell_centres_and_sizes(self.row_lengths)
        return [
            Cell(centre_x, centre_y, width, length) for (centre_x, width), (centre_y, length) in product(columns, rows)
        ]


def check_widened(config: StorageGridConfig, frame: Frame) -> None:
    """Stops with a message when a box or the frame is widened in a direction without leftover space."""
    has_space = {"x": frame.extra_width > 0, "y": frame.extra_length > 0}
    # Boxes come first: a widened box needs a side in frame.widened, so advice on the side alone would not last.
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
    if "widened" not in config.frame.model_fields_set:
        return
    for side in config.frame.widened:
        direction = "x" if side in ("left", "right") else "y"
        if not has_space[direction]:
            raise WorkshopError(
                f"frame: widened has {side}, but there is no leftover space in {direction.upper()}. "
                f"Remove {side} from frame.widened or change frame.area"
            )


def check_boxes_fit_frame(config: StorageGridConfig, frame: Frame) -> None:
    """Stops with a message when a box has more cells than the frame.

    A box that is not widened may also fit after a turn of 90 degrees.
    """
    columns, rows = len(frame.column_widths), len(frame.row_lengths)
    for number, box in enumerate(config.box, start=1):
        cells_x, cells_y, _ = box.size
        if cells_x <= columns and cells_y <= rows:
            continue
        problem = f"box {number}: {cells_x:g}x{cells_y:g} cells do not fit the {columns}x{rows} frame"
        if box.widened is not None:
            raise WorkshopError(
                f"{problem}, and a widened box cannot be turned. Make the box smaller or the frame larger"
            )
        if not (cells_y <= columns and cells_x <= rows):
            raise WorkshopError(f"{problem} in either orientation. Make the box smaller or the frame larger")


def cell_count_and_leftover(size: float) -> tuple[int, float]:
    """The number of whole cells in `size` and the leftover space beside them."""
    nearest_count = round(size / CELL_SIZE)
    if abs(size - nearest_count * CELL_SIZE) <= LEFTOVER_TOLERANCE:
        return nearest_count, 0.0
    return int(size // CELL_SIZE), size % CELL_SIZE


def cell_sizes(count: int, extra: float, *, is_last_widened: bool, size: float = CELL_SIZE) -> list[float]:
    """The sizes in mm of `count` cells, or of `count` half cells, along one direction.

    `size` is the size of each one before widening, and the last or else the first one takes `extra`.
    """
    sizes = [size] * count
    sizes[-1 if is_last_widened else 0] += extra
    return sizes


def cell_centres_and_sizes(sizes: list[float]) -> list[CentreAndSize]:
    """The centre and size of each cell or half cell in `sizes` along one direction, in a row centred on the origin."""
    low_edges = centred_edges(sizes)[:-1]
    return [(low_edge + size / 2, size) for low_edge, size in zip(low_edges, sizes, strict=True)]


def centred_edges(sizes: list[float]) -> list[float]:
    """Where each of `sizes` starts and where the last one ends, in a row centred on the origin."""
    return list(accumulate(sizes, initial=-sum(sizes) / 2))
