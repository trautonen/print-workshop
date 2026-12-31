"""The command that renders projects, compares them with a git ref and draws cuts with the gaps between parts."""

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from workshop.cli.option import ConfigFile, OptionalProjectName, PrinterName, SelectAll
from workshop.cli.output import error_messages
from workshop.error import WorkshopError
from workshop.project import describe_run, find_repository, select_runs
from workshop.pull_request import find_pull_request_number, write_renders_section

if TYPE_CHECKING:
    from workshop.render.run import RunReport
    from workshop.render.scene import PartPair
    from workshop.render.section import Gap

render_commands = typer.Typer()


@render_commands.command("render")
@error_messages()
def render_command(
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
            help="Compare with a git ref. Write a comparison image of each changed part or assembly and print a "
            "Markdown table to stdout.",
        ),
    ] = None,
    printer: PrinterName = None,
    to_current_pull_request: Annotated[
        bool,
        typer.Option(
            "--pr",
            help="Write the comparison into the Renders section of the pull request of the current branch and attach "
            "its images, with views of each added part or assembly. Give --against too.",
        ),
    ] = False,
    pull_request_number: Annotated[
        int | None,
        typer.Option(
            "--pr-number",
            min=1,
            help="Do what --pr does, for the pull request with this number. --pr is not needed with it. "
            "Give --against too.",
        ),
    ] = None,
    section: Annotated[
        str | None,
        typer.Option(
            "--section",
            help="Draw only cuts with this plane, such as y=25.3, and print the gaps between neighbouring parts.",
        ),
    ] = None,
    close_up: Annotated[
        str | None,
        typer.Option(
            "--close-up",
            help="Show only a window of the cut: the centre in the two axes of the drawing and the width, "
            "such as 50,3,12. Give --section too.",
        ),
    ] = None,
) -> None:
    """Write PNG renders of every part and the assembly, or cuts with the gaps between parts."""
    if section is not None:
        other_options = {
            "--all": render_all,
            "--views": views is not None,
            "--against": against is not None,
            "--pr": to_current_pull_request,
            "--pr-number": pull_request_number is not None,
        }
        given = [option for option, is_given in other_options.items() if is_given]
        if given:
            raise WorkshopError(
                f"option --section: it cannot be combined with {', '.join(given)}. "
                "Remove --section or the other options"
            )
        run_section(name, config_file, printer, section, close_up)
        return
    if close_up is not None:
        raise WorkshopError(
            "option --close-up: it shows a window of a cut, and there is no cut. Add --section <axis>=<position>"
        )
    writes_to_pull_request = to_current_pull_request or pull_request_number is not None
    if writes_to_pull_request and against is None:
        raise WorkshopError(
            "option --pr or --pr-number: the options write a comparison into the Renders section, "
            "and there is no comparison. Add --against <git-ref>"
        )

    # Imported here because loading the CAD libraries takes seconds.
    from workshop.render.comparison import markdown_table
    from workshop.render.drawing import parse_views, prepare_renderer
    from workshop.render.run import compared_run, render_runs

    view_names = parse_views(views)
    prepare_renderer()
    repository = find_repository(Path.cwd())
    runs = select_runs(repository, name, config_file, printer, select_all=render_all)
    number = find_pull_request_number(repository, pull_request_number) if writes_to_pull_request else None
    compared_runs = []
    for run_report in render_runs(repository, runs, view_names, against):
        # The Markdown table is the output of a comparison, so the file names go to stderr then.
        for file in run_report.files:
            typer.echo(file.relative_to(repository), err=against is not None)
        print_notices(run_report, against)
        if against is not None:
            compared = compared_run(repository, run_report, view_names, has_heading=len(runs) > 1)
            if compared.heading is not None:
                typer.echo(f"\n{compared.heading}\n")
            typer.echo(markdown_table(run_report.renders.comparisons, view_names))
            compared_runs.append(compared)
    if number is not None:
        write_renders_section(repository, number, compared_runs)
        typer.echo(f"Updated the Renders section of pull request {number}", err=True)


def run_section(
    name: str | None, config_file: Path | None, printer: str | None, section: str, close_up: str | None
) -> None:
    """Writes the drawings of a cut and prints the gap of each pair of neighbouring parts."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.render.drawing import prepare_renderer
    from workshop.render.run import render_cut_run
    from workshop.render.section import parse_plane, parse_window

    plane = parse_plane(section)
    window = None if close_up is None else parse_window(close_up)
    prepare_renderer()
    repository = find_repository(Path.cwd())
    [run] = select_runs(repository, name, config_file, printer, select_all=False)
    report = render_cut_run(repository, run, plane, window)
    # The gaps are the output of a cut, so the file names go to stderr.
    for file in report.files:
        typer.echo(file.relative_to(repository), err=True)
    for gap in report.gaps:
        typer.echo(describe_gap(gap))


def describe_gap(gap: "Gap") -> str:
    """One line about the gap: the distance or that the parts touch or overlap, and the place."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.render.section import Contact

    pair = f"{gap.first} and {gap.second}"
    first, second = (f"x {x:z.2f}, y {y:z.2f}, z {z:z.2f}" for x, y, z in (gap.first_point, gap.second_point))
    match gap.contact:
        case Contact.APART:
            return f"{pair}: {gap.distance:.2f} mm from {first} to {second}"
        case Contact.TOUCHING:
            return f"{pair}: touching at {first}"
        case Contact.OVERLAPPING:
            return f"{pair}: overlapping at {first}"


def print_notices(run_report: "RunReport", against: str | None) -> None:
    """Prints to stderr which assemblies are left out of the renders and why the base is empty."""
    run_name = describe_run(run_report.run)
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
