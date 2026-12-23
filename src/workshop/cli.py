from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from workshop.errors import WorkshopError
from workshop.new_project import create_project
from workshop.projects import Project, describe_broken_project, find_projects, find_repository, get_project
from workshop.publish_check import NotARepositoryError, check_repository, repository_top, tracked_files

if TYPE_CHECKING:
    from workshop.checks import CheckResult

ProjectName = Annotated[str, typer.Argument(help="The name that `workshop list` shows.")]
ConfigFile = Annotated[Path | None, typer.Option("--config", help="TOML file for a parametric project.")]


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


# The commands below import the CAD libraries only when they run, because loading them takes seconds.


@app.command("describe")
@error_messages()
def describe_project(name: ProjectName) -> None:
    """Print the parameters of a project as a JSON Schema."""
    from workshop.build import describe_parameters

    typer.echo(describe_parameters(get_project(find_repository(Path.cwd()), name)))


@app.command("build")
@error_messages()
def build(name: ProjectName, config: ConfigFile = None) -> None:
    """Write STEP, STL and 3MF files to build/, and check them."""
    from workshop.build import build_project

    repository = find_repository(Path.cwd())
    files, results = build_project(repository, get_project(repository, name), config)
    for file in files:
        typer.echo(file.relative_to(repository))
    report(results)


@app.command("check")
@error_messages()
def check(
    name: Annotated[str | None, typer.Argument(help="The name that `workshop list` shows.")] = None,
    config: ConfigFile = None,
    check_all: Annotated[bool, typer.Option("--all", help="Every public project, with each of its examples.")] = False,
) -> None:
    """Check the meshes of a project without writing files."""
    from workshop.build import check_project, example_configs

    if check_all == (name is not None):
        raise WorkshopError("give either a project name or --all")
    repository = find_repository(Path.cwd())
    runs: list[tuple[Project, Path | None]] = []
    if name is not None:
        runs.append((get_project(repository, name), config))
    else:
        projects, broken = find_projects(repository)
        for project in broken:
            raise WorkshopError(describe_broken_project(repository, project))
        for project in projects:
            if not project.is_private:
                configs = example_configs(project) if project.settings.parameters else [None]
                runs += [(project, file) for file in configs]
    results = []
    for project, file in runs:
        typer.echo(f"Checking {project.settings.name}{f' {file.stem}' if file else ''}")
        results += check_project(repository, project, file)
    report(results)


def report(results: "list[CheckResult]") -> None:
    """Print warnings and problems. Problems exit with 1."""
    for result in results:
        typer.echo(str(result))
    problems = sum(result.level == "problem" for result in results)
    typer.echo(f"{problems} problems, {len(results) - problems} warnings")
    if problems:
        raise typer.Exit(1)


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
