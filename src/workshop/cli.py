from pathlib import Path
from typing import Annotated

import typer

from workshop.publish_check import NotARepositoryError, check_repository, repository_top, tracked_files

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Build, check and publish 3D-printable parts."""


@app.command()
def publish_check(
    root: Annotated[Path, typer.Argument(help="A folder in the repository to check.")] = Path(),
) -> None:
    """Look for private data in every file git would publish."""
    try:
        findings = check_repository(root)
    except NotARepositoryError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error
    for finding in findings:
        typer.echo(str(finding))
    if findings:
        raise typer.Exit(1)
    typer.echo(f"No private data found in {len(tracked_files(repository_top(root)))} files.")
