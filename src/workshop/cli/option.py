"""The types of the arguments and options that several commands take."""

from pathlib import Path
from typing import Annotated

import typer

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
