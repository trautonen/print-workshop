from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from workshop.errors import WorkshopError
from workshop.new_project import create_project
from workshop.projects import describe_broken_project, find_projects, find_repository
from workshop.publish_check import NotARepositoryError, check_repository, repository_top, tracked_files


@contextmanager
def error_messages() -> Iterator[None]:
    """Shows a WorkshopError as a message and exits with 1."""
    try:
        yield
    except WorkshopError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Build, check and publish 3D-printable parts."""


@app.command("list")
@error_messages()
def list_projects() -> None:
    """List public and private projects."""
    repository = find_repository(Path.cwd())
    projects, broken = find_projects(repository)
    width = max((len(project.settings.name) for project in projects), default=0)
    for project in projects:
        kind = "private" if project.is_private else ""
        typer.echo(f"{project.settings.name:{width}}  {kind:7}  {project.settings.description}")
    for project in broken:
        typer.echo(describe_broken_project(repository, project), err=True)
    if broken:
        raise typer.Exit(1)


@app.command("new")
@error_messages()
def new_project(
    name: Annotated[str, typer.Argument(help="Lower-case letters, digits and hyphens, such as cable-clip.")],
    private: Annotated[bool, typer.Option("--private", help="Create it in private/.")] = False,
) -> None:
    """Create a project from the template."""
    repository = find_repository(Path.cwd())
    folder = create_project(repository, name, private=private)
    typer.echo(f"Created {folder.relative_to(repository)}")


@app.command("publish-check")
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
