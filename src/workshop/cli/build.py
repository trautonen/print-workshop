"""The commands that build and check projects."""

from pathlib import Path
from typing import TYPE_CHECKING

import typer

from workshop.cli.option import ConfigFile, OptionalProjectName, PrinterName, ProjectName, SelectAll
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
) -> None:
    """Check the meshes and screw joints of a project without writing files."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import project_results

    repository = find_repository(Path.cwd())
    results = []
    for run in select_runs(repository, name, config_file, printer, select_all=check_all):
        typer.echo(f"Checking {describe_run(run)}")
        results += project_results(repository, run)
    report(results)


def report(results: "list[CheckResult]") -> None:
    """Prints the results and the numbers of problems and warnings, and exits with 1 when there is a problem."""
    for result in results:
        typer.echo(str(result))
    problems = sum(result.level == "problem" for result in results)
    warnings = sum(result.level == "warning" for result in results)
    typer.echo(f"{count(problems, 'problem')}, {count(warnings, 'warning')}")
    if problems:
        raise typer.Exit(1)
