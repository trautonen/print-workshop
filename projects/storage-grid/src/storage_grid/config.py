"""The config of a frame and its boxes."""

from enum import ReprEnum, StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from .parameters import (
    BOX_CELLS_STEP,
    DEFAULT_FLOOR,
    DEFAULT_WALL_THICKNESS,
    MIN_BOX_CELLS,
    THICK_WALL_THICKNESS,
    THIN_WALL_THICKNESS,
)

type BoxCells = Annotated[float, Field(ge=MIN_BOX_CELLS)]


class Floor(StrEnum):
    """The floor designs of a box, where a ribbed floor has a hollow in each foot and ribs between the hollows."""

    FLAT = "flat"
    RIBBED = "ribbed"


class WallThickness(float, ReprEnum):
    """The wall thicknesses in mm that a box can have."""

    THIN = THIN_WALL_THICKNESS
    THICK = THICK_WALL_THICKNESS


class FrameConfig(BaseModel):
    """The open frame that only positions the boxes, sized in cells."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    size: tuple[PositiveInt, PositiveInt]
    """Cells in X and Y."""


class BoxConfig(BaseModel):
    """A stackable box, sized in cells and height units, with its floor design and wall thickness."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    size: tuple[BoxCells, BoxCells, PositiveInt]
    """Cells in X, cells in Y, and height in units."""
    floor: Floor = Floor(DEFAULT_FLOOR)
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
    def check_boxes_fit_frame(self) -> Self:
        frame_x, frame_y = self.frame.size
        for number, box in enumerate(self.box, start=1):
            cells_x, cells_y, _ = box.size
            fits_as_given = cells_x <= frame_x and cells_y <= frame_y
            fits_turned = cells_y <= frame_x and cells_x <= frame_y
            if not (fits_as_given or fits_turned):
                raise ValueError(
                    f"box {number}: {cells_x:g}x{cells_y:g} cells do not fit the {frame_x}x{frame_y} frame "
                    "in either orientation. Make the box smaller or the frame larger"
                )
        return self
