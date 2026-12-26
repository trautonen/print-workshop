"""Sizes of screws, nuts and washers, and the clearance of each kind of fit."""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, NonNegativeFloat, PositiveFloat, StringConstraints, model_validator

from workshop.error import WorkshopError
from workshop.filament import Filament
from workshop.project import find_repository
from workshop.toml_file import TomlTable, read_file

SIZES_FILE = "hardware/sizes.toml"
FITS_FILE = "hardware/fits.toml"
STOCK_FILE = "hardware/stock.local.toml"

type Head = Literal["button", "cylinder", "countersunk"]
type ScrewKey = tuple[str, float]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
FitName = Annotated[str, StringConstraints(pattern=r"^[a-z]+(_[a-z]+)*$")]


@dataclass(frozen=True)
class Screw:
    """A screw of one size and length."""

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
class Fit:
    """The clearances of one kind of fit."""

    name: str
    clearance_per_side: float
    use_for: str
    not_for: str | None
    filament: Mapping[Filament, float]
    """Clearances of the filaments that differ."""


class ScrewSize(TomlTable):
    """A screw size in hardware/sizes.toml."""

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
            raise ValueError(f"a {self.head} head needs {required}. Add {required}")
        if getattr(self, other) is not None:
            raise ValueError(f"a {self.head} head takes no {other}. Remove {other}")
        if self.head_diameter <= self.diameter:
            raise ValueError("head_diameter is not larger than diameter. Make head_diameter larger")
        return self

    @property
    def height(self) -> float:
        if self.head_height is not None:
            return self.head_height
        assert self.head_angle is not None
        return (self.head_diameter - self.diameter) / 2 / math.tan(math.radians(self.head_angle / 2))


class Nut(TomlTable):
    """A nut size in hardware/sizes.toml."""

    diameter: PositiveFloat
    standard: Text | None = None
    across_flats: PositiveFloat
    thickness: PositiveFloat
    dimensions_from: Literal["standard", "measured"]


class Washer(TomlTable):
    """A washer size in hardware/sizes.toml."""

    diameter: PositiveFloat
    standard: Text | None = None
    inner_diameter: PositiveFloat
    outer_diameter: PositiveFloat
    thickness: PositiveFloat
    dimensions_from: Literal["standard", "measured"]


class SizesFile(TomlTable):
    """The contents of hardware/sizes.toml."""

    screw: tuple[ScrewSize, ...] = ()
    nut: tuple[Nut, ...] = ()
    washer: tuple[Washer, ...] = ()


class FitEntry(TomlTable):
    """A fit in hardware/fits.toml."""

    clearance_per_side: NonNegativeFloat
    use_for: Text
    not_for: Text | None = None
    filament: dict[Filament, NonNegativeFloat] = Field(default_factory=dict)


class OwnedLengths(TomlTable):
    """The owned lengths of one screw size in hardware/stock.local.toml."""

    type: Text
    diameter: PositiveFloat
    lengths: Annotated[tuple[PositiveFloat, ...], Field(min_length=1)]


class StockEntries(TomlTable):
    """The contents of hardware/stock.local.toml."""

    screw: tuple[OwnedLengths, ...] = ()


@dataclass(frozen=True)
class Catalogue:
    """Hardware sizes, and clearances for one filament."""

    filament: Filament
    screws: Mapping[ScrewKey, ScrewSize]
    nuts: Mapping[float, Nut]
    washers: Mapping[float, Washer]
    fits: Mapping[str, Fit]
    owned_lengths: Mapping[ScrewKey, tuple[float, ...]] | None
    """None when there is no list of owned lengths. Every length is then allowed."""

    def screw(self, screw_type: str, *, diameter: float, length: float) -> Screw:
        types = sorted({known_type for known_type, _ in self.screws})
        if screw_type not in types:
            raise WorkshopError(f'screw type "{screw_type}": there is no such screw type. Types: {", ".join(types)}')
        size = self.screws.get((screw_type, diameter))
        if size is None:
            diameters = [known for known_type, known in self.screws if known_type == screw_type]
            raise WorkshopError(
                f'screw "{screw_type}" {diameter:g}: there is no such size. Diameters: {join_sizes(diameters)}'
            )
        if self.owned_lengths is not None:
            lengths = self.owned_lengths.get((screw_type, diameter), ())
            if length not in lengths:
                raise WorkshopError(
                    f'screw "{screw_type}" {diameter:g} x {length:g}: the length is not in {STOCK_FILE}. '
                    f"Lengths: {join_sizes(lengths)}"
                )
        return Screw(
            type=screw_type,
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
        nut = self.nuts.get(diameter)
        if nut is None:
            raise WorkshopError(f"nut {diameter:g}: there is no such size. Diameters: {join_sizes(self.nuts)}")
        return nut

    def washer(self, *, diameter: float) -> Washer:
        washer = self.washers.get(diameter)
        if washer is None:
            raise WorkshopError(f"washer {diameter:g}: there is no such size. Diameters: {join_sizes(self.washers)}")
        return washer

    def clearance(self, fit: str) -> float:
        """Clearance per side."""
        if fit not in self.fits:
            raise WorkshopError(f'fit "{fit}": there is no such fit. Fits: {", ".join(self.fits)}')
        return self.fits[fit].filament.get(self.filament, self.fits[fit].clearance_per_side)

    def fitted(self, size: float, fit: str) -> float:
        """The size to model, for a real object of this size."""
        return size + 2 * self.clearance(fit)


def load_catalogue(repository: Path, filament: Filament) -> Catalogue:
    """The catalogue in the repository's hardware files, for the filament."""
    sizes = read_file(repository, SIZES_FILE, SizesFile)
    screws = index_screws(SIZES_FILE, sizes.screw)
    return Catalogue(
        filament=filament,
        screws=screws,
        nuts=index_diameters("nut", sizes.nut),
        washers=index_diameters("washer", sizes.washer),
        fits=load_fits(repository),
        owned_lengths=load_owned_lengths(repository, screws),
    )


def catalogue_for(module_file: str, filament: Filament) -> Catalogue:
    """The catalogue of the repository that contains the module whose `__file__` is `module_file`."""
    return load_catalogue(find_repository(Path(module_file)), filament)


def load_fits(repository: Path) -> dict[str, Fit]:
    """The fits in hardware/fits.toml by name."""
    entries = read_file(repository, FITS_FILE, dict[FitName, FitEntry])
    return {
        name: Fit(name, entry.clearance_per_side, entry.use_for, entry.not_for, entry.filament)
        for name, entry in entries.items()
    }


def load_owned_lengths(
    repository: Path, screws: Mapping[ScrewKey, ScrewSize]
) -> dict[ScrewKey, tuple[float, ...]] | None:
    """The owned lengths by screw type and diameter. None when there is no list of owned lengths."""
    if not (repository / STOCK_FILE).exists():
        return None
    entries = index_screws(STOCK_FILE, read_file(repository, STOCK_FILE, StockEntries).screw)
    for screw_type, diameter in entries:
        if (screw_type, diameter) not in screws:
            raise WorkshopError(
                f"{STOCK_FILE}: {screw_type} {diameter:g} is not in {SIZES_FILE}. "
                f"Add the size to {SIZES_FILE} or remove the entry from {STOCK_FILE}"
            )
    return {key: entry.lengths for key, entry in entries.items()}


def index_screws[T: (ScrewSize, OwnedLengths)](file: str, entries: Iterable[T]) -> dict[ScrewKey, T]:
    """The entries of the file by screw type and diameter. A size that is listed twice is an error."""
    indexed: dict[ScrewKey, T] = {}
    for entry in entries:
        key = (entry.type, entry.diameter)
        if key in indexed:
            raise WorkshopError(f"{file}: {entry.type} {entry.diameter:g} is listed twice. Remove one entry")
        indexed[key] = entry
    return indexed


def index_diameters[T: (Nut, Washer)](kind: str, entries: Iterable[T]) -> dict[float, T]:
    """The entries by diameter. A diameter that is listed twice is an error."""
    indexed: dict[float, T] = {}
    for entry in entries:
        if entry.diameter in indexed:
            raise WorkshopError(f"{SIZES_FILE}: {kind} {entry.diameter:g} is listed twice. Remove one entry")
        indexed[entry.diameter] = entry
    return indexed


def join_sizes(sizes: Iterable[float]) -> str:
    """The sizes in ascending order as one line of text, or "none" when there are no sizes."""
    return ", ".join(f"{size:g}" for size in sorted(sizes)) or "none"
