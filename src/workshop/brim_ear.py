"""Finds where the brim ears of a part go: on the outermost corners that touch the plate."""

from collections.abc import Sequence

import numpy as np
import trimesh
from numpy.typing import NDArray
from scipy.spatial import ConvexHull

# In degrees, the turn of the outline at a vertex. A vertex that turns at least this much is sharp, and a smaller turn
# beside it does not count towards its corner. The value is above the turn between two segments of a meshed arc, which
# ANGULAR_TOLERANCE of mesh.py bounds.
MIN_SHARP_TURN = 8
# In mm. Sharp vertices at most this far apart along the outline are one group, together with the arc between them. A
# group in which no two vertices are further apart than this shares one ear, which covers a small chamfer. In a wider
# group, each vertex gets its own ear, the vertices of its arc included.
MAX_CHAMFER_LENGTH = 2.0
# Neighbouring smooth vertices are one arc when their curvatures differ by at most this factor, after allowing for what
# the rounding of the mesh coordinates can change. Without rounding, neighbouring vertices of one meshed arc agree
# within a few percent. The vertex between two touching arcs has a curvature between theirs, so touching arcs with radii
# within about a sixth of each other count as one arc. Telling two arcs apart also needs segments that are long against
# the rounding.
MAX_CURVATURE_RATIO = 1.08
# In degrees, the smallest turn of the outline at a corner. An arc made of several radii is judged one radius at a time,
# so stretches that each turn less get no ear. The value lies between the turns of regular outlines with 15 and 14
# sides, so that no common angle sits on the limit.
MIN_CORNER_TURN = 25
# In degrees. An arc that turns further is no corner. It is just below the 180 that a half-round end turns. Sharp
# vertices have no such limit, because the end of a narrow strap or a needle tip can turn about 180 within one group.
MAX_CORNER_TURN = 179
# In mm. Lengths that differ by at most this are equal. It covers the rounding of the mesh coordinates, which are
# 32-bit floats.
LENGTH_TOLERANCE = 0.0001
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
    """The convex hull of the flat faces on the plate, anticlockwise. Empty when there is none."""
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
    on_border = pair_on_plate[:, 0] != pair_on_plate[:, 1]
    border_patches = patches[mesh.face_adjacency[on_border][pair_on_plate[on_border]]]
    border_ends = mesh.vertices[mesh.face_adjacency_edges[on_border]]
    areas = np.bincount(patches, weights=mesh.area_faces)
    border_lengths = np.bincount(
        border_patches, weights=np.linalg.norm(border_ends[:, 1] - border_ends[:, 0], axis=1), minlength=len(areas)
    )
    # The smallest angle between the faces on both sides of each patch border, in radians as trimesh returns it.
    border_angles = np.full(len(areas), np.inf)
    np.minimum.at(border_angles, border_patches, mesh.face_adjacency_angles[on_border])
    plate_patches = np.unique(border_patches)
    # A curved surface rests on a flat strip of its mesh. This is the height by which a curve through the strip would
    # bulge, which the mesh tolerance bounds. A real flat face is so wide, or meets its sides at such an angle, that the
    # height is greater. Twice the area divided by the border length is the width of a long strip, also of a ring.
    widths = 2 * areas[plate_patches] / border_lengths[plate_patches]
    bulge_heights = widths * border_angles[plate_patches] / 8
    on_flat_face = np.isin(patches, plate_patches[bulge_heights > tolerance])
    return mesh.triangles[on_flat_face][:, :, :2].reshape(-1, 2)


def corner_ear_centres(outline: NDArray[np.float64]) -> list[NDArray[np.float64]]:
    """The centres of the ears on the corners of an anticlockwise convex outline.

    A corner is a sharp vertex, a group of sharp vertices or an arc that turns at least MIN_CORNER_TURN degrees. An arc
    also has an upper limit, MAX_CORNER_TURN. The ear of a corner is at the point furthest out half way between the
    outward directions of its two sides, such as the vertex of a sharp corner or the middle of an arc. A wide group
    differs, see MAX_CHAMFER_LENGTH.
    """
    edges = np.roll(outline, -1, axis=0) - outline
    # Headings and turns are in radians.
    headings = np.arctan2(edges[:, 1], edges[:, 0])
    # The turn at each vertex, between -pi and pi, so that rounding cannot make it almost a full circle.
    turns = (headings - np.roll(headings, 1) + np.pi) % (2 * np.pi) - np.pi
    lengths = np.linalg.norm(edges, axis=1)
    previous_lengths = np.roll(lengths, 1)
    # The mean length of the two edges at each vertex.
    mean_lengths = (lengths + previous_lengths) / 2
    # In radians per mm. For vertices on a circle it is one over the radius, however unevenly they are spaced.
    curvatures = turns / mean_lengths
    sharp = turns >= np.radians(MIN_SHARP_TURN)
    # The sharp vertices and the arcs between those that are close together.
    grouped = sharp.copy()
    # Each span starts at a sharp vertex and ends before the next one.
    for span in cyclic_runs(~sharp):
        if sharp[span[0]] and lengths[span].sum() <= MAX_CHAMFER_LENGTH + LENGTH_TOLERANCE:
            grouped[span] = True
    previous_grouped = np.roll(grouped, 1)
    errors = curvature_errors(outline, lengths, mean_lengths)
    lowest, highest = curvatures - errors, curvatures + errors
    similar = (lowest <= MAX_CURVATURE_RATIO * np.roll(highest, 1)) & (
        np.roll(lowest, 1) <= MAX_CURVATURE_RATIO * highest
    )
    joins = np.where(
        grouped,
        previous_grouped & (previous_lengths <= MAX_CHAMFER_LENGTH + LENGTH_TOLERANCE),
        ~previous_grouped & similar,
    )
    min_corner_turn, max_corner_turn = np.radians((MIN_CORNER_TURN, MAX_CORNER_TURN))
    centres = []
    for run in cyclic_runs(joins):
        is_group = grouped[run[0]]
        run_vertex_turn = turns[run].sum()
        # An arc also turns half a segment before its first vertex and after its last one.
        run_end_turn = 0 if is_group else (turns[run[0]] + turns[run[-1]]) / 2
        run_turn = run_vertex_turn + run_end_turn
        if run_turn < min_corner_turn or (not is_group and run_turn > max_corner_turn):
            continue
        vertices = outline[run]
        run_extent = np.linalg.norm(vertices[:, None] - vertices, axis=2).max()
        if is_group and run_extent > MAX_CHAMFER_LENGTH + LENGTH_TOLERANCE:
            centres.extend(vertices)
        else:
            # The outward normal of the edge before the run, turned half way towards that of the edge after it.
            outward_heading = float(headings[run[0] - 1] - np.pi / 2 + run_vertex_turn / 2)
            centres.append(furthest_point(outline, (np.cos(outward_heading), np.sin(outward_heading))))
    return centres


def curvature_errors(
    outline: NDArray[np.float64], lengths: NDArray[np.float64], mean_lengths: NDArray[np.float64]
) -> NDArray[np.float64]:
    """How far the rounding of the coordinates can move the curvature at each vertex, in radians per mm.

    `lengths` holds the length of the edge after each vertex, and `mean_lengths` the mean of the two edges at it.
    """
    # The mesh is an STL file, which holds each coordinate as a 32-bit float.
    spacing = float(np.spacing(np.float32(np.abs(outline).max())))
    # Each end of an edge may be off by half the spacing in X and in Y, which turns the edge by this much.
    heading_errors = np.sqrt(2) * spacing / lengths
    return (heading_errors + np.roll(heading_errors, 1)) / mean_lengths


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
    return outline[distances >= distances.max() - LENGTH_TOLERANCE].mean(axis=0)
