"""The drawer config."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, model_validator
from pydantic.types import StringConstraints

from workshop.projects import Filament

from .parameters import GRID, PLATE_CLEARANCE, SHELF_DEPTH, TEXT_HEIGHT, WALL, WALL_RANGE

type LabelStyle = Literal["inlay", "insert"]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Magnets(StrEnum):
    NONE = "none"
    CORNERS = "corners"
    ALL = "all"


class BaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    drawer: tuple[PositiveFloat, PositiveFloat]
    edge_sides: tuple[Literal["left", "right", "front", "back"], ...] = ("right", "back")
    clearance: NonNegativeFloat = PLATE_CLEARANCE
    magnets: Magnets = Magnets.NONE
    filament: Filament = Filament.PLA

    @model_validator(mode="after")
    def check_drawer(self) -> Self:
        smallest = GRID + self.clearance
        if min(self.drawer) < smallest:
            raise ValueError(f"drawer must be at least {smallest:g} mm on each side, for one cell and the clearance")
        return self


class BoxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    size: tuple[PositiveInt, PositiveInt, PositiveInt]
    name: Text | None = None
    edge: Literal["x", "y", "both"] | None = None
    stacking_lip: bool = True
    label: Text | None = None
    label_shelf: bool | None = None
    label_style: LabelStyle = "inlay"
    label_filament: Filament | None = None
    shelf_depth: PositiveFloat = SHELF_DEPTH
    text_height: PositiveFloat = TEXT_HEIGHT
    wall: float = Field(default=WALL, ge=WALL_RANGE[0], le=WALL_RANGE[1])
    filament: Filament | None = None

    @model_validator(mode="after")
    def check_label(self) -> Self:
        if self.label is not None and self.label_shelf is False:
            raise ValueError("a label needs a shelf. Remove label or label_shelf = false")
        return self


class DrawerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    base: BaseConfig
    box: tuple[BoxConfig, ...] = ()
