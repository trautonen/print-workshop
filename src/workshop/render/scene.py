"""The scenes that renders show: each part with its inlays, and the assembly.

The scenes of every render except a cut come from STEP files, also for the working tree, because a round trip through
STEP changes the order of the vertices. The scenes of a cut are built from the faces of the model in memory.
"""

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from build123d import Solid, import_step
from build123d.topology import Shape
from numpy.typing import NDArray

from workshop.error import WorkshopError
from workshop.joint_check import MAX_SHARED_VOLUME, intersection_solids
from workshop.mesh import mesh_shape
from workshop.model import ASSEMBLY_NAME
from workshop.render.match import Body, fill_same_space, have_equal_measures

BODY_COLOUR = "#d4d4d0"
INLAY_COLOURS = ("#1f5fa8", "#c0392b", "#2e8b57")
HARDWARE_COLOUR = "#7d8590"
# The first colours of the parts in a cut, which differ from those of inlays, hardware and overlaps. part_colours in
# section.py calculates the colours of further parts.
CUT_COLOURS = ("#e69f00", "#56b4e9", "#f0e442", "#a0765b", "#b39ddb", "#9ccc65", "#f4a6a6", "#4db6ac")
OVERLAP_COLOUR = "#ff00ff"

type Bounds = NDArray[np.float64]
"""Two rows, the lowest and the highest corner of a box."""
type PartPair = tuple[str, str]
"""The names of two parts that share volume."""


@dataclass(frozen=True)
class Scene:
    """What one image group shows: a part with its inlays, or the assembly."""

    bodies: list[Body]

    @property
    def bounds(self) -> Bounds:
        return enclosing_bounds([body.mesh.bounds for body in self.bodies])


@dataclass(frozen=True)
class Scenes:
    """The scenes of the parts in one folder of STEP files, and of the assembly when the folder has one."""

    parts: dict[str, Scene]
    assembly: Scene | None

    def overlaps(self) -> list[PartPair]:
        """The pairs of different parts that share volume."""
        pairs = []
        for (first, scene), (second, other) in itertools.combinations(self.parts.items(), 2):
            if parts_share_volume(
                [(body.shape, body.mesh.bounds) for body in scene.bodies],
                [(body.shape, body.mesh.bounds) for body in other.bodies],
            ):
                pairs.append((first, second))
        return pairs

    def shown(self, *, is_assembly_shown: bool) -> dict[str, Scene]:
        scenes = dict(self.parts)
        if is_assembly_shown and self.assembly is not None:
            scenes[ASSEMBLY_NAME] = self.assembly
        return scenes


def boxes_overlap(first: Bounds, second: Bounds) -> bool:
    """Whether the two boxes share volume."""
    return bool(np.all(first[0] < second[1]) and np.all(second[0] < first[1]))


def shared_solids(first: Sequence[tuple[Shape, Bounds]], second: Sequence[tuple[Shape, Bounds]]) -> Iterator[Solid]:
    """The solids that two parts both fill. Each part is its bodies, each with the box around it."""
    for (shape, box), (other, other_box) in itertools.product(first, second):
        if boxes_overlap(box, other_box):
            yield from intersection_solids(shape, other)


def parts_share_volume(first: Sequence[tuple[Shape, Bounds]], second: Sequence[tuple[Shape, Bounds]]) -> bool:
    """Whether two parts share more than MAX_SHARED_VOLUME. Each part is its bodies, each with the box around it."""
    volumes = (solid.volume for solid in shared_solids(first, second))
    return any(total > MAX_SHARED_VOLUME for total in itertools.accumulate(volumes))


def enclosing_bounds(boxes: Sequence[Bounds]) -> Bounds:
    """The smallest box that encloses all the boxes."""
    corners = np.array(boxes, dtype=np.float64)
    return np.vstack([corners[:, 0].min(axis=0), corners[:, 1].max(axis=0)])


def load_scenes(folder: Path) -> Scenes:
    """The scenes in the STEP files in the folder. Parts are shown as modelled, not as printed."""
    parts: dict[str, Scene] = {}
    for file in sorted(folder.glob("*.step")):
        if file.stem != ASSEMBLY_NAME:
            parts[file.stem] = Scene(part_bodies(import_children(file)))
    assembly_file = folder / f"{ASSEMBLY_NAME}.step"
    if not assembly_file.is_file():
        return Scenes(parts, None)
    # The assembly lists each part followed by its inlays, then the hardware. Parts are recognised by their geometry,
    # because the labels are unreliable in files where bodies share one shape: all of them have the same label there.
    unmatched = dict(parts)
    remaining = [Body(shape, mesh_shape(shape), HARDWARE_COLOUR) for shape in import_children(assembly_file)]
    bodies: list[Body] = []
    while remaining:
        name = leading_part(remaining, unmatched)
        if name is None:
            bodies.append(remaining.pop(0))
        else:
            for part_body in unmatched.pop(name).bodies:
                bodies.append(replace(remaining.pop(0), shape=part_body.shape, colour=part_body.colour))
    return Scenes(parts, Scene(bodies))


def leading_part(bodies: Sequence[Body], parts: dict[str, Scene]) -> str | None:
    """The name of the part whose bodies come first, or None when they are not the bodies of any part."""
    names = [name for name, part in parts.items() if leading_bodies_have_equal_measures(bodies, part)]
    if len(names) > 1:
        # Interlocking parts can agree in every measure. The shared volume of one detailed body can take seconds, so a
        # single match is taken without it.
        return next((name for name in names if leading_bodies_fill_same_space(bodies, parts[name])), None)
    return names[0] if names else None


def leading_bodies_have_equal_measures(bodies: Sequence[Body], part: Scene) -> bool:
    """Whether the first bodies have the same measures as the bodies of the part, one by one."""
    return len(bodies) >= len(part.bodies) and all(
        have_equal_measures(body.mesh, part_body.mesh) for body, part_body in zip(bodies, part.bodies, strict=False)
    )


def leading_bodies_fill_same_space(bodies: Sequence[Body], part: Scene) -> bool:
    """Whether the first bodies fill the same space as the bodies of the part, one by one."""
    return all(
        fill_same_space(body.shape, part_body.shape) for body, part_body in zip(bodies, part.bodies, strict=False)
    )


def import_children(file: Path) -> list[Shape]:
    """The shapes in a STEP file."""
    children = list(import_step(file).children)
    if not children:
        raise WorkshopError(
            f"STEP file {file.name}: it holds no shapes. Check the shapes that the project's build function returns"
        )
    return children


def part_bodies(shapes: Sequence[Shape]) -> list[Body]:
    """The body of a part, then its inlays in order."""
    colours = body_colours(BODY_COLOUR, len(shapes) - 1)
    return [Body(shape, mesh_shape(shape), colour) for shape, colour in zip(shapes, colours, strict=True)]


def body_colours(main_colour: str, inlay_count: int) -> list[str]:
    """The colour of a part's main body and then the colours of its inlays."""
    return [main_colour, *(INLAY_COLOURS[index % len(INLAY_COLOURS)] for index in range(inlay_count))]
