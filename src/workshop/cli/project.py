"""The commands that list, create and describe projects."""

from pathlib import Path
from typing import Annotated

import typer

from workshop.cli.option import ProjectName
from workshop.cli.output import error_messages
from workshop.new_project import create_project
from workshop.project import find_projects, find_repository, get_project

project_commands = typer.Typer()


@project_commands.command("list")
@error_messages()
def list_command() -> None:
    """List public and private projects."""
    repository = find_repository(Path.cwd())
    projects, broken = find_projects(repository)
    width = max((len(project.settings.name) for project in projects), default=0)
    for project in projects:
        kind = "private" if project.is_private else ""
        typer.echo(f"{project.settings.name:{width}}  {kind:7}  {project.settings.description}")
    for project in broken:
        typer.echo(project.reason, err=True)
    if broken:
        raise typer.Exit(1)


@project_commands.command("new")
@error_messages()
def new_command(
    name: Annotated[str, typer.Argument(help="Lower-case letters, digits and hyphens, such as cable-clip.")],
    private: Annotated[bool, typer.Option("--private", help="Create it in private/.")] = False,
) -> None:
    """Create a project from the template."""
    repository = find_repository(Path.cwd())
    folder = create_project(repository, name, private=private)
    typer.echo(f"Created {folder.relative_to(repository)}")


@project_commands.command("describe")
@error_messages()
def describe_command(name: ProjectName) -> None:
    """Print the config of a project as a JSON Schema."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import describe_config

    typer.echo(describe_config(get_project(find_repository(Path.cwd()), name)))
