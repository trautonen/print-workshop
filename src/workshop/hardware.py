"""Sizes of screws, nuts and washers, and the clearance of each kind of fit."""

import math
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from workshop.errors import WorkshopError
from workshop.projects import SETTINGS_FILE, Filament, describe_validation_error, find_clone, read_settings

HARDWARE_FOLDER = "hardware"
SIZES_FILE = "screws.toml"
FITS_FILE = "fits.toml"
STOCK_FILE = "stock.local.toml"

type Head = Literal["button", "cylinder", "countersunk"]
type ScrewKey = tuple[str, float]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
FitName = Annotated[str, StringConstraints(pattern=r"^[a-z]+(_[a-z]+)*$")]


@dataclass(frozen=True)
class Screw:
    type: str
    diameter: float
    length: float
    standard: str | None
    head: Head
    head_diameter: float
    head_height: float
    head_angle: float | None
    """Full angle of a countersunk head's cone, in degrees."""
    pilot_diameter: float | None
    """Hole that a wood screw cuts its thread into."""


@dataclass(frozen=True)
class Nut:
    diameter: float
    across_flats: float
    thickness: float


@dataclass(frozen=True)
class Washer:
    diameter: float
    inner_diameter: float
    outer_diameter: float
    thickness: float


@dataclass(frozen=True)
class Fit:
    name: str
    clearance_per_side: float
    use_for: str
    not_for: str | None
    filament: Mapping[Filament, float]
    """Clearances of the filaments that differ."""


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ScrewSize(Entry):
    type: Text
    diameter: PositiveFloat
    standard: Text | None = None
    head: Head
    head_diameter: PositiveFloat
    head_height: PositiveFloat | None = None
    head_angle: Annotated[float, Field(gt=0, lt=180)] | None = None
    pilot_diameter: PositiveFloat | None = None
    dimensions_from: Literal["standard", "measured"]

    @model_validator(mode="after")
    def check_head(self) -> Self:
        required, other = "head_height", "head_angle"
        if self.head == "countersunk":
            required, other = other, required
        if getattr(self, required) is None:
            raise ValueError(f"a {self.head} head needs {required}")
        if getattr(self, other) is not None:
            raise ValueError(f"a {self.head} head takes no {other}")
        if self.head_diameter <= self.diameter:
            raise ValueError("head_diameter must be larger than diameter")
        return self

    @property
    def height(self) -> float:
        if self.head_height is not None:
            return self.head_height
        assert self.head_angle is not None
        return (self.head_diameter - self.diameter) / 2 / math.tan(math.radians(self.head_angle / 2))


class NutSize(Entry):
    diameter: PositiveFloat
    standard: Text | None = None
    across_flats: PositiveFloat
    thickness: PositiveFloat
    dimensions_from: Literal["standard", "measured"]


class WasherSize(Entry):
    diameter: PositiveFloat
    standard: Text | None = None
    inner_diameter: PositiveFloat
    outer_diameter: PositiveFloat
    thickness: PositiveFloat
    dimensions_from: Literal["standard", "measured"]


class SizesFile(Entry):
    screw: tuple[ScrewSize, ...] = ()
    nut: tuple[NutSize, ...] = ()
    washer: tuple[WasherSize, ...] = ()


class FitEntry(Entry):
    clearance_per_side: NonNegativeFloat
    use_for: Text
    not_for: Text | None = None
    filament: dict[Filament, NonNegativeFloat] = {}


class OwnedLengths(Entry):
    type: Text
    diameter: PositiveFloat
    lengths: Annotated[tuple[PositiveFloat, ...], Field(min_length=1)]


class StockEntries(Entry):
    screw: tuple[OwnedLengths, ...] = ()


@dataclass(frozen=True)
class Catalogue:
    """Hardware sizes, and clearances for one filament."""

    filament: Filament
    screws: Mapping[ScrewKey, ScrewSize]
    nuts: Mapping[float, NutSize]
    washers: Mapping[float, WasherSize]
    fits: Mapping[str, Fit]
    owned_lengths: Mapping[ScrewKey, tuple[float, ...]] | None
    """None when there is no list of owned lengths. Every length is then allowed."""

    def screw(self, type: str, *, diameter: float, length: float) -> Screw:
        types = sorted({known_type for known_type, _ in self.screws})
        if type not in types:
            raise WorkshopError(f"there is no screw type {type}. Types: {', '.join(types)}")
        size = self.screws.get((type, diameter))
        if size is None:
            diameters = [known for known_type, known in self.screws if known_type == type]
            raise WorkshopError(f"there is no {type} with diameter {diameter:g}. Diameters: {join_sizes(diameters)}")
        if self.owned_lengths is not None:
            lengths = self.owned_lengths.get((type, diameter), ())
            if length not in lengths:
                raise WorkshopError(
                    f"{type} {diameter:g} x {length:g} is not in {HARDWARE_FOLDER}/{STOCK_FILE}. "
                    f"Lengths there: {join_sizes(lengths)}"
                )
        return Screw(
            type=type,
            diameter=size.diameter,
            length=length,
            standard=size.standard,
            head=size.head,
            head_diameter=size.head_diameter,
            head_height=size.height,
            head_angle=size.head_angle,
            pilot_diameter=size.pilot_diameter,
        )

    def nut(self, *, diameter: float) -> Nut:
        size = self.nuts.get(diameter)
        if size is None:
            raise WorkshopError(f"there is no nut with diameter {diameter:g}. Diameters: {join_sizes(self.nuts)}")
        return Nut(size.diameter, size.across_flats, size.thickness)

    def washer(self, *, diameter: float) -> Washer:
        size = self.washers.get(diameter)
        if size is None:
            raise WorkshopError(f"there is no washer with diameter {diameter:g}. Diameters: {join_sizes(self.washers)}")
        return Washer(size.diameter, size.inner_diameter, size.outer_diameter, size.thickness)

    def clearance(self, fit: str) -> float:
        """Clearance per side."""
        if fit not in self.fits:
            raise WorkshopError(f"there is no fit {fit}. Fits: {', '.join(self.fits)}")
        return self.fits[fit].filament.get(self.filament, self.fits[fit].clearance_per_side)

    def fitted(self, size: float, fit: str) -> float:
        """The size to model, for a real object of this size."""
        return size + 2 * self.clearance(fit)


def load_catalogue(folder: Path, filament: Filament) -> Catalogue:
    sizes = read_file(folder / SIZES_FILE, SizesFile)
    screws = index_screws(folder / SIZES_FILE, sizes.screw)
    return Catalogue(
        filament=filament,
        screws=screws,
        nuts=index_diameters(folder / SIZES_FILE, "nut", sizes.nut),
        washers=index_diameters(folder / SIZES_FILE, "washer", sizes.washer),
        fits=load_fits(folder),
        owned_lengths=load_owned_lengths(folder / STOCK_FILE, screws),
    )


def catalogue_for(module_file: str) -> Catalogue:
    """The catalogue for the project that contains a module. Call it with `__file__`."""
    module = Path(module_file).resolve()
    for folder in module.parents:
        if (folder / SETTINGS_FILE).is_file():
            return load_catalogue(find_clone(folder) / HARDWARE_FOLDER, read_settings(folder).filament)
    raise WorkshopError(f"{module.name} is not inside a project")


def load_fits(folder: Path) -> dict[str, Fit]:
    entries = read_file(folder / FITS_FILE, dict[FitName, FitEntry])
    return {
        name: Fit(name, entry.clearance_per_side, entry.use_for, entry.not_for, entry.filament)
        for name, entry in entries.items()
    }


def load_owned_lengths(file: Path, screws: Mapping[ScrewKey, ScrewSize]) -> dict[ScrewKey, tuple[float, ...]] | None:
    if not file.exists():
        return None
    entries = index_screws(file, read_file(file, StockEntries).screw)
    for type_, diameter in entries:
        if (type_, diameter) not in screws:
            raise WorkshopError(f"{describe(file)}: {type_} {diameter:g} is not in {SIZES_FILE}")
    return {key: entry.lengths for key, entry in entries.items()}


def read_file[T](file: Path, kind: type[T]) -> T:
    try:
        return TypeAdapter(kind).validate_python(tomllib.loads(file.read_text(encoding="utf-8")))
    except ValidationError as error:
        lines = describe_validation_error(error)
        raise WorkshopError("\n".join(f"{describe(file)}: {line}" for line in lines)) from error
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkshopError(f"{describe(file)}: {error}") from error


def describe(file: Path) -> str:
    return f"{file.parent.name}/{file.name}"


def index_screws[T: (ScrewSize, OwnedLengths)](file: Path, entries: Iterable[T]) -> dict[ScrewKey, T]:
    indexed: dict[ScrewKey, T] = {}
    for entry in entries:
        key = (entry.type, entry.diameter)
        if key in indexed:
            raise WorkshopError(f"{describe(file)}: {entry.type} {entry.diameter:g} is listed twice")
        indexed[key] = entry
    return indexed


def index_diameters[T: (NutSize, WasherSize)](file: Path, kind: str, entries: Iterable[T]) -> dict[float, T]:
    indexed: dict[float, T] = {}
    for entry in entries:
        if entry.diameter in indexed:
            raise WorkshopError(f"{describe(file)}: {kind} {entry.diameter:g} is listed twice")
        indexed[entry.diameter] = entry
    return indexed


def join_sizes(sizes: Iterable[float]) -> str:
    return ", ".join(f"{size:g}" for size in sorted(sizes)) or "none"
