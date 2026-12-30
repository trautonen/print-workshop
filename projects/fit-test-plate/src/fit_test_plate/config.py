"""The config of the fit test plate."""

from pydantic import BaseModel, ConfigDict

from workshop.filament import Filament


class FitTestPlateConfig(BaseModel):
    """The filament of one print of the plate.

    The test pieces use its clearances, and `workshop slice` slices them with the filament profile for it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    filament: Filament
    """The filament whose clearances the pieces test.

    `workshop slice` also slices the pieces with the filament profile for it.
    """
