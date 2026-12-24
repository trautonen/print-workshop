"""The config of a baseplate and its boxes."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, model_validator
from pydantic.types import StringConstraints

from workshop.filament import Filament

from .parameters import (
    CELL_SIZE,
    DEFAULT_AREA_CLEARANCE,
    DEFAULT_SHELF_DEPTH,
    DEFAULT_TEXT_HEIGHT,
    DEFAULT_WALL_THICKNESS,
    MAX_WALL_THICKNESS,
    MIN_WALL_THICKNESS,
)

type LabelStyle = Literal["inlay", "insert"]
type WidenedCells = Literal["x", "y", "both"]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Magnets(StrEnum):
    NONE = "none"
    CORNERS = "corners"
    ALL = "all"


class BaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    area: tuple[PositiveFloat, PositiveFloat]
    edge_sides: tuple[Literal["left", "right", "front", "back"], ...] = ("right", "back")
    clearance: NonNegativeFloat = DEFAULT_AREA_CLEARANCE
    magnets: Magnets = Magnets.NONE
    filament: Filament = Filament.PLA

    @model_validator(mode="after")
    def check_area(self) -> Self:
        smallest = CELL_SIZE + self.clearance
        if min(self.area) < smallest:
            raise ValueError(f"area must be at least {smallest:g} mm on each side, for one cell and the clearance")
        return self


class BoxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    size: tuple[PositiveInt, PositiveInt, PositiveInt]
    name: Text | None = None
    edge: WidenedCells | None = None
    stacking_lip: bool = True
    label: Text | None = None
    label_shelf: bool | None = None
    label_style: LabelStyle = "inlay"
    label_filament: Filament | None = None
    shelf_depth: PositiveFloat = DEFAULT_SHELF_DEPTH
    text_height: PositiveFloat = DEFAULT_TEXT_HEIGHT
    wall: float = Field(default=DEFAULT_WALL_THICKNESS, ge=MIN_WALL_THICKNESS, le=MAX_WALL_THICKNESS)
    filament: Filament | None = None

    @model_validator(mode="after")
    def check_label(self) -> Self:
        if self.label is not None and self.label_shelf is False:
            raise ValueError("a label needs a shelf. Remove label or label_shelf = false")
        return self


class GridfinityConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    base: BaseConfig
    box: tuple[BoxConfig, ...] = ()
