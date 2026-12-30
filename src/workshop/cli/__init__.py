"""The command line of the workshop."""

import typer

from workshop.cli.build import build_commands
from workshop.cli.hardware import hardware_commands
from workshop.cli.project import project_commands
from workshop.cli.publish_check import publish_check_commands
from workshop.cli.render import render_commands
from workshop.cli.slice import slice_commands

app = typer.Typer(no_args_is_help=True, add_completion=False)
# The help lists the commands in this order. A group without a name puts its commands at the top level.
app.add_typer(project_commands)
app.add_typer(build_commands)
app.add_typer(slice_commands)
app.add_typer(render_commands)
app.add_typer(publish_check_commands)
app.add_typer(hardware_commands, name="hardware")


@app.callback()
def main() -> None:
    """Build, check, slice, render and publish 3D-printable parts."""
