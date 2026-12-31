"""The types of the arguments and options that several commands take, and the checks of their values."""

import math
from pathlib import Path
from typing import Annotated

import typer

from workshop.error import WorkshopError

ProjectName = Annotated[str, typer.Argument(help="The name that `workshop list` shows.")]
OptionalProjectName = Annotated[str | None, typer.Argument(help="The name that `workshop list` shows.")]
ConfigFile = Annotated[
    Path | None, typer.Option("--config", help="Read the config of a parametric project from this TOML file.")
]
PrinterName = Annotated[
    str | None,
    typer.Option("--printer", help="Use this printer from printers/ instead of the one that settings.local.toml sets."),
]
SelectAll = Annotated[bool, typer.Option("--all", help="Run every public project with each of its examples.")]
LayerHeight = Annotated[
    float | None,
    typer.Option(
        "--layer-height",
        metavar="<mm>",
        help="Replace the layer heights of every part with this one for the run, the first layer included.",
    ),
]


def check_layer_height(layer_height: float | None) -> None:
    """Stops with a message when the height that --layer-height gives is not positive and finite."""
    if layer_height is not None and not (math.isfinite(layer_height) and layer_height > 0):
        raise WorkshopError(
            f"option --layer-height: {layer_height:g} mm is not a positive, finite height. Change --layer-height"
        )
