"""The config of the fit test plate."""

from pydantic import BaseModel, ConfigDict

from workshop.filament import Filament


class FitTestPlateConfig(BaseModel):
    """The filament of one print of the plate, whose clearances the test pieces use."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    filament: Filament
    """The filament whose clearances the pieces test."""
