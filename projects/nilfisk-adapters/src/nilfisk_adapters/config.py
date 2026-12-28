"""The config of an adapter."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Tool(StrEnum):
    """The tools that have an adapter."""

    BOSCH_GCM_8_SJL = "bosch-gcm-8-sjl"
    DEWALT_DWE7492 = "dewalt-dwe7492"


class NilfiskAdaptersConfig(BaseModel):
    """One adapter from the Nilfisk Attix hose to a tool."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool: Tool
    """The tool whose dust port the spigot of the adapter fits."""
