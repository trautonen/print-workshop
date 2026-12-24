"""The workshop command line: listing, creating, building and checking projects, and the hardware catalogue."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from workshop.errors import WorkshopError
from workshop.filament import Filament
from workshop.hardware import join_sizes, load_catalogue, load_fits
from workshop.new_project import create_project
from workshop.projects import Project, describe_broken_project, find_projects, find_repository, get_project
from workshop.publish_check import NotARepositoryError, check_repository, repository_top, tracked_files

if TYPE_CHECKING:
    from workshop.checks import CheckResult

ProjectName = Annotated[str, typer.Argument(help="The name that `workshop list` shows.")]
ConfigFile = Annotated[
    Path | None, typer.Option("--config", help="Read the config of a parametric project from this TOML file.")
]
PrinterName = Annotated[
    str | None,
    typer.Option("--printer", help="Use this printer from printers/ instead of the one that settings.local.toml sets."),
]


@contextmanager
def error_messages() -> Iterator[None]:
    """Shows a WorkshopError as a message and exits with 1."""
    try:
        yield
    except WorkshopError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


app = typer.Typer(no_args_is_help=True, add_completion=False)
hardware_commands = typer.Typer(
    no_args_is_help=True, help="List and check the screws, nuts, washers and fits in hardware/."
)
app.add_typer(hardware_commands, name="hardware")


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


@hardware_commands.command("list")
@error_messages()
def list_hardware() -> None:
    """List the sizes of screws, nuts and washers in mm."""
    catalogue = load_catalogue(find_repository(Path.cwd()), Filament.PLA)
    width = max((len(size.type) for size in catalogue.screws.values()), default=0)
    typer.echo("Screws")
    for key, size in catalogue.screws.items():
        line = f"  {size.type:{width}}  {size.diameter:g}  head {size.head_diameter:g} x {size.height:g}"
        if size.pilot_diameter:
            line += f", pilot hole {size.pilot_diameter:g}"
        line += f", {size.dimensions_from}"
        if catalogue.owned_lengths is not None:
            line += f", lengths {join_sizes(catalogue.owned_lengths.get(key, ()))}"
        typer.echo(line)
    typer.echo("Nuts")
    for size in catalogue.nuts.values():
        typer.echo(f"  {size.diameter:g}  {size.across_flats:g} across the flats, {size.thickness:g} thick")
    typer.echo("Washers")
    for size in catalogue.washers.values():
        typer.echo(
            f"  {size.diameter:g}  {size.inner_diameter:g} inside, {size.outer_diameter:g} outside, "
            f"{size.thickness:g} thick"
        )


@hardware_commands.command("fits")
@error_messages()
def list_fits(
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead of a table.")] = False,
) -> None:
    """List the kinds of fit, with their clearance per side in mm."""
    fits = load_fits(find_repository(Path.cwd()))
    if as_json:
        typer.echo(json.dumps([asdict(fit) for fit in fits.values()], indent=2))
        return
    width = max(map(len, fits), default=0)
    for fit in fits.values():
        overrides = "".join(f", {filament} {clearance:.2f}" for filament, clearance in fit.filament.items())
        typer.echo(f"{fit.name:{width}}  {fit.clearance_per_side:.2f}{overrides}  {fit.use_for}")
        if fit.not_for:
            typer.echo(f"{'':{width}}        Not for: {fit.not_for}")


@hardware_commands.command("check")
@error_messages()
def check_hardware() -> None:
    """Check the files in hardware/."""
    catalogue = load_catalogue(find_repository(Path.cwd()), Filament.PLA)
    counts = [
        count(len(catalogue.screws), "screw size"),
        count(len(catalogue.nuts), "nut size"),
        count(len(catalogue.washers), "washer size"),
        count(len(catalogue.fits), "fit"),
    ]
    if catalogue.owned_lengths is not None:
        counts.append(count(sum(map(len, catalogue.owned_lengths.values())), "owned screw length"))
    typer.echo(f"{', '.join(counts)}, no problems")


# The commands below import the CAD libraries only when they run, because loading them takes seconds.


@app.command("describe")
@error_messages()
def describe_project(name: ProjectName) -> None:
    """Print the config of a project as a JSON Schema."""
    from workshop.build import describe_config

    typer.echo(describe_config(get_project(find_repository(Path.cwd()), name)))


@app.command("build")
@error_messages()
def build(name: ProjectName, config_file: ConfigFile = None, printer: PrinterName = None) -> None:
    """Write STEP, STL and 3MF files to build/, and check them."""
    from workshop.build import build_project

    repository = find_repository(Path.cwd())
    files, results = build_project(repository, get_project(repository, name), config_file, printer)
    for file in files:
        typer.echo(file.relative_to(repository))
    report(results)


@app.command("check")
@error_messages()
def check(
    name: Annotated[str | None, typer.Argument(help="The name that `workshop list` shows.")] = None,
    config_file: ConfigFile = None,
    check_all: Annotated[
        bool, typer.Option("--all", help="Check every public project with each of its examples.")
    ] = False,
    printer: PrinterName = None,
) -> None:
    """Check the meshes and screw joints of a project without writing files."""
    from workshop.build import check_project, example_config_files

    if check_all == (name is not None):
        raise WorkshopError("check takes a project name or --all, not both or neither. Give one of them")
    repository = find_repository(Path.cwd())
    runs: list[tuple[Project, Path | None]] = []
    if name is not None:
        runs.append((get_project(repository, name), config_file))
    else:
        projects, broken = find_projects(repository)
        for project in broken:
            raise WorkshopError(describe_broken_project(repository, project))
        for project in projects:
            if not project.is_private:
                config_files = example_config_files(project) if project.settings.config else [None]
                runs += [(project, file) for file in config_files]
    results = []
    for project, file in runs:
        typer.echo(f"Checking {project.settings.name}{f' {file.stem}' if file else ''}")
        results += check_project(repository, project, file, printer)
    report(results)


def report(results: "list[CheckResult]") -> None:
    """Prints warnings and problems, and exits with 1 when there is a problem."""
    for result in results:
        typer.echo(str(result))
    problems = sum(result.level == "problem" for result in results)
    typer.echo(f"{count(problems, 'problem')}, {count(len(results) - problems, 'warning')}")
    if problems:
        raise typer.Exit(1)


def count(number: int, noun: str) -> str:
    """The number with the noun, which is plural unless the number is 1."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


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
    typer.echo(f"No private data found in {count(len(tracked_files(repository_top(root))), 'file')}")
