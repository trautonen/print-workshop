"""The printers in printers/, and which one the --printer name or else the local settings choose."""

from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, NonNegativeFloat, PositiveFloat, model_validator

from workshop.error import WorkshopError
from workshop.filament import Filament
from workshop.toml_file import TomlTable, read_file

PRINTERS_FOLDER = "printers"
LOCAL_SETTINGS_FILE = "settings.local.toml"
LAYER_HEIGHT_TOLERANCE = 1e-6  # In mm. Layer heights that differ by less are the same, despite the rounding of floats.


def check_range(reach: tuple[float, float]) -> tuple[float, float]:
    """Stops with a message when the range does not end after it starts. Returns the range unchanged."""
    if reach[0] >= reach[1]:
        raise ValueError("the range does not end after it starts. Make the first value smaller than the second")
    return reach


Range = Annotated[tuple[NonNegativeFloat, PositiveFloat], AfterValidator(check_range)]


class Plate(TomlTable):
    """The plate's size in mm."""

    width: PositiveFloat
    length: PositiveFloat


class Nozzle(TomlTable):
    """The part of the plate that a nozzle reaches, in mm from the plate's front left corner."""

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


class ProcessProfile(TomlTable):
    """A system process profile and the layer height in mm that it is made for."""

    layer_height: PositiveFloat
    name: str

    def has_layer_height(self, layer_height: float) -> bool:
        """Whether the profile is made for this layer height."""
        return abs(self.layer_height - layer_height) <= LAYER_HEIGHT_TOLERANCE


class SlicerProfile(TomlTable):
    """What Bambu Studio and OrcaSlicer slice with: three system profiles (machine, process and filament) and the
    plate type.
    """

    machine: str
    """The name of the system machine profile."""
    plate: Literal["Engineering Plate", "High Temp Plate", "Textured PEI Plate", "Supertack Plate"]
    """The slicer's name of the plate type.

    The choices are the plate types that both slicers offer for selection, except the Cool Plate, which is left out on
    purpose. Both slicers replace a name that they do not know with the Cool Plate, without an error.
    """
    filament: dict[Filament, str]
    """The name of the system filament profile for each filament."""
    processes: tuple[ProcessProfile, ...] = Field(alias="process", min_length=1)
    """The process profiles to choose from by layer height."""

    @model_validator(mode="after")
    def check_layer_heights(self) -> Self:
        for thinner, thicker in pairwise(sorted(self.processes, key=lambda process: process.layer_height)):
            if thinner.has_layer_height(thicker.layer_height):
                raise ValueError(f"process {thicker.layer_height:g} is listed twice. Remove one entry")
        return self

    def closest_process(self, layer_height: float) -> ProcessProfile:
        """The process profile whose layer height is closest to this one, the thinner one of two equally close."""
        distance = min(abs(process.layer_height - layer_height) for process in self.processes)
        closest = [
            process
            for process in self.processes
            if abs(process.layer_height - layer_height) <= distance + LAYER_HEIGHT_TOLERANCE
        ]
        return min(closest, key=lambda process: process.layer_height)


class Printer(TomlTable):
    """A printer in printers/, with its plate, nozzles and slicer profile."""

    name: str
    plate: Plate
    nozzles: tuple[Nozzle, ...] = Field(alias="nozzle", min_length=1)
    slicer_profile: SlicerProfile | None = None
    """None for a printer that `workshop slice` cannot slice for."""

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


class LocalSettings(TomlTable):
    """The contents of a settings.local.toml file."""

    printer: str


def printer_for(repository: Path, project_folder: Path, name: str | None = None) -> Printer:
    """The printer called name if one is given, else the one in the project's local settings or the repository's."""
    if name is not None:
        return load_known_printer(repository, name, "--printer")
    for folder in (project_folder, repository):
        file = folder / LOCAL_SETTINGS_FILE
        if file.is_file():
            path = file.relative_to(repository)
            settings = read_file(repository, path, LocalSettings)
            return load_known_printer(repository, settings.printer, str(path))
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
    """The names of the printers in printers/, sorted."""
    return sorted(file.stem for file in (repository / PRINTERS_FOLDER).glob("*.toml"))


def load_printer(repository: Path, name: str) -> Printer:
    """The printer that the file of this name in printers/ describes."""
    return read_file(repository, f"{PRINTERS_FOLDER}/{name}.toml", Printer)
