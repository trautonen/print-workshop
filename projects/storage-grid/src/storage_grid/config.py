"""The config of a frame and its boxes."""

from enum import ReprEnum, StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, model_validator

from workshop.model import BrimEars

from .parameters import (
    BOX_CELLS_STEP,
    CELL_SIZE,
    DEFAULT_AREA_MARGIN,
    DEFAULT_CORNERS,
    DEFAULT_FLAT_FLOOR_BEVEL,
    DEFAULT_FLOOR,
    DEFAULT_RIBBED_FLOOR_BEVEL,
    DEFAULT_WALL_THICKNESS,
    LEFTOVER_TOLERANCE,
    MIN_BOX_CELLS,
    THICK_WALL_THICKNESS,
    THIN_WALL_THICKNESS,
)

type BoxCells = Annotated[float, Field(ge=MIN_BOX_CELLS)]
type WidenedCells = Literal["x", "y", "both"]


class Floor(StrEnum):
    """The floor designs of a box, where a ribbed floor has a hollow in each foot and ribs between the hollows."""

    FLAT = "flat"
    RIBBED = "ribbed"


class Bevel(StrEnum):
    """The shapes of the bevel from a floor of a box up to its walls and ribs."""

    CURVED = "curved"
    STRAIGHT = "straight"


class Corners(StrEnum):
    """The shapes that the four outer corners of the whole frame can have."""

    ROUNDED = "rounded"
    SQUARE = "square"


class WallThickness(float, ReprEnum):
    """The wall thicknesses in mm that a box can have."""

    THIN = THIN_WALL_THICKNESS
    THICK = THICK_WALL_THICKNESS


class BrimEarConfig(BaseModel):
    """The options that paint brim ears on the exported parts of a frame or a box."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    brim_ear_diameter: float | None = None
    """Diameter of each brim ear in mm. Without it, there are no brim ears."""
    brim_ear_gap: float | None = None
    """Distance between each brim ear and the object in mm. Without it, the process preset decides."""

    @model_validator(mode="after")
    def check_brim_ear_gap(self) -> Self:
        if self.brim_ear_gap is not None and self.brim_ear_diameter is None:
            raise ValueError(
                "brim_ear_gap has no effect because there are no brim ears. "
                "Remove brim_ear_gap or add brim_ear_diameter"
            )
        return self

    @property
    def brim_ears(self) -> BrimEars | None:
        if self.brim_ear_diameter is None:
            return None
        return BrimEars(diameter=self.brim_ear_diameter, gap=self.brim_ear_gap)


class FrameConfig(BrimEarConfig):
    """The open frame that only positions the boxes, sized either as an area in mm or as a grid in cells."""

    area: tuple[PositiveFloat, PositiveFloat] | None = None
    """Width in X and length in Y of the space for the frame, in mm."""
    grid: tuple[PositiveInt, PositiveInt] | None = None
    """Cells in X and Y."""
    widened: tuple[Literal["left", "right", "front", "back"], ...] = ("right", "back")
    """The sides whose outer cells take the leftover space of the area."""
    margin: NonNegativeFloat = DEFAULT_AREA_MARGIN
    """How much smaller than the area the frame is, in mm and in total in each direction."""
    max_piece_cells: PositiveInt | None = None
    """Most cells that a piece of the frame has in X and in Y. Without it, only the size of the printer splits."""
    corners: Corners = Corners(DEFAULT_CORNERS)
    """The shape of the four outer corners of the whole frame."""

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
            ("margin", "grid already gives the size of the frame"),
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
    def check_widened_sides(self) -> Self:
        for first, second in (("left", "right"), ("front", "back")):
            if first in self.widened and second in self.widened:
                raise ValueError(f"widened cannot have both {first} and {second}. Remove one of them")
        return self


class BoxConfig(BrimEarConfig):
    """A stackable box, sized in cells and height units, with its floor design, bevel and wall thickness."""

    size: tuple[BoxCells, BoxCells, PositiveInt]
    """Cells in X, cells in Y, and height in units."""
    widened: WidenedCells | None = None
    """The directions in which the box also covers the leftover space of the frame."""
    floor: Floor = Floor(DEFAULT_FLOOR)
    bevel: Bevel = Field(
        default_factory=lambda data: Bevel(
            DEFAULT_FLAT_FLOOR_BEVEL if data["floor"] == Floor.FLAT else DEFAULT_RIBBED_FLOOR_BEVEL
        )
    )
    """Without it, the floor decides."""
    wall: WallThickness = WallThickness(DEFAULT_WALL_THICKNESS)
    half_pitch_grooves: bool = False
    """Whether the feet have half pitch also in a direction with a whole number of cells."""

    @model_validator(mode="after")
    def check_cell_multiples(self) -> Self:
        for cells in self.size[:2]:
            if cells % BOX_CELLS_STEP:
                raise ValueError(
                    f"size has {cells} cells, which is not a multiple of {BOX_CELLS_STEP:g}. "
                    f"Give the cells in X and Y in steps of {BOX_CELLS_STEP:g}"
                )
        return self

    @model_validator(mode="after")
    def check_half_pitch_grooves_used(self) -> Self:
        if "half_pitch_grooves" in self.model_fields_set and not any(cells.is_integer() for cells in self.size[:2]):
            raise ValueError(
                "half_pitch_grooves has no effect because neither direction has a whole number of cells, "
                "so both already have half pitch feet. Remove half_pitch_grooves"
            )
        return self


class StorageGridConfig(BaseModel):
    """One frame and its boxes, of which there may be none."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    frame: FrameConfig
    box: tuple[BoxConfig, ...] = ()

    @model_validator(mode="after")
    def check_box_widened(self) -> Self:
        sides = self.frame.widened
        for number, box in enumerate(self.box, start=1):
            if box.widened in ("x", "both") and not {"left", "right"} & set(sides):
                raise ValueError(
                    f'box {number}: widened = "{box.widened}" needs left or right in frame.widened. '
                    "Add left or right to frame.widened, or change widened on the box"
                )
            if box.widened in ("y", "both") and not {"front", "back"} & set(sides):
                raise ValueError(
                    f'box {number}: widened = "{box.widened}" needs front or back in frame.widened. '
                    "Add front or back to frame.widened, or change widened on the box"
                )
        return self
