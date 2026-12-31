"""The two slicers and their Docker images."""

import hashlib
from enum import StrEnum
from pathlib import Path

from workshop.docker import run_docker
from workshop.error import FIX_CAUSE_ADVICE

CONTAINER_FOLDER = Path(__file__).parent / "container"
# Bambu Studio has no Linux build for arm64, and every machine should run the same program.
PLATFORM = "linux/amd64"
VERSION_LABEL = "workshop.slicer.version"


class Slicer(StrEnum):
    """A slicer, named like its stage in the Dockerfile."""

    BAMBU = "bambu"
    ORCA = "orca"


def image_tag(slicer: Slicer) -> str:
    """The name of the slicer's image. It changes with the files that the image is built from."""
    content = hashlib.sha256()
    # The files only. Python writes its cache into a folder next to them.
    for file in sorted(path for path in CONTAINER_FOLDER.iterdir() if path.is_file() and not path.name.startswith(".")):
        content.update(file.name.encode() + b"\0" + file.read_bytes() + b"\0")
    return f"workshop-slicer-{slicer}:{content.hexdigest()[:16]}"


def slicer_version(slicer: Slicer) -> str | None:
    """The version of the slicer in its image, or None when the image is not built."""
    tag = image_tag(slicer)
    if not run_docker(CONTAINER_FOLDER, "image", "ls", "--quiet", tag, advice=FIX_CAUSE_ADVICE).strip():
        return None
    label = f'{{{{index .Config.Labels "{VERSION_LABEL}"}}}}'
    return run_docker(CONTAINER_FOLDER, "image", "inspect", "--format", label, tag, advice=FIX_CAUSE_ADVICE).strip()


def build_image(slicer: Slicer) -> None:
    """Builds the image of the slicer, which downloads the slicer."""
    run_docker(
        CONTAINER_FOLDER,
        "build",
        *("--platform", PLATFORM),
        *("--target", slicer),
        *("--tag", image_tag(slicer)),
        ".",
        advice=FIX_CAUSE_ADVICE,
    )
