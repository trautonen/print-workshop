"""The config of a baseplate and its boxes."""

import math
from enum import ReprEnum, StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, model_validator
from pydantic.types import StringConstraints

from workshop.filament import Filament
from workshop.model import BrimEars

from .parameters import (
    CELL_SIZE,
    DEFAULT_AREA_MARGIN,
    DEFAULT_BASEPLATE_FLOOR,
    DEFAULT_NOZZLE_DIAMETER,
    DEFAULT_SHELF_DEPTH,
    DEFAULT_TEXT_HEIGHT,
    DEFAULT_WALL_THICKNESS,
    FINE_NOZZLE_DIAMETER,
    LEFTOVER_TOLERANCE,
    MAX_WALL_THICKNESS,
    MIN_TEXT_HEIGHT,
    MIN_WALL_THICKNESS,
    STANDARD_NOZZLE_DIAMETER,
)

type LabelStyle = Literal["inlay", "insert"]
type WidenedCells = Literal["x", "y", "both"]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Magnets(StrEnum):
    """Which magnet holes the boxes get. Unless the value is none, the baseplate has all four in every cell."""

    NONE = "none"
    CORNERS = "corners"
    ALL = "all"


class Floor(StrEnum):
    """Which floor the baseplate has.

    A solid floor is the normal baseplate. It has an opening in the middle of every cell, which saves filament.
    An open floor makes a shallow baseplate, which is a frame of the ridges only, without a floor.
    """

    SOLID = "solid"
    OPEN = "open"


class NozzleDiameter(float, ReprEnum):
    """The nozzle diameters in mm that a wall can be a whole multiple of."""

    FINE = FINE_NOZZLE_DIAMETER
    STANDARD = STANDARD_NOZZLE_DIAMETER


class BrimEarConfig(BaseModel):
    """The brim ear options that the baseplate and each box both take."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    brim_ear_diameter: float | None = None
    brim_ear_gap: float | None = None

    @model_validator(mode="after")
    def check_brim_ear_gap(self) -> Self:
        if "brim_ear_gap" in self.model_fields_set and self.brim_ear_diameter is None:
            raise ValueError(
                "brim_ear_gap has no effect because brim_ear_diameter is not set. "
                "Remove brim_ear_gap or add brim_ear_diameter"
            )
        return self

    @property
    def brim_ears(self) -> BrimEars | None:
        """The painted brim ears of the baseplate tiles or of the box. None without a brim_ear_diameter."""
        if self.brim_ear_diameter is None:
            return None
        return BrimEars(self.brim_ear_diameter, self.brim_ear_gap)


class BaseplateConfig(BrimEarConfig):
    """A baseplate, whose size is given either as an area in mm or as a grid in cells."""

    area: tuple[PositiveFloat, PositiveFloat] | None = None
    grid: tuple[PositiveInt, PositiveInt] | None = None
    widened: tuple[Literal["left", "right", "front", "back"], ...] = ("right", "back")
    margin: NonNegativeFloat = DEFAULT_AREA_MARGIN
    magnets: Magnets = Magnets.NONE
    floor: Floor = Floor(DEFAULT_BASEPLATE_FLOOR)
    filament: Filament = Filament.PLA

    @model_validator(mode="after")
    def check_area_or_grid(self) -> Self:
        if self.area is not None and self.grid is not None:
            raise ValueError("area and grid are both set. Remove one of them")
        if self.area is None and self.grid is None:
            raise ValueError("neither area nor grid is set. Add area or grid")
        return self

    @model_validator(mode="after")
    def check_grid_options(self) -> Self:
        if self.grid is None:
            return self
        # Each entry is an option of an area and why a grid does not use it.
        options = (
            ("margin", "grid already gives the size of the baseplate"),
            ("widened", "a grid has no leftover space"),
        )
        for option, reason in options:
            if option in self.model_fields_set:
                raise ValueError(
                    f"{option} has no effect because {reason}. Remove {option} or set area instead of grid"
                )
        return self

    @model_validator(mode="after")
    def check_area(self) -> Self:
        if self.area is None:
            return self
        smallest = CELL_SIZE + self.margin
        if min(self.area) - self.margin < CELL_SIZE - LEFTOVER_TOLERANCE:
            raise ValueError(
                f"area has no room for one cell and the margin. Make area at least {smallest:g} mm on each side"
            )
        return self

    @model_validator(mode="after")
    def check_magnets_floor(self) -> Self:
        if self.floor != Floor.SOLID and self.magnets != Magnets.NONE:
            raise ValueError(
                f'magnets = "{self.magnets}" needs a solid floor. Remove magnets or set floor = "{Floor.SOLID}"'
            )
        return self

    @model_validator(mode="after")
    def check_widened_sides(self) -> Self:
        for first, second in (("left", "right"), ("front", "back")):
            if first in self.widened and second in self.widened:
                raise ValueError(f"widened cannot have both {first} and {second}. Remove one of them")
        return self


class BoxConfig(BrimEarConfig):
    """A box, sized in cells and height units, which may have a label."""

    size: tuple[PositiveInt, PositiveInt, PositiveInt]
    name: Text | None = None
    widened: WidenedCells | None = None
    stacking_lip: bool = True
    label: Text | None = None
    label_shelf: bool | None = None
    label_style: LabelStyle = "inlay"
    label_filament: Filament | None = None
    shelf_depth: PositiveFloat = DEFAULT_SHELF_DEPTH
    text_height: float = Field(default=DEFAULT_TEXT_HEIGHT, ge=MIN_TEXT_HEIGHT)
    wall: float = Field(default=DEFAULT_WALL_THICKNESS, ge=MIN_WALL_THICKNESS, le=MAX_WALL_THICKNESS)
    filament: Filament | None = None

    @model_validator(mode="after")
    def check_label(self) -> Self:
        if self.label is not None and self.label_shelf is False:
            raise ValueError("a label needs a shelf. Remove label or set label_shelf = true")
        has_label = self.label is not None
        missing_shelf_reason = "the box has no label shelf"
        missing_label_reason = "the box has no label"
        # Each entry is an option, whether the box uses it, why it does not, and what to change.
        options = (
            ("shelf_depth", self.has_shelf, missing_shelf_reason, "Remove shelf_depth or set label_shelf = true"),
            ("label_style", self.has_shelf, missing_shelf_reason, "Remove label_style or set label_shelf = true"),
            ("text_height", has_label, missing_label_reason, "Remove text_height or add a label"),
            (
                "label_filament",
                has_label,
                missing_label_reason,
                'Remove label_filament or add a label with label_style = "insert"',
            ),
            (
                "label_filament",
                self.label_style == "insert",
                "an inlay label is part of the box",
                'Remove label_filament or set label_style = "insert"',
            ),
        )
        for option, is_used, reason, advice in options:
            if option in self.model_fields_set and not is_used:
                raise ValueError(f"{option} has no effect because {reason}. {advice}")
        return self

    @property
    def has_shelf(self) -> bool:
        """Whether the box has a label shelf."""
        return self.label is not None if self.label_shelf is None else self.label_shelf


class GridfinityConfig(BaseModel):
    """One baseplate, its boxes and the diameter of the nozzle that the boxes are printed with."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    nozzle_diameter: NozzleDiameter = NozzleDiameter(DEFAULT_NOZZLE_DIAMETER)
    baseplate: BaseplateConfig
    box: tuple[BoxConfig, ...] = ()

    @model_validator(mode="after")
    def check_nozzle_diameter_used(self) -> Self:
        if "nozzle_diameter" in self.model_fields_set and not self.box:
            raise ValueError(
                "nozzle_diameter has no effect because there is no box. Remove nozzle_diameter or add a box"
            )
        return self

    @model_validator(mode="after")
    def check_baseplate_filament(self) -> Self:
        is_used = any(box.filament is None for box in self.box)
        if "filament" in self.baseplate.model_fields_set and not is_used:
            raise ValueError(
                "baseplate: filament has no effect because no box uses it. "
                "Remove baseplate.filament or have a box that leaves filament out"
            )
        return self

    @model_validator(mode="after")
    def check_box_widened(self) -> Self:
        sides = self.baseplate.widened
        for number, box in enumerate(self.box, start=1):
            if box.widened in ("x", "both") and not {"left", "right"} & set(sides):
                raise ValueError(
                    f'box {number}: widened = "{box.widened}" needs left or right in baseplate.widened. '
                    "Add left or right to baseplate.widened, or change widened on the box"
                )
            if box.widened in ("y", "both") and not {"front", "back"} & set(sides):
                raise ValueError(
                    f'box {number}: widened = "{box.widened}" needs front or back in baseplate.widened. '
                    "Add front or back to baseplate.widened, or change widened on the box"
                )
        return self

    @model_validator(mode="after")
    def check_wall_multiple(self) -> Self:
        for number, box in enumerate(self.box, start=1):
            if not is_whole_multiple(box.wall, self.nozzle_diameter):
                advice = "Give wall a multiple of the nozzle diameter"
                if is_whole_multiple(box.wall, NozzleDiameter.FINE):
                    advice += f", or set nozzle_diameter = {NozzleDiameter.FINE:g}"
                raise ValueError(
                    f"box {number}: wall = {box.wall} is not a multiple of "
                    f"nozzle_diameter = {self.nozzle_diameter:g}. {advice}"
                )
        return self


def is_whole_multiple(size: float, step: float) -> bool:
    """Whether `size` is a whole multiple of `step`, apart from floating-point noise."""
    return math.isclose(size, round(size / step) * step)
