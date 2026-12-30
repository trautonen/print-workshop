"""The filaments that the clearances, the shrinkage and the filament profile of the slicer are set for."""

from enum import StrEnum


class Filament(StrEnum):
    """A filament that the clearances, the shrinkage and the filament profile of the slicer are set for."""

    PLA = "pla"
    PETG = "petg"
