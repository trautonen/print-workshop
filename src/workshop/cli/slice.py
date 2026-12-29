"""The command that slices projects with Bambu Studio or OrcaSlicer."""

import signal
from contextlib import suppress
from pathlib import Path
from types import FrameType
from typing import Annotated, NoReturn

import typer

from workshop.cli.build import report
from workshop.cli.option import ConfigFile, OptionalProjectName, PrinterName, SelectAll
from workshop.cli.output import error_messages
from workshop.docker import check_docker
from workshop.error import WorkshopError
from workshop.printer import printer_for
from workshop.project import describe_run, find_repository, select_runs
from workshop.slice.image import Slicer, build_image, slicer_version
from workshop.slice.run import has_painted_brim_ears, required_profiles, slice_files

slice_commands = typer.Typer()


@slice_commands.command("slice")
@error_messages()
def slice_command(
    name: OptionalProjectName = None,
    config_file: ConfigFile = None,
    slice_all: SelectAll = False,
    printer: PrinterName = None,
    slicer: Annotated[Slicer, typer.Option("--slicer", help="Slice with this slicer.")] = Slicer.BAMBU,
) -> None:
    """Build projects, check them, slice their 3MF files with Docker into build/, and check the slices."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import build_project, output_folder
    from workshop.slice.check import bridge_results, seam_results, wall_results
    from workshop.slice.gcode import read_sliced_file

    repository = find_repository(Path.cwd())
    runs = select_runs(repository, name, config_file, printer, select_all=slice_all)
    check_docker(repository)
    # Read before anything is built, so that a printer without profiles stops the command at once.
    profiles = [required_profiles(printer_for(repository, run.project.folder, run.printer_name)) for run in runs]
    version = slicer_version(slicer)
    if version is None:
        typer.echo(f"Building the {slicer} image. This downloads the slicer and takes several minutes")
        build_image(slicer)
        version = slicer_version(slicer)
    typer.echo(f"Slicer: {slicer} {version}")
    for used in dict.fromkeys(profiles):
        typer.echo(f"Machine profile: {used.machine}")
        typer.echo(f"Process profile: {used.process}")
        typer.echo(f"Filament profile: {used.filament}")
    # Python ends on SIGTERM and SIGHUP without running finally blocks, which would leave the container of the slicer
    # behind. A closed terminal or a dropped SSH session sends SIGHUP. Under nohup it is ignored and stays so.
    signal.signal(signal.SIGTERM, exit_on_signal)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:
        signal.signal(signal.SIGHUP, exit_on_signal)
    results = []
    try:
        for run, run_profiles in zip(runs, profiles, strict=True):
            typer.echo(f"Slicing {describe_run(run)}")
            built = build_project(repository, run)
            results += built.results
            if any(result.level == "problem" for result in built.results):
                typer.echo(
                    f"project {describe_run(run)}: it is not sliced because its checks found a problem. "
                    "Fix the problems listed at the end and run the command again",
                    err=True,
                )
                continue
            meshes = {mesh.part.name: mesh for mesh in built.meshes}
            sliced = slice_files(repository, slicer, run_profiles, built.files, output_folder(repository, run))
            for part_file, sliced_file in sliced:
                typer.echo(sliced_file.relative_to(repository))
                if slicer == Slicer.ORCA and has_painted_brim_ears(part_file):
                    typer.echo(
                        f"file {part_file.relative_to(repository)}: OrcaSlicer ignores its painted brim ears and may "
                        "place ears of its own. Slice with --slicer bambu to judge the first layer",
                        err=True,
                    )
                mesh = meshes[part_file.stem]
                sliced_part = read_sliced_file(sliced_file, slicer)
                results += bridge_results(mesh.part.name, sliced_part.layers)
                results += wall_results(mesh.part.name, sliced_part.layers)
                results += seam_results(mesh, sliced_part)
    except WorkshopError:
        if results:
            # The exit for a problem would replace the error.
            with suppress(typer.Exit):
                report(results)
        raise
    report(results)


def exit_on_signal(number: int, frame: FrameType | None) -> NoReturn:
    """Raises SystemExit with the exit code that a shell reports for a process that the signal ended.

    Ignores SIGTERM and SIGHUP from then on. A signal can arrive twice, for example when uv run forwards one that the
    process group already got, and a second exception could keep the container from being removed.
    """
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    raise SystemExit(128 + number)
