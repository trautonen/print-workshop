"""The drawer config."""

from typing import Any

from pydantic import BaseModel


class DrawerConfig(BaseModel):
    base: dict[str, Any]
    box: list[dict[str, Any]] = []
