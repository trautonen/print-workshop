"""What a project's build function returns."""

import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from build123d.topology import Shape
from numpy.typing import NDArray

from workshop.error import WorkshopError

if TYPE_CHECKING:
    from workshop.joint import Joint

ASSEMBLY_NAME = "assembly"

type SeamPainter = Callable[[NDArray[np.float64], NDArray[np.int64]], NDArray[np.bool_]]
"""Gets the vertices (n, 3) and triangles (m, 3) of a part's body as it stands on the plate, before scaling.
Returns which triangles to paint as the seam."""


@dataclass(frozen=True)
class Part:
    """A printed part, modelled where it sits in the assembly."""

    name: str
    shape: Shape
    print_rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    """Degrees about X, then Y, then Z, that turn the part onto the plate."""
    inlays: Mapping[str, Shape] = field(default_factory=dict)
    """Bodies that can print in a second colour, by the name the slicer shows."""
    object_name: str | None = None
    """Name of the object in the slicer. Default: the part's name."""
    body_name: str | None = None
    """Name of the main body in the slicer. Default: the part's name."""
    xy_scale: float = 1.0
    seam: SeamPainter | None = None
    bodies: int = 1
    """Separate bodies expected in the mesh."""

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.name) or self.name == ASSEMBLY_NAME:
            raise WorkshopError(
                f'part "{self.name}": the name is not valid. '
                f'Use lower-case letters, digits, _ and -, other than "{ASSEMBLY_NAME}"'
            )
        file_names = Counter(inlay_file_name(self.name, inlay_name) for inlay_name in self.inlays)
        for file_name, count in file_names.items():
            if count > 1:
                raise WorkshopError(
                    f"part {self.name}: two inlays would be written to {file_name}.stl. Rename one of them"
                )


@dataclass(frozen=True)
class Hardware:
    """A screw, card or device in the assembly. It is never exported for printing."""

    name: str
    shape: Shape


@dataclass(frozen=True)
class Model:
    """The parts of a project, with the hardware and the screw joints in their assembly."""

    parts: Sequence[Part]
    hardware: Sequence[Hardware] = ()
    joints: "Sequence[Joint]" = ()
    """Their screws, washers and nuts are added to the assembly, and each joint is checked."""

    def __post_init__(self) -> None:
        for name, count in Counter(part.name for part in self.parts).items():
            if count > 1:
                raise WorkshopError(f"part {name}: {count} parts have this name. Give each part its own name")
        for name, count in Counter(joint.name for joint in self.joints).items():
            if count > 1:
                raise WorkshopError(f"joint {name}: {count} joints have this name. Give each joint its own name")
        part_names = [part.name for part in self.parts]
        for joint in self.joints:
            for key, name in {"head_part": joint.head_part, "tip_part": joint.tip_part}.items():
                if name not in part_names:
                    raise WorkshopError(
                        f'joint {joint.name}: there is no part "{name}" for {key}. Parts: {", ".join(part_names)}'
                    )


def inlay_file_name(part_name: str, inlay_name: str) -> str:
    """The name, without a suffix, of the file that an inlay is written to."""
    return f"{part_name}_{re.sub(r'[^a-z0-9]+', '_', inlay_name.lower()).strip('_')}"
