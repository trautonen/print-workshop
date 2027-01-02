"""The sizes of a box that its body, its text and its label insert share.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

import math
from dataclasses import dataclass
from typing import Self

from workshop.filament import Filament
from workshop.model import BrimEars

from .cell import Baseplate, Cell, Grid
from .config import BoxConfig, LabelStyle
from .parameters import (
    BOX_CLEARANCE_PER_SIDE,
    BOX_WIDTH_BESIDE_LABEL,
    DEFAULT_WALL_THICKNESS,
    FLOOR_TOP_Z,
    HEIGHT_UNIT,
    INSERT_SHELF_BELOW_LEDGE,
    LABEL_LENGTH_CLEARANCE_PER_SIDE,
    LABEL_LINE_WIDTH,
    LABEL_THICKNESS,
    LABEL_WIDTH_CLEARANCE_PER_SIDE,
    LEDGE_BELOW_RIM,
    LEDGE_INSET,
    LIP_HEIGHT,
    MAX_LABEL_WIDTH,
    POCKET_DEPTH,
    POCKET_FRONT_WALL_THICKNESS,
    POCKET_LENGTH_CLEARANCE_PER_SIDE,
    SHELF_BELOW_RIM,
    SHELF_COMPARISON_DECIMALS,
    SHELF_FRONT_HEIGHT,
    SHELF_UNDERSIDE_SLOPE,
)


@dataclass(frozen=True)
class BoxShape:
    """The sizes of one box, calculated from its config and the baseplate it stands on.

    A box is centred on the origin and stands on z = 0, with its front at negative Y.
    """

    number: int
    """The place of the box in the config, counted from 1."""
    name: str
    grid: Grid
    height_units: int
    wall_thickness: float
    has_lip: bool
    has_shelf: bool
    shelf_depth: float
    label: str | None
    label_style: LabelStyle
    text_height: float
    filament: Filament
    brim_ears: BrimEars | None

    @classmethod
    def from_config(cls, number: int, config: BoxConfig, baseplate: Baseplate, default_filament: Filament) -> Self:
        columns, rows, height_units = config.size
        return cls(
            number=number,
            name=config.name or f"box {number}",
            grid=baseplate.box_grid(columns, rows, config.widened),
            height_units=height_units,
            wall_thickness=config.wall,
            has_lip=config.stacking_lip,
            has_shelf=config.has_shelf,
            shelf_depth=config.shelf_depth,
            label=config.label,
            label_style=config.label_style,
            text_height=config.text_height,
            filament=config.filament or default_filament,
            brim_ears=config.brim_ears,
        )

    @property
    def cells(self) -> list[Cell]:
        return self.grid.centred_cells

    @property
    def width(self) -> float:
        return self.grid.width - 2 * BOX_CLEARANCE_PER_SIDE

    @property
    def length(self) -> float:
        return self.grid.length - 2 * BOX_CLEARANCE_PER_SIDE

    @property
    def rim_z(self) -> float:
        """The height without the lip."""
        return self.height_units * HEIGHT_UNIT

    @property
    def top_z(self) -> float:
        return self.rim_z + LIP_HEIGHT if self.has_lip else self.rim_z

    @property
    def holds_insert(self) -> bool:
        return self.has_shelf and self.label_style == "insert"

    @property
    def ledge_z(self) -> float:
        """The lip's lower edge, which covers the back of the label pocket. A box without a lip has the same height."""
        return self.rim_z - LEDGE_BELOW_RIM

    @property
    def ledge_y(self) -> float:
        return self.length / 2 - LEDGE_INSET

    @property
    def opening_front_y(self) -> float:
        """The front edge of the opening at the top of the box.

        That is LEDGE_INSET behind the outer front face with a stacking lip, and wall_thickness behind it without one.
        """
        inset = LEDGE_INSET if self.has_lip else self.wall_thickness
        return inset - self.length / 2

    @property
    def cavity_back_y(self) -> float:
        """The inner face of the back wall."""
        return self.length / 2 - self.wall_thickness

    @property
    def shelf_top_z(self) -> float:
        return self.ledge_z - INSERT_SHELF_BELOW_LEDGE if self.holds_insert else self.rim_z - SHELF_BELOW_RIM

    @property
    def shelf_front_y(self) -> float:
        return self.length / 2 - DEFAULT_WALL_THICKNESS - self.shelf_depth

    @property
    def shelf_front_bottom_z(self) -> float:
        """The height of the lower edge of the shelf's front, where the sloped underside starts."""
        return self.shelf_top_z - SHELF_FRONT_HEIGHT

    @property
    def max_shelf_depth(self) -> float:
        """The deepest shelf_depth whose sloped underside meets a default wall's inner face at or above the floor top.

        A default wall is DEFAULT_WALL_THICKNESS thick. The wall thickness of the box does not change the limit.
        """
        # Rounded, so that floating-point noise does not refuse a shelf that ends exactly at the floor.
        return round((self.shelf_front_bottom_z - FLOOR_TOP_Z) / SHELF_UNDERSIDE_SLOPE, SHELF_COMPARISON_DECIMALS)

    @property
    def front_shelf_depth_limit(self) -> float:
        """The shelf_depth at which a shelf reaches the front edge of the opening.

        A shelf of exactly this depth is already refused, unlike one of max_shelf_depth.
        """
        return self.length / 2 - DEFAULT_WALL_THICKNESS - self.opening_front_y

    def height_units_for_shelf(self, shelf_depth: float) -> int:
        """The lowest number of height units, from that of the box up, that allows a shelf of this depth."""
        missing_height = (shelf_depth - self.max_shelf_depth) * SHELF_UNDERSIDE_SLOPE
        # Rounded, so that floating-point noise does not add a height unit.
        missing_units = math.ceil(round(missing_height / HEIGHT_UNIT, SHELF_COMPARISON_DECIMALS))
        return self.height_units + max(missing_units, 0)

    @property
    def label_width(self) -> float:
        """The width of the label insert, the same for every wall thickness.

        It follows the width of the box only up to a box 2 cells wide, so all wider boxes have a label of the same
        width.
        """
        return min(whole_lines(self.width - BOX_WIDTH_BESIDE_LABEL), MAX_LABEL_WIDTH)

    @property
    def label_length(self) -> float:
        room = self.ledge_y - self.shelf_front_y - POCKET_FRONT_WALL_THICKNESS
        return whole_lines(room - 2 * LABEL_LENGTH_CLEARANCE_PER_SIDE)

    @property
    def label_back_y(self) -> float:
        return self.ledge_y - LABEL_LENGTH_CLEARANCE_PER_SIDE

    @property
    def label_front_y(self) -> float:
        return self.label_back_y - self.label_length

    @property
    def label_centre_y(self) -> float:
        return (self.label_front_y + self.label_back_y) / 2

    @property
    def label_bottom_z(self) -> float:
        """The underside of the label insert, with its face flush with the shelf top."""
        return self.shelf_top_z - LABEL_THICKNESS

    @property
    def pocket_floor_z(self) -> float:
        return self.shelf_top_z - POCKET_DEPTH

    @property
    def pocket_width(self) -> float:
        return self.label_width + 2 * LABEL_WIDTH_CLEARANCE_PER_SIDE

    @property
    def pocket_length(self) -> float:
        clearance = POCKET_LENGTH_CLEARANCE_PER_SIDE[self.filament]
        # The clearances are added to each other first, which keeps floating-point noise out of the mesh.
        return self.label_length + (clearance.front + clearance.back)

    @property
    def pocket_back_y(self) -> float:
        """The back wall of the pocket.

        It is flush with the edge of the stacking lip where the back clearance is LABEL_LENGTH_CLEARANCE_PER_SIDE.
        """
        return self.label_back_y + POCKET_LENGTH_CLEARANCE_PER_SIDE[self.filament].back

    @property
    def pocket_front_y(self) -> float:
        return self.label_front_y - POCKET_LENGTH_CLEARANCE_PER_SIDE[self.filament].front

    @property
    def pocket_centre_y(self) -> float:
        clearance = POCKET_LENGTH_CLEARANCE_PER_SIDE[self.filament]
        # From the centre of the label, because the midpoint of the two walls differs by floating-point noise.
        return self.label_centre_y + (clearance.back - clearance.front) / 2


def whole_lines(size: float) -> float:
    """The size in mm, rounded to the nearest whole number of label lines."""
    return round(size / LABEL_LINE_WIDTH) * LABEL_LINE_WIDTH
