"""The filaments that the clearances and the shrinkage are set for."""

from enum import StrEnum


class Filament(StrEnum):
    """A filament that the clearances and the shrinkage are set for."""

    PLA = "pla"
    PETG = "petg"
