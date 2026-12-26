"""Matches bodies of two STEP files by their geometry."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import trimesh
from build123d.topology import Shape

from workshop.joint_check import shared_volume

MATCH_TOLERANCE = 0.0001  # In mm. Covers the rounding of one body in two STEP files and their meshes.
MAX_UNSHARED_VOLUME = 0.01  # In mm3. Covers rounding in the CAD kernel.

type ShapePredicate = Callable[[Shape, Shape], bool]
"""A function that tells whether a claim about two shapes holds, such as `fill_same_space`."""


@dataclass(frozen=True)
class Body:
    """One body of a scene, with its mesh and colour."""

    shape: Shape
    """The CAD shape. In the assembly, a body of a part has the shape from the part's own file, so that a comparison
    recognises a pair of bodies that it has already checked. The mesh is from the assembly file."""
    mesh: trimesh.Trimesh
    colour: str


def have_equal_measures(first: trimesh.Trimesh, second: trimesh.Trimesh) -> bool:
    """Whether the bounds, the volume and the centre of mass of two meshes agree within the tolerance."""
    return bool(
        np.allclose(first.bounds, second.bounds, rtol=0, atol=MATCH_TOLERANCE)
        and np.allclose(first.center_mass, second.center_mass, rtol=0, atol=MATCH_TOLERANCE)
        # A surface that moves by the tolerance changes the volume by the tolerance times its area.
        and abs(first.volume - second.volume) <= MATCH_TOLERANCE * first.area
    )


def have_equal_vertices(first: trimesh.Trimesh, second: trimesh.Trimesh) -> bool:
    """Whether every vertex of each mesh has a counterpart in the other within the tolerance."""
    return all(
        bool(np.all(mesh.kdtree.query(other.vertices)[0] <= MATCH_TOLERANCE))
        for mesh, other in ((first, second), (second, first))
    )


def fill_same_space(first: Shape, second: Shape) -> bool:
    """Whether two shapes fill the same space, so that neither has volume outside the other."""
    volume = max(sum(solid.volume for solid in shape.solids()) for shape in (first, second))
    return volume - shared_volume(first, second) <= MAX_UNSHARED_VOLUME


def have_equal_bodies(first: Sequence[Body], second: Sequence[Body], cached_fill_same_space: ShapePredicate) -> bool:
    """Whether two sequences have the same bodies with the same colours.

    Two bodies are the same when their measures and vertices agree and they fill the same space. Each body of one
    sequence needs its own counterpart in the other. Triangles are not compared, because two STEP files can split the
    same face into different ones.
    """
    if len(first) != len(second):
        return False
    candidates: list[list[int]] = []
    for body in first:
        matching = [
            index
            for index, other in enumerate(second)
            if body.colour == other.colour
            and have_equal_measures(body.mesh, other.mesh)
            and have_equal_vertices(body.mesh, other.mesh)
        ]
        if not matching:
            return False
        candidates.append(matching)
    # The shared volume of one detailed body can take seconds, so it is left until every other check has passed.
    unpaired = set(range(len(second)))
    for body, matching in zip(first, candidates, strict=True):
        counterpart = next(
            (
                index
                for index in matching
                if index in unpaired and cached_fill_same_space(body.shape, second[index].shape)
            ),
            None,
        )
        if counterpart is None:
            return False
        unpaired.remove(counterpart)
    return True
