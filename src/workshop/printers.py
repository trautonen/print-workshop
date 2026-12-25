"""The printers in printers/, and which one the --printer name or else the local settings choose."""

from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    model_validator,
)

from workshop.errors import WorkshopError
from workshop.toml_files import read_file

PRINTERS_FOLDER = "printers"
LOCAL_SETTINGS_FILE = "settings.local.toml"


def check_range(reach: tuple[float, float]) -> tuple[float, float]:
    if reach[0] >= reach[1]:
        raise ValueError("the range does not end after it starts. Make the first value smaller than the second")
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
                raise ValueError(
                    f"reach_x of the {nozzle.name} nozzle ends outside the plate. "
                    f"End it at the plate width of {self.plate.width:g} or less"
                )
            if nozzle.reach_y[1] > self.plate.length:
                raise ValueError(
                    f"reach_y of the {nozzle.name} nozzle ends outside the plate. "
                    f"End it at the plate length of {self.plate.length:g} or less"
                )
        return self


class LocalSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    printer: str


def printer_for(repository: Path, project_folder: Path, name: str | None = None) -> Printer:
    """The printer called name if one is given, else the one in the project's local settings or the repository's."""
    if name is not None:
        return load_known_printer(repository, name, "--printer")
    for folder in (project_folder, repository):
        file = folder / LOCAL_SETTINGS_FILE
        if file.is_file():
            settings = read_file(repository, file, LocalSettings)
            return load_known_printer(repository, settings.printer, str(file.relative_to(repository)))
    raise WorkshopError(
        f'no printer is set. Pass --printer, or write printer = "<name>" into {LOCAL_SETTINGS_FILE} in the repository. '
        f"Printers: {', '.join(printer_names(repository))}"
    )


def load_known_printer(repository: Path, name: str, source: str) -> Printer:
    """The printer of this name in printers/. The error for an unknown name names the source of the name."""
    if name not in printer_names(repository):
        raise WorkshopError(f'{source}: there is no printer "{name}". Printers: {", ".join(printer_names(repository))}')
    return load_printer(repository, name)


def printer_names(repository: Path) -> list[str]:
    return sorted(file.stem for file in (repository / PRINTERS_FOLDER).glob("*.toml"))


def load_printer(repository: Path, name: str) -> Printer:
    return read_file(repository, repository / PRINTERS_FOLDER / f"{name}.toml", Printer)
