"""The command line: listing, creating, building, checking and rendering projects, and the hardware catalogue."""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from typer.core import TyperCommand

from workshop.error import WorkshopError
from workshop.filament import Filament
from workshop.git import repository_top, tracked_files
from workshop.hardware import join_sizes, load_catalogue, load_fits
from workshop.new_project import create_project
from workshop.project import Run, find_projects, find_repository, get_project
from workshop.publish_check import repository_findings
from workshop.pull_request import ComparedRun, find_pull_request_number, write_renders_section

if TYPE_CHECKING:
    from typer._click.core import Context

    from workshop.check import CheckResult
    from workshop.render.run import RunReport
    from workshop.render.scene import PartPair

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
    """Build, check, render and publish 3D-printable parts."""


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
        typer.echo(project.reason, err=True)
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
    files, results = build_project(repository, Run(get_project(repository, name), config_file, printer))
    for file in files:
        typer.echo(file.relative_to(repository))
    report(results)


@app.command("check")
@error_messages()
def check(
    name: OptionalProjectName = None,
    config_file: ConfigFile = None,
    check_all: SelectAll = False,
    printer: PrinterName = None,
) -> None:
    """Check the meshes and screw joints of a project without writing files."""
    from workshop.build import project_results

    repository = find_repository(Path.cwd())
    results = []
    for run in select_runs(repository, name, config_file, check_all, printer):
        typer.echo(f"Checking {describe_run(run)}")
        results += project_results(repository, run)
    report(results)


def describe_run(run: Run) -> str:
    """The name of the project, followed by the stem of the config file when there is one."""
    name = run.project.settings.name
    return f"{name} {run.config_file.stem}" if run.config_file else name


def select_runs(
    repository: Path, name: str | None, config_file: Path | None, select_all: bool, printer_name: str | None
) -> list[Run]:
    """The runs that the arguments select. `--all` means every public project with each example."""
    from workshop.build import example_config_files

    if select_all == (name is not None):
        raise WorkshopError(
            "arguments: a project name and --all are both given or both missing. Pass exactly one of them"
        )
    if select_all and config_file is not None:
        raise WorkshopError(
            "option --config: it cannot be combined with --all, which uses the example configs of each project. "
            "Remove one of them"
        )
    if name is not None:
        return [Run(get_project(repository, name), config_file, printer_name)]
    projects, broken = find_projects(repository)
    for project in broken:
        raise WorkshopError(project.reason)
    runs: list[Run] = []
    for project in projects:
        if not project.is_private:
            config_files = example_config_files(project) if project.settings.config else [None]
            runs += [Run(project, file, printer_name) for file in config_files]
    return runs


class RenderCommand(TyperCommand):
    """The render command, whose `--pr` option takes an optional number. Typer has no such options."""

    def parse_args(self, ctx: "Context", args: list[str]) -> list[str]:
        """Gives `--pr` an empty value when no number follows it, so that it does not take the project name."""
        filled = [
            "--pr=" if argument == "--pr" and not following.isdecimal() else argument
            for argument, following in pairwise([*args, ""])
        ]
        return super().parse_args(ctx, filled)


@app.command("render", cls=RenderCommand)
@error_messages()
def render(
    name: OptionalProjectName = None,
    config_file: ConfigFile = None,
    render_all: SelectAll = False,
    views: Annotated[
        str | None,
        typer.Option("--views", help="Render these comma-separated views. Leave it out for the default set."),
    ] = None,
    against: Annotated[
        str | None,
        typer.Option(
            "--against",
            help="Compare with a git ref. Write comparison images and print a Markdown table to stdout.",
        ),
    ] = None,
    printer: PrinterName = None,
    pull_request: Annotated[
        str | None,
        typer.Option(
            "--pr",
            metavar="[<number>]",
            help="Write the comparison into the Renders section of this pull request and attach its images. "
            "Leave the number out for the pull request of the current branch. Give --against too.",
        ),
    ] = None,
) -> None:
    """Write PNG renders of every part and the assembly to build/."""
    if pull_request is not None and against is None:
        raise WorkshopError("option --pr: it publishes a comparison, and there is none. Add --against <git-ref>")
    requested_number = parse_pull_request_number(pull_request)

    from workshop.render.comparison import markdown_table
    from workshop.render.drawing import parse_views, prepare_renderer
    from workshop.render.run import render_runs

    view_names = parse_views(views)
    prepare_renderer()
    repository = find_repository(Path.cwd())
    runs = select_runs(repository, name, config_file, render_all, printer)
    number = None if pull_request is None else find_pull_request_number(repository, requested_number)
    compared_runs = []
    for run_report in render_runs(repository, runs, view_names, against):
        run_name = describe_run(run_report.run)
        # The Markdown table is the output of a comparison, so the file names go to stderr then.
        for file in run_report.files:
            typer.echo(file.relative_to(repository), err=against is not None)
        print_notices(run_report, run_name, against)
        if against is not None:
            heading = f"### {run_name}" if len(runs) > 1 else None
            table = markdown_table(run_report.renders.comparisons, view_names)
            if heading is not None:
                typer.echo(f"\n{heading}\n")
            typer.echo(table)
            compared_runs.append(compared_run(repository, run_report, heading, view_names))
    if number is not None:
        write_renders_section(repository, number, compared_runs)
        typer.echo(f"Updated the Renders section of pull request {number}", err=True)


def parse_pull_request_number(text: str | None) -> int | None:
    """The number given to `--pr`, or None when the option is missing or has no number."""
    if not text:
        return None
    if not text.isdecimal():
        raise WorkshopError(
            f'option --pr: "{text}" is not a number. '
            "Give the number of a pull request, or leave it out for the one of the current branch"
        )
    return int(text)


def compared_run(repository: Path, run_report: "RunReport", heading: str | None, views: Sequence[str]) -> ComparedRun:
    """The run as the Renders section shows it: what differs from the base, with the images that this run wrote."""
    from workshop.render.comparison import Status, markdown_table

    files = {file.name: file.relative_to(repository) for file in run_report.files}
    comparisons = run_report.renders.comparisons
    differing = [item for item in comparisons if item.status != Status.UNCHANGED]
    return ComparedRun(
        heading,
        markdown_table(differing, views) if differing else None,
        images={item.part: files[item.image] for item in differing if item.image is not None},
        unchanged_count=len(comparisons) - len(differing),
        views=views,
    )


def print_notices(run_report: "RunReport", run_name: str, against: str | None) -> None:
    """Prints to stderr which assemblies are left out of the renders and why the base is empty."""
    if run_report.renders.overlaps:
        typer.echo(
            f"project {run_name}: parts share volume, so the assembly is not rendered. "
            f"Move the parts apart to render it. Overlapping pairs: {join_pairs(run_report.renders.overlaps)}",
            err=True,
        )
    if run_report.renders.base_overlaps:
        typer.echo(
            f"project {run_name}: parts share volume at {against}, so the assembly there is not compared. "
            "Compare with a ref without the overlap to include it. "
            f"Overlapping pairs: {join_pairs(run_report.renders.base_overlaps)}",
            err=True,
        )
    if run_report.empty_base_reason is not None:
        typer.echo(f"project {run_name}: {run_report.empty_base_reason}", err=True)


def join_pairs(pairs: "list[PartPair]") -> str:
    """The pairs of part names as one line of text."""
    return ", ".join(f"{first} and {second}" for first, second in pairs)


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
@error_messages()
def publish_check(
    root: Annotated[Path, typer.Argument(readable=False, help="A folder in the repository to check.")] = Path(),
) -> None:
    """Look for private data in every file git would publish."""
    findings = repository_findings(root)
    for finding in findings:
        typer.echo(str(finding))
    if findings:
        raise typer.Exit(1)
    typer.echo(f"No private data found in {count(len(tracked_files(repository_top(root))), 'file')}")
