"""The commands that build and check projects."""

from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING

import typer

from workshop.cli.option import (
    ConfigFile,
    LayerHeight,
    OptionalProjectName,
    PrinterName,
    ProjectName,
    SelectAll,
    check_layer_height,
)
from workshop.cli.output import count, error_messages
from workshop.project import Run, describe_run, find_repository, get_project, select_runs

if TYPE_CHECKING:
    from workshop.check import CheckResult

build_commands = typer.Typer()


@build_commands.command("build")
@error_messages()
def build_command(name: ProjectName, config_file: ConfigFile = None, printer: PrinterName = None) -> None:
    """Write STEP, STL and 3MF files to build/, and check them."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import build_project

    repository = find_repository(Path.cwd())
    built = build_project(repository, Run(get_project(repository, name), config_file, printer))
    for file in built.files:
        typer.echo(file.relative_to(repository))
    report(built.results)


@build_commands.command("check")
@error_messages()
def check_command(
    name: OptionalProjectName = None,
    config_file: ConfigFile = None,
    check_all: SelectAll = False,
    printer: PrinterName = None,
    layer_height: LayerHeight = None,
) -> None:
    """Check the meshes and screw joints of a project without writing files, and measure walls and overhangs."""
    check_layer_height(layer_height)

    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import results_by_run

    repository = find_repository(Path.cwd())
    runs = select_runs(repository, name, config_file, printer, select_all=check_all)
    results = []
    with closing(results_by_run(repository, runs, layer_height)) as arriving:
        for run in runs:
            typer.echo(f"Checking {describe_run(run)}")
            run_results = next(arriving)
            print_results(run_results)
            results += run_results
    report_totals(results)


def report(results: "list[CheckResult]") -> None:
    """Prints the results and their totals, and exits with 1 when there is a problem."""
    print_results(results)
    report_totals(results)


def print_results(results: "list[CheckResult]") -> None:
    """Prints one line for each result."""
    for result in results:
        typer.echo(str(result))


def report_totals(results: "list[CheckResult]") -> None:
    """Prints the number of problems and warnings, and exits with 1 when there is a problem."""
    problems = sum(result.level == "problem" for result in results)
    warnings = sum(result.level == "warning" for result in results)
    typer.echo(f"{count(problems, 'problem')}, {count(warnings, 'warning')}")
    if problems:
        raise typer.Exit(1)
