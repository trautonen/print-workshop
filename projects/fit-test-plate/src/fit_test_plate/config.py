"""The config of the fit test plate."""

from pydantic import BaseModel, ConfigDict

from workshop.filament import Filament


class FitTestPlateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    filament: Filament
    """The filament whose clearances the pieces test."""
