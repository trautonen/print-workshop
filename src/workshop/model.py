"""What a project's build function returns."""

import math
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import ReprEnum, StrEnum
from typing import TYPE_CHECKING

import numpy as np
from build123d.topology import Shape
from numpy.typing import NDArray

from workshop.error import WorkshopError
from workshop.filament import Filament

if TYPE_CHECKING:
    from workshop.joint import Joint

ASSEMBLY_NAME = "assembly"
DEFAULT_LAYER_HEIGHT = 0.2  # In mm. Most parts of the projects print with 0.2 mm layers.
# The limits of the "Head diameter" slider of Bambu Studio's brim ears tool.
MIN_EAR_DIAMETER = 5.0
MAX_EAR_DIAMETER = 20.0
# The limits of Bambu Studio's brim_object_gap option.
MIN_EAR_GAP = 0.0
MAX_EAR_GAP = 2.0


@dataclass(frozen=True)
class SeamStroke:
    """A piece of seam painting on a part's body. The strokes of a part add up, also on one triangle."""

    mask: NDArray[np.bool_]
    """Which of the body's triangles the stroke may paint."""
    line: NDArray[np.float64] | None = None
    """Points (k, 3) of a polyline, at least two. The paint is a narrow strip along it, within the masked triangles.

    None paints every masked triangle whole.
    """


type SeamPainter = Callable[[NDArray[np.float64], NDArray[np.int64]], list[SeamStroke]]
"""Gets the vertices (n, 3) and triangles (m, 3) of a part's body and returns the strokes of its seam.

The vertices and the lines of the strokes are in millimetres, of the body turned by print_rotation and standing on
z = 0, before xy_scale.
"""


@dataclass(frozen=True)
class BrimEars:
    """Painted brim ears (mouse ears) on the outermost corners of a part that touch the plate."""

    diameter: float
    """The "Head diameter" of Bambu Studio's brim ears tool, in mm."""
    gap: float | None = None
    """Distance from the outline of the first layer to the innermost brim line, in mm.

    None leaves it to the process preset.
    """


class BridgeDirection(float, ReprEnum):
    """The directions that the lines in the external bridges of a part can have, in degrees from X on the plate."""

    DIAGONAL = 45


class WallGenerator(StrEnum):
    """The wall generators that a part can name, by the value that Bambu Studio reads."""

    ARACHNE = "arachne"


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
    brim_ears: BrimEars | None = None
    bridge_direction: BridgeDirection | None = None
    """The direction of the lines in external bridges, in degrees from X on the plate, after print_rotation.

    None leaves the direction to Bambu Studio.
    """
    wall_generator: WallGenerator | None = None
    """The wall generator that slices the part.

    None leaves the choice to the process preset.
    """
    bodies: int = 1
    """Separate bodies expected in the mesh."""
    layer_height: float = DEFAULT_LAYER_HEIGHT
    """Layer height in mm of the part.

    `workshop check` measures the largest overhang with it, and `workshop slice` slices with it. The exported files do
    not hold it. The user still sets the layer height in the slicer, and neither command can see a difference between
    the two.
    """
    first_layer_height: float | None = None
    """Height in mm of the first layer of the part. None means layer_height.

    `workshop check` measures the largest overhang with it, and `workshop slice` slices with it. The exported files do
    not hold it. The user still sets the first layer height in the slicer, and neither command can see a difference
    between the two.
    """
    filament: Filament = Filament.PLA
    """Filament of the part.

    `workshop slice` slices the part with the profile of this filament. The exported files do not hold it. The user
    still chooses the filament in the slicer.
    """

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.name) or self.name == ASSEMBLY_NAME:
            raise WorkshopError(
                f'part "{self.name}": the name is not valid. '
                f'Use lower-case letters, digits, _ and -, other than "{ASSEMBLY_NAME}"'
            )
        if self.brim_ears is not None:
            diameter, gap = self.brim_ears.diameter, self.brim_ears.gap
            if not MIN_EAR_DIAMETER <= diameter <= MAX_EAR_DIAMETER:
                raise WorkshopError(
                    f"part {self.name}: brim ear diameter {diameter:g} mm is outside "
                    f"{MIN_EAR_DIAMETER:g} to {MAX_EAR_DIAMETER:g} mm. Change diameter"
                )
            if gap is not None and not MIN_EAR_GAP <= gap <= MAX_EAR_GAP:
                raise WorkshopError(
                    f"part {self.name}: brim ear gap {gap:g} mm is outside "
                    f"{MIN_EAR_GAP:g} to {MAX_EAR_GAP:g} mm. Change gap or leave it out"
                )
        for key, height in {"layer_height": self.layer_height, "first_layer_height": self.first_layer_height}.items():
            if height is not None and not (math.isfinite(height) and height > 0):
                raise WorkshopError(
                    f"part {self.name}: {key} {height:g} mm is not a positive, finite height. "
                    f"Change {key} or leave it out"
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
