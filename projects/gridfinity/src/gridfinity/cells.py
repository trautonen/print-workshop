"""The cells of a drawer: their widths, and where the magnets go."""

from dataclasses import dataclass
from typing import Self

from .config import BaseConfig, Magnets
from .parameters import GRID, LAYER_PLAIN, MAGNET_DEPTH, MAGNET_FLOOR, MAGNET_FROM_CELL_EDGE


def axis_widths(length: float, edge_at_end: bool) -> list[float]:
    count = int(length // GRID)
    widths = [GRID] * count
    widths[-1 if edge_at_end else 0] += length - count * GRID
    return widths


@dataclass(frozen=True)
class Base:
    """The cells of the drawer's baseplate. The outermost column and row on the edge sides are widened."""

    widths_x: list[float]
    widths_y: list[float]
    edge_right: bool
    edge_back: bool
    magnets: Magnets

    @classmethod
    def from_config(cls, config: BaseConfig) -> Self:
        width, depth = (size - config.clearance for size in config.drawer)
        edge_right, edge_back = "right" in config.edge_sides, "back" in config.edge_sides
        return cls(
            widths_x=axis_widths(width, edge_right),
            widths_y=axis_widths(depth, edge_back),
            edge_right=edge_right,
            edge_back=edge_back,
            magnets=config.magnets,
        )

    @property
    def layer_height(self) -> float:
        return MAGNET_FLOOR + MAGNET_DEPTH if self.magnets != Magnets.NONE else LAYER_PLAIN

    @property
    def edge_extra_x(self) -> float:
        return (self.widths_x[-1] if self.edge_right else self.widths_x[0]) - GRID

    @property
    def edge_extra_y(self) -> float:
        return (self.widths_y[-1] if self.edge_back else self.widths_y[0]) - GRID


def box_widths(count: int, extra: float, edge: bool, edge_at_end: bool) -> list[float]:
    widths = [GRID] * count
    if edge:
        widths[-1 if edge_at_end else 0] += extra
    return widths


def edges_of(widths: list[float]) -> list[float]:
    edges = [0.0]
    for width in widths:
        edges.append(edges[-1] + width)
    return edges


def magnet_positions(
    width: float, depth: float, mode: Magnets, cx: float, cy: float, span_w: float = 0.0, span_d: float = 0.0
) -> list[tuple[float, float]]:
    """Magnet centres in one cell, MAGNET_FROM_CELL_EDGE in from its corners.

    With mode "corners" only the ones at the outer corners of the box (span, centred on the origin) are kept.
    """
    positions = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = cx + sx * (width / 2 - MAGNET_FROM_CELL_EDGE)
            y = cy + sy * (depth / 2 - MAGNET_FROM_CELL_EDGE)
            near_x = span_w / 2 - abs(x) < GRID / 2
            near_y = span_d / 2 - abs(y) < GRID / 2
            if mode == Magnets.ALL or (near_x and near_y):
                positions.append((x, y))
    return positions
