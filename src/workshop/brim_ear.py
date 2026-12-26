"""Finds where the brim ears of a part go: on the outermost corners that touch the plate."""

from collections.abc import Sequence

import numpy as np
import trimesh
from numpy.typing import NDArray
from scipy.spatial import ConvexHull

# In degrees, the turn of the outline at a vertex, not the inside angle. A vertex that turns more is sharp. It is above
# the turn between two segments of a meshed arc, which ANGULAR_TOLERANCE of mesh.py bounds.
MIN_SHARP_ANGLE = 8
# In mm. Sharp vertices this close may be one corner together. It covers a small chamfer.
MAX_CHAMFER_LENGTH = 2.0
# Neighbouring smooth vertices are one arc when their curvatures differ by at most this factor. The vertices of a meshed
# circle agree within a few percent. The vertex where a straight side or another radius starts differs by more.
MAX_CURVATURE_RATIO = 1.5
# In degrees, the turn of the outline at a corner, not the inside angle. It lies between the turns of regular outlines
# with 15 and 14 sides, so that no common angle sits on the limit.
MIN_CORNER_ANGLE = 25
# In degrees of turn, not the inside angle. Close to the 180 that a half-round end turns, which is not one corner.
MAX_CORNER_ANGLE = 175
TIE_TOLERANCE = 0.0001  # In mm. Points this close to the furthest one are equally far out.
DIAGONALS = ((1.0, 1.0), (-1.0, 1.0), (-1.0, -1.0), (1.0, -1.0))


def find_ear_centres(meshes: Sequence[trimesh.Trimesh], tolerance: float) -> NDArray[np.float64]:
    """The X and Y of each brim ear on the plate, as an array (n, 2).

    The meshes are the bodies of one part as it prints, standing on z = 0, and `tolerance` is how far they may be from
    the true surface, in mm. The array is empty when they have no flat contact area with the plate. A shape without
    corners, such as a circle, gets its ears in the diagonal directions.
    """
    outline = contact_outline(meshes, tolerance)
    if not len(outline):
        return outline
    centres = corner_ear_centres(outline) or [furthest_point(outline, diagonal) for diagonal in DIAGONALS]
    return np.array(centres)


def contact_outline(meshes: Sequence[trimesh.Trimesh], tolerance: float) -> NDArray[np.float64]:
    """The convex hull of the flat faces on the plate, counterclockwise. Empty when there is none."""
    points = np.concatenate([flat_face_points(mesh, tolerance) for mesh in meshes])
    return points[ConvexHull(points).vertices] if len(points) else points


def flat_face_points(mesh: trimesh.Trimesh, tolerance: float) -> NDArray[np.float64]:
    """The X and Y of the corners of the triangles that form flat faces on the plate, as an array (n, 2)."""
    # The tolerance also absorbs the rounding from turning a part.
    on_plate = np.all(np.abs(mesh.triangles[:, :, 2]) <= tolerance, axis=1)
    pair_on_plate = on_plate[mesh.face_adjacency]
    # A patch is a connected group of triangles on the plate. Each other triangle is a group of its own.
    patches = trimesh.graph.connected_component_labels(
        mesh.face_adjacency[pair_on_plate.all(axis=1)], node_count=len(mesh.faces)
    )
    border = pair_on_plate[:, 0] != pair_on_plate[:, 1]
    border_patches = patches[mesh.face_adjacency[border][pair_on_plate[border]]]
    border_ends = mesh.vertices[mesh.face_adjacency_edges[border]]
    areas = np.bincount(patches, weights=mesh.area_faces)
    border_lengths = np.bincount(
        border_patches, weights=np.linalg.norm(border_ends[:, 1] - border_ends[:, 0], axis=1), minlength=len(areas)
    )
    # The smallest angle between the faces on both sides of each patch border, in radians as trimesh returns it.
    border_angles = np.full(len(areas), np.inf)
    np.minimum.at(border_angles, border_patches, mesh.face_adjacency_angles[border])
    plate_patches = np.unique(border_patches)
    # A curved surface rests on a flat strip of its mesh. This is the height by which a curve through the strip would
    # bulge, which the mesh tolerance bounds. A real flat face is so wide, or meets its sides at such an angle, that the
    # height is greater. Twice the area divided by the border length is the width of a long strip, also of a ring.
    widths = 2 * areas[plate_patches] / border_lengths[plate_patches]
    bulge_heights = widths * border_angles[plate_patches] / 8
    on_flat_face = np.isin(patches, plate_patches[bulge_heights > tolerance])
    return mesh.triangles[on_flat_face][:, :, :2].reshape(-1, 2)


def corner_ear_centres(outline: NDArray[np.float64]) -> list[NDArray[np.float64]]:
    """The centres of the ears on the corners of a counterclockwise convex outline, one per corner.

    A corner is a sharp vertex, a group of sharp vertices close together, or an arc with a smaller radius than what is
    on both sides of it. The centre is the vertex of a sharp corner, the middle of the arc of a rounded one, or a point
    on a small chamfer.
    """
    edges = np.roll(outline, -1, axis=0) - outline
    # Headings, turns and directions are in radians.
    headings = np.arctan2(edges[:, 1], edges[:, 0])
    # The turn at each vertex, between -pi and pi, so that rounding cannot make it almost a full circle.
    turns = (headings - np.roll(headings, 1) + np.pi) % (2 * np.pi) - np.pi
    lengths = np.linalg.norm(edges, axis=1)
    # In radians per mm. For vertices on a circle it is one over the radius, however unevenly they are spaced.
    curvatures = turns / ((lengths + np.roll(lengths, 1)) / 2)
    sharp = turns > np.radians(MIN_SHARP_ANGLE)
    previous_sharp = np.roll(sharp, 1)
    previous_curvatures = np.roll(curvatures, 1)
    similar = (curvatures <= MAX_CURVATURE_RATIO * previous_curvatures) & (
        previous_curvatures <= MAX_CURVATURE_RATIO * curvatures
    )
    pieces = cyclic_runs(
        np.where(sharp, previous_sharp & (np.roll(lengths, 1) <= MAX_CHAMFER_LENGTH), ~previous_sharp & similar)
    )
    # A sharp vertex counts as an arc of radius zero.
    piece_curvatures = [np.inf if sharp[piece[0]] else curvatures[piece].mean() for piece in pieces]
    min_corner_radians, max_corner_radians = np.radians((MIN_CORNER_ANGLE, MAX_CORNER_ANGLE))
    centres = []
    for index, piece in enumerate(pieces):
        total = turns[piece].sum()
        if sharp[piece[0]]:
            is_one_corner = min_corner_radians <= total <= max_corner_radians
        else:
            # The arc also turns half a segment before its first vertex and after its last one.
            arc_turn = total + (turns[piece[0]] + turns[piece[-1]]) / 2
            neighbours = (piece_curvatures[index - 1], piece_curvatures[(index + 1) % len(pieces)])
            is_one_corner = min_corner_radians <= arc_turn <= max_corner_radians and piece_curvatures[index] > max(
                neighbours
            )
        if is_one_corner:
            # The outward normal of the edge before the piece, turned half way towards that of the edge after it.
            outward = float(headings[piece[0] - 1] - np.pi / 2 + total / 2)
            centres.append(furthest_point(outline, (np.cos(outward), np.sin(outward))))
        elif sharp[piece[0]]:
            centres += list(outline[piece][turns[piece] >= min_corner_radians])
    return centres


def cyclic_runs(joins_previous: NDArray[np.bool_]) -> list[NDArray[np.int64]]:
    """The indices of a cyclic sequence, split into runs. `joins_previous` marks the items that continue a run."""
    indices = np.arange(len(joins_previous))
    starts = np.flatnonzero(~joins_previous)
    if not len(starts):
        return [indices]
    return np.split(np.roll(indices, -starts[0]), starts[1:] - starts[0])


def furthest_point(outline: NDArray[np.float64], direction: tuple[float, float]) -> NDArray[np.float64]:
    """The point of the outline furthest out in a direction, or the mean of the points that tie for it."""
    distances = outline @ np.array(direction) / np.linalg.norm(direction)
    return outline[distances >= distances.max() - TIE_TOLERANCE].mean(axis=0)
