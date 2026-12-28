"""Turns parts into the meshes that are printed."""

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh
from build123d import Axis
from build123d.topology import Shape
from numpy.typing import NDArray

# OCP is a compiled library without type information.
from OCP.BRepMesh import BRepMesh_IncrementalMesh  # pyright: ignore[reportAttributeAccessIssue]
from OCP.StlAPI import StlAPI_Writer  # pyright: ignore[reportAttributeAccessIssue]

from workshop.brim_ear import find_ear_centres
from workshop.error import WorkshopError
from workshop.model import Part
from workshop.seam import find_seam_codes

TOLERANCE = 0.001
ANGULAR_TOLERANCE = 0.1  # In radians.


@dataclass(frozen=True)
class PartMesh:
    """A part as it prints: turned, standing on z = 0, and scaled."""

    part: Part
    body: trimesh.Trimesh
    inlays: dict[str, trimesh.Trimesh]
    seam_codes: list[str]
    """Bambu Studio's seam paint code of each triangle of the body. An unpainted triangle has an empty one."""
    ear_centres: NDArray[np.float64] = field(default_factory=lambda: np.empty((0, 2)))
    """X and Y of each brim ear on the plate."""


def mesh_part(part: Part) -> PartMesh:
    """The meshes of the part's body and inlays, the seam paint codes and the brim ear centres."""
    body = mesh_shape(turn(part.shape, part.print_rotation))
    inlays = {inlay_name: mesh_shape(turn(shape, part.print_rotation)) for inlay_name, shape in part.inlays.items()}
    meshes = [body, *inlays.values()]
    lowest = min(mesh.bounds[0][2] for mesh in meshes)
    for mesh in meshes:
        mesh.apply_translation((0.0, 0.0, -lowest))
    strokes = part.seam(body.vertices, body.faces) if part.seam else []
    seam_codes = find_seam_codes(body.vertices, body.faces, strokes)
    for mesh in meshes:
        mesh.vertices = mesh.vertices * (part.xy_scale, part.xy_scale, 1.0)
    if part.brim_ears is None:
        return PartMesh(part, body, inlays, seam_codes)
    ear_centres = find_ear_centres(meshes, TOLERANCE)
    if not len(ear_centres):
        raise WorkshopError(
            f"part {part.name}: the part touches the plate only along an edge or at a point. "
            "Turn it with print_rotation or remove brim_ears"
        )
    return PartMesh(part, body, inlays, seam_codes, ear_centres)


def turn(shape: Shape, rotation: tuple[float, float, float]) -> Shape:
    """The shape turned about X, then Y, then Z, by the angles in degrees."""
    for axis, angle in zip((Axis.X, Axis.Y, Axis.Z), rotation, strict=True):
        if angle:
            shape = shape.rotate(axis, angle)
    return shape


def mesh_shape(shape: Shape) -> trimesh.Trimesh:
    """A mesh within TOLERANCE of the true surface.

    The tolerance is absolute. build123d's own STL export makes it relative to the size of each edge, which lets long
    edges deviate by several hundredths of a millimetre.
    """
    BRepMesh_IncrementalMesh(shape.wrapped, TOLERANCE, False, ANGULAR_TOLERANCE, True)
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "shape.stl"
        if not writer.Write(shape.wrapped, str(path)):
            raise WorkshopError(
                "a shape could not be turned into a mesh. Check that every part and inlay is a valid solid"
            )
        return trimesh.load_mesh(path)
