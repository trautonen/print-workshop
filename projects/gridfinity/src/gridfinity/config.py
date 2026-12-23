"""The config of a baseplate and its boxes."""

from typing import Any

from pydantic import BaseModel


class GridfinityConfig(BaseModel):
    base: dict[str, Any]
    box: list[dict[str, Any]] = []
