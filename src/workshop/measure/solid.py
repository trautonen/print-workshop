"""Joins a part's meshes into one solid and gives its triangles."""

import manifold3d
import numpy as np
import trimesh
from numpy.typing import NDArray

from workshop.mesh import PartMesh


def join_solid(mesh: PartMesh) -> manifold3d.Manifold | None:
    """The body and all inlays as one solid. None when a mesh is not closed."""
    bodies = [mesh.body, *mesh.inlays.values()]
    if not all(body.is_volume for body in bodies):
        return None
    solids = [
        manifold3d.Manifold(manifold3d.Mesh64(np.asarray(body.vertices, np.float64), np.asarray(body.faces, np.uint64)))
        for body in bodies
    ]
    return manifold3d.Manifold.batch_boolean(solids, manifold3d.OpType.Add)


def surface_triangles(solid: manifold3d.Manifold) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """The corners (n, 3, 3) and outward unit normals (n, 3) of the solid's triangles that have an area."""
    mesh = solid.to_mesh64()
    corners = mesh.vert_properties[:, :3][mesh.tri_verts]
    normals, has_area = trimesh.triangles.normals(corners)
    return corners[has_area], normals
