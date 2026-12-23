"""The sizes of a box that its body, its text and its label insert share."""

import math
from dataclasses import dataclass
from typing import Self

from workshop.projects import Filament

from .cells import Base, box_widths
from .config import BoxConfig, LabelStyle
from .parameters import (
    CELL_GAP,
    HEIGHT_UNIT,
    LABEL_CLEARANCE_PER_SIDE,
    LABEL_FRONT_WALL,
    LABEL_SIDE_WALL,
    LABEL_THICKNESS,
    LINE_WIDTH,
    LIP_INNER,
    SHELF_FRONT_FACE,
    SHELF_TOP_BELOW_RIM,
    SHELF_UNDERSIDE_ANGLE,
    WALL,
)


@dataclass(frozen=True)
class BoxShape:
    """The sizes of one box, calculated from its config and the baseplate it stands on.

    A box is centred on the origin and stands on z = 0, with its front at negative Y.
    """

    name: str
    widths_x: list[float]
    widths_y: list[float]
    units: int
    has_lip: bool
    has_shelf: bool
    shelf_depth: float
    text_height: float
    label: str | None
    label_style: LabelStyle
    wall: float
    filament: Filament
    label_filament: Filament

    @classmethod
    def from_config(cls, number: int, config: BoxConfig, base: Base, base_filament: Filament) -> Self:
        count_x, count_y, units = config.size
        filament = config.filament or base_filament
        return cls(
            name=config.name or f"box {number}",
            widths_x=box_widths(count_x, base.edge_extra_x, config.edge in ("x", "both"), base.edge_right),
            widths_y=box_widths(count_y, base.edge_extra_y, config.edge in ("y", "both"), base.edge_back),
            units=units,
            has_lip=config.stacking_lip,
            has_shelf=config.label is not None if config.label_shelf is None else config.label_shelf,
            shelf_depth=config.shelf_depth,
            text_height=config.text_height,
            label=config.label,
            label_style=config.label_style,
            wall=config.wall,
            filament=filament,
            label_filament=config.label_filament or filament,
        )

    @property
    def width(self) -> float:
        return sum(self.widths_x) - CELL_GAP

    @property
    def length(self) -> float:
        return sum(self.widths_y) - CELL_GAP

    @property
    def rim(self) -> float:
        return self.units * HEIGHT_UNIT

    @property
    def is_insert(self) -> bool:
        return self.label_style == "insert"

    @property
    def ledge_z(self) -> float:
        """Height of the lip edge, which the back of the insert pocket lies under, or the same height without a lip."""
        return self.rim + LIP_INNER[0][0]

    @property
    def ledge_y(self) -> float:
        return self.length / 2 - LIP_INNER[0][1]

    @property
    def shelf_top(self) -> float:
        if self.is_insert:
            return self.ledge_z - 0.2
        return self.rim - SHELF_TOP_BELOW_RIM

    @property
    def shelf_front_y(self) -> float:
        return self.length / 2 - WALL - self.shelf_depth

    @property
    def shelf_wall_z(self) -> float:
        """Height where the shelf's straight underside meets the inner wall."""
        slope = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
        return self.shelf_top - SHELF_FRONT_FACE - self.shelf_depth * slope

    @property
    def label_width(self) -> float:
        # From the default wall, so the label is the same whatever the box's own wall.
        room = self.width - 2 * WALL - 2 * LABEL_SIDE_WALL - 2 * LABEL_CLEARANCE_PER_SIDE
        return round(room / LINE_WIDTH) * LINE_WIDTH

    @property
    def label_depth(self) -> float:
        room = self.ledge_y - self.shelf_front_y - LABEL_FRONT_WALL - 2 * LABEL_CLEARANCE_PER_SIDE
        return round(room / LINE_WIDTH) * LINE_WIDTH

    @property
    def pocket_front_y(self) -> float:
        return self.ledge_y - self.label_depth - 2 * LABEL_CLEARANCE_PER_SIDE

    @property
    def pocket_width(self) -> float:
        return self.label_width + 2 * LABEL_CLEARANCE_PER_SIDE

    @property
    def insert_floor_z(self) -> float:
        return self.shelf_top - LABEL_THICKNESS
