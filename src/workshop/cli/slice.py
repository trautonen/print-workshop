"""The command that slices projects with Bambu Studio or OrcaSlicer."""

import signal
from collections.abc import Iterable, Sequence
from contextlib import suppress
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING, Annotated, NoReturn

import typer

from workshop.cli.build import report
from workshop.cli.option import (
    ConfigFile,
    LayerHeight,
    OptionalProjectName,
    PrinterName,
    SelectAll,
    check_layer_height,
)
from workshop.cli.output import count, error_messages
from workshop.docker import check_docker
from workshop.error import WorkshopError
from workshop.printer import SlicerProfile, printer_for
from workshop.project import describe_run, find_repository, select_runs
from workshop.slice.image import Slicer, build_image, slicer_version
from workshop.slice.layer import Layer, layer_at
from workshop.slice.run import SliceSettings, has_painted_brim_ears, required_profile, slice_files

if TYPE_CHECKING:
    from workshop.mesh import PartMesh
    from workshop.slice.check import MeasuredResult

slice_commands = typer.Typer()


@slice_commands.command("slice")
@error_messages()
def slice_command(
    name: OptionalProjectName = None,
    config_file: ConfigFile = None,
    slice_all: SelectAll = False,
    printer: PrinterName = None,
    slicer: Annotated[Slicer, typer.Option("--slicer", help="Slice with this slicer.")] = Slicer.BAMBU,
    layer_height: LayerHeight = None,
    layer_number: Annotated[
        int | None,
        typer.Option(
            "--layer",
            metavar="<n>",
            min=1,
            help="Also draw the whole nth layer of every part, counted from 1 at the plate as in the slicer's preview. "
            "It only chooses a layer to draw.",
        ),
    ] = None,
    layer_z: Annotated[
        float | None,
        typer.Option(
            "--layer-z",
            metavar="<mm>",
            help="Also draw the whole layer of every part at this height in mm above the plate. "
            "It only chooses a layer to draw.",
        ),
    ] = None,
) -> None:
    """Build projects, check them, slice their 3MF files with Docker into build/, check and draw the slices."""
    check_layer_z(layer_z)
    check_layer_height(layer_height)
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.build import build_project, output_folder

    repository = find_repository(Path.cwd())
    runs = select_runs(repository, name, config_file, printer, select_all=slice_all)
    check_docker(repository)
    # Read before anything is built, so that a printer without a slicer profile stops the command at once.
    profiles = [required_profile(printer_for(repository, run.project.folder, run.printer_name)) for run in runs]
    version = slicer_version(slicer)
    if version is None:
        typer.echo(f"Building the {slicer} image. This downloads the slicer and takes several minutes")
        build_image(slicer)
        version = slicer_version(slicer)
    typer.echo(f"Slicer: {slicer} {version}")
    for machine, plate in dict.fromkeys((used.machine, used.plate) for used in profiles):
        typer.echo(f"Machine profile: {machine}")
        typer.echo(f"Plate: {plate}")
    # Python ends on SIGTERM and SIGHUP without running finally blocks, which would leave the container of the slicer
    # behind. A closed terminal or a dropped SSH session sends SIGHUP. Under nohup it is ignored and stays so.
    signal.signal(signal.SIGTERM, exit_on_signal)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:
        signal.signal(signal.SIGHUP, exit_on_signal)
    results = []
    try:
        for run, run_profile in zip(runs, profiles, strict=True):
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
            settings = part_slice_settings(built.meshes, run_profile, layer_height)
            sliced = slice_files(repository, slicer, settings, built.files, output_folder(repository, run))
            for part_file, sliced_file in sliced:
                mesh, part_settings = meshes[part_file.stem], settings[part_file.stem]
                results += sliced_file_results(
                    repository, slicer, part_file, sliced_file, mesh, part_settings, layer_number, layer_z
                )
    except WorkshopError:
        if results:
            # The exit for a problem would replace the error.
            with suppress(typer.Exit):
                report(results)
        raise
    report(results)


def check_layer_z(z: float | None) -> None:
    """Stops with a message when the height that --layer-z gives is not above the plate."""
    if z is not None and not z > 0:
        raise WorkshopError(f"option --layer-z: {z:g} mm is not above the plate. Give a height above 0")


def part_slice_settings(
    meshes: "Iterable[PartMesh]", profile: SlicerProfile, layer_height: float | None
) -> dict[str, SliceSettings]:
    """What each part is sliced with, by the name of the part. `layer_height` is the value of --layer-height."""
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.check import part_layer_heights

    settings = {}
    for mesh in meshes:
        heights = part_layer_heights(mesh.part, layer_height)
        filament = mesh.part.filament
        if filament not in profile.filament:
            raise WorkshopError(
                f"part {mesh.part.name}: the printer file has no filament profile for {filament}. "
                f"Add slicer_profile.filament.{filament} to the file of the printer in printers/"
            )
        process = profile.closest_process(heights.layer_height)
        settings[mesh.part.name] = SliceSettings(profile, profile.filament[filament], process, heights)
    return settings


def sliced_file_results(
    repository: Path,
    slicer: Slicer,
    part_file: Path,
    sliced_file: Path,
    mesh: "PartMesh",
    settings: SliceSettings,
    layer_number: int | None,
    layer_z: float | None,
) -> "list[MeasuredResult]":
    """The results of checking a sliced file. Writes its images next to it and prints the paths of both.

    The path of the sliced file is followed by the process profile, the filament profile and the layer heights of
    `settings`, which the file was sliced with. When the process profile is made for another layer height, a line says
    so.

    Every layer with a warning or information is drawn. `layer_number`, the value of --layer, and `layer_z`, the value
    of --layer-z, each choose a layer that is also drawn whole. The path of an image is followed by its layer number.
    """
    # Imported here because loading the CAD libraries takes seconds.
    from workshop.slice.check import bridge_results, seam_results, wall_results
    from workshop.slice.drawing import SlicedLayer, draw_findings, draw_layer
    from workshop.slice.gcode import read_sliced_file

    process, heights = settings.process, settings.heights
    typer.echo(
        f"{sliced_file.relative_to(repository)} (process profile {process.name}, "
        f"filament profile {settings.filament_profile}, "
        f"layer height {heights.layer_height:g} mm, first layer {heights.first_layer_height:g} mm)"
    )
    if not process.has_layer_height(heights.layer_height):
        typer.echo(
            f"part {mesh.part.name}: the printer file lists no process profile with a layer height of "
            f"{heights.layer_height:g} mm, so the closest listed one, {process.name}, was used. "
            "You can start from it in the slicer and set the layer height there",
            err=True,
        )
    if slicer == Slicer.ORCA and has_painted_brim_ears(part_file):
        typer.echo(
            f"file {part_file.relative_to(repository)}: OrcaSlicer ignores its painted brim ears and may "
            "place ears of its own. Slice with --slicer bambu to judge the first layer",
            err=True,
        )
    sliced_part = read_sliced_file(sliced_file, slicer)
    layers = sliced_part.layers
    results = [
        *bridge_results(mesh.part.name, layers),
        *wall_results(mesh.part.name, layers),
        *seam_results(mesh, sliced_part),
    ]

    whole_layers = chosen_layers(mesh.part.name, layers, layer_number, layer_z)
    findings_z = {place.z for result in results for place in result.places}
    name = f"{part_file.stem}.{slicer}"
    for number, (below, layer) in enumerate(zip([None, *layers[:-1]], layers, strict=True), start=1):
        sliced_layer = SlicedLayer(mesh.part.name, slicer, number, layer, below)
        images = []
        if layer.top_z in findings_z:
            images.append(("findings.png", draw_findings(sliced_layer, results)))
        if any(layer is whole_layer for whole_layer in whole_layers):
            images.append(("png", draw_layer(sliced_layer)))
        for suffix, image in images:
            image_file = sliced_file.with_name(f"{name}.layer-z{layer.top_z:g}.{suffix}")
            image_file.write_bytes(image)
            typer.echo(f"{image_file.relative_to(repository)} (layer {number})")
    return results


def chosen_layers(
    part_name: str, layers: Sequence[Layer], layer_number: int | None, layer_z: float | None
) -> list[Layer]:
    """The layers that --layer and --layer-z choose to draw whole. A layer that both choose is in the list twice.

    Layer 1 of --layer is the first layer on the plate. Prints a notice for a choice that the part has no layer for.
    """
    chosen = []
    if layer_number is not None:
        if layer_number <= len(layers):
            chosen.append(layers[layer_number - 1])
        else:
            typer.echo(
                f"part {part_name}: it has {count(len(layers), 'layer')} and no layer {layer_number}. "
                "Give --layer a lower number to draw it",
                err=True,
            )
    if layer_z is not None:
        found = layer_at(layers, layer_z)
        if found is None:
            typer.echo(
                f"part {part_name}: it is {layers[-1].top_z:g} mm tall and has no layer at {layer_z:g} mm. "
                "Give --layer-z a lower height to draw it",
                err=True,
            )
        else:
            chosen.append(found)
    return chosen


def exit_on_signal(number: int, frame: FrameType | None) -> NoReturn:
    """Raises SystemExit with the exit code that a shell reports for a process that the signal ended.

    Ignores SIGTERM and SIGHUP from then on. A signal can arrive twice, for example when uv run forwards one that the
    process group already got, and a second exception could keep the container from being removed.
    """
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    raise SystemExit(128 + number)
