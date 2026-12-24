"""The printers in printers/, and which one the local settings choose."""

import tomllib
from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    ValidationError,
    model_validator,
)

from workshop.errors import WorkshopError
from workshop.projects import describe_validation_error

PRINTERS_FOLDER = "printers"
LOCAL_SETTINGS_FILE = "settings.local.toml"


def check_range(reach: tuple[float, float]) -> tuple[float, float]:
    if reach[0] >= reach[1]:
        raise ValueError("the first value must be smaller than the second")
    return reach


Range = Annotated[tuple[NonNegativeFloat, PositiveFloat], AfterValidator(check_range)]


class Plate(BaseModel):
    """The plate's size in mm."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    width: PositiveFloat
    length: PositiveFloat


class Nozzle(BaseModel):
    """The part of the plate that a nozzle reaches, in mm from the plate's front left corner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    reach_x: Range
    reach_y: Range
    max_height: PositiveFloat

    @property
    def reach_width(self) -> float:
        return self.reach_x[1] - self.reach_x[0]

    @property
    def reach_length(self) -> float:
        return self.reach_y[1] - self.reach_y[0]

    def fits(self, width: float, length: float, height: float) -> bool:
        """Whether a part of this size fits, as it stands or turned by 90 degrees."""
        stands = width <= self.reach_width and length <= self.reach_length
        turned = length <= self.reach_width and width <= self.reach_length
        return height <= self.max_height and (stands or turned)


class Printer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    plate: Plate
    nozzles: tuple[Nozzle, ...] = Field(alias="nozzle", min_length=1)

    @model_validator(mode="after")
    def check_reach(self) -> Self:
        for nozzle in self.nozzles:
            if nozzle.reach_x[1] > self.plate.width:
                raise ValueError(f"reach_x of the {nozzle.name} nozzle ends outside the plate")
            if nozzle.reach_y[1] > self.plate.length:
                raise ValueError(f"reach_y of the {nozzle.name} nozzle ends outside the plate")
        return self


class LocalSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    printer: str


def printer_for(repository: Path, project_folder: Path) -> Printer:
    """The printer in the project's local settings, or else in the repository's."""
    for folder in (project_folder, repository):
        file = folder / LOCAL_SETTINGS_FILE
        if file.is_file():
            settings = read_file(repository, file, LocalSettings)
            if settings.printer not in printer_names(repository):
                raise WorkshopError(
                    f"{file.relative_to(repository)}: there is no printer {settings.printer}. "
                    f"Printers: {', '.join(printer_names(repository))}"
                )
            return load_printer(repository, settings.printer)
    choices = "\n".join(f'printer = "{name}"' for name in printer_names(repository))
    raise WorkshopError(f"no printer is set. Create {LOCAL_SETTINGS_FILE} in the repository with one of:\n{choices}")


def printer_names(repository: Path) -> list[str]:
    return sorted(file.stem for file in (repository / PRINTERS_FOLDER).glob("*.toml"))


def load_printer(repository: Path, name: str) -> Printer:
    return read_file(repository, repository / PRINTERS_FOLDER / f"{name}.toml", Printer)


def read_file[T: BaseModel](repository: Path, file: Path, model: type[T]) -> T:
    place = file.relative_to(repository)
    try:
        return model.model_validate(tomllib.loads(file.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkshopError("\n".join(f"{place}: {line}" for line in describe_validation_error(error))) from error
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkshopError(f"{place}: {error}") from error
