"""The command that looks for private data before publishing."""

from pathlib import Path
from typing import Annotated

import typer

from workshop.cli.output import count, error_messages
from workshop.git import repository_top, tracked_files
from workshop.publish_check import repository_findings

publish_check_commands = typer.Typer()


@publish_check_commands.command("publish-check")
@error_messages()
def publish_check_command(
    root: Annotated[Path, typer.Argument(readable=False, help="A folder in the repository to check.")] = Path(),
) -> None:
    """Look for private data in every file git would publish."""
    findings = repository_findings(root)
    for finding in findings:
        typer.echo(str(finding))
    if findings:
        raise typer.Exit(1)
    typer.echo(f"No private data found in {count(len(tracked_files(repository_top(root))), 'file')}")
