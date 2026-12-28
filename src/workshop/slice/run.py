"""Slices the 3MF files of a run, each in its own container of a slicer image."""

import zipfile
from collections.abc import Iterator, Sequence
from contextlib import suppress
from pathlib import Path

from workshop.docker import create_container, remove_container, run_docker
from workshop.error import FIX_CAUSE_ADVICE, WorkshopError
from workshop.printer import Printer, SlicerProfiles
from workshop.process import held_signals
from workshop.slice.container.slice_file import INPUT_FILE, OUTPUT_FILE
from workshop.slice.image import PLATFORM, Slicer, image_tag

SLICED_FOLDER = "sliced"


def required_profiles(printer: Printer) -> SlicerProfiles:
    """The slicer profiles of the printer. A printer without them is an error."""
    if printer.slicer_profiles is None:
        raise WorkshopError(
            f"printer {printer.name}: it has no slicer profiles. "
            "Add the slicer_profiles table to the file of the printer in printers/"
        )
    return printer.slicer_profiles


def slice_files(
    repository: Path, slicer: Slicer, profiles: SlicerProfiles, files: Sequence[Path], output_folder: Path
) -> Iterator[tuple[Path, Path]]:
    """Slices the 3MF files among `files` into the `sliced` folder of the output folder, one after another.

    Yields each 3MF file with its sliced file when that is written. Overwrites files by name and deletes none.
    """
    sliced_folder = output_folder / SLICED_FOLDER
    sliced_folder.mkdir(parents=True, exist_ok=True)
    for file in files:
        if file.suffix == ".3mf":
            sliced_file = sliced_folder / f"{file.stem}.{slicer}.gcode.3mf"
            slice_file(repository, slicer, profiles, file, sliced_file)
            yield file, sliced_file


def has_painted_brim_ears(part_file: Path) -> bool:
    """Whether the 3MF file holds points for painted brim ears."""
    with zipfile.ZipFile(part_file) as archive:
        return "Metadata/brim_ear_points.txt" in archive.namelist()


def slice_file(repository: Path, slicer: Slicer, profiles: SlicerProfiles, part_file: Path, sliced_file: Path) -> None:
    """Slices one 3MF file in a new container without network, and removes the container.

    The files are copied in and out, so that nothing is mounted and the sliced file belongs to the current user.
    """
    advice = f"Fix why {slicer} cannot slice {part_file.relative_to(repository)}"
    container = None
    try:
        # The daemon finishes a create whose client is gone, and until then `docker rm` does not find the container.
        # A signal therefore waits until the id is stored.
        with held_signals():
            container = create_container(
                repository,
                *("--platform", PLATFORM),
                *("--network", "none"),
                image_tag(slicer),
                profiles.machine,
                profiles.process,
                profiles.filament,
                advice=advice,
            )
        run_docker(repository, "cp", "--quiet", str(part_file), f"{container}:{INPUT_FILE}", advice=advice)
        run_docker(repository, "start", "--attach", container, advice=advice)
        run_docker(repository, "cp", "--quiet", f"{container}:{OUTPUT_FILE}", str(sliced_file), advice=advice)
    finally:
        if container is not None:
            # A signal waits until the container is removed, because nothing removes it later.
            # An error raised here would hide the error of the slicer.
            with held_signals(), suppress(WorkshopError):
                remove_container(repository, container, advice=FIX_CAUSE_ADVICE)
