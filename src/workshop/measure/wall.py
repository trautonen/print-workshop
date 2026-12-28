"""Finds the thinnest wall of a solid."""

from dataclasses import dataclass

import manifold3d
import numpy as np
from numpy.typing import NDArray

from workshop.measure.solid import surface_triangles

MAX_MEASURED_THICKNESS = 3.0  # In mm. Thicker walls are not measured.
SAMPLE_SPACING = 1.0
CELL_SIZE = 0.5
RAY_DEPTH = 0.0001  # Depth below the surface, so that a ray does not hit the triangle it starts on.
# In mm. Mesh coordinates are rounded, so a wall of exactly the limit can measure slightly less.
THICKNESS_ROUNDING = 0.001
MAX_ANGLE_FROM_PARALLEL = 8
# A taper is looked for at a series of places towards the line where the flat planes of the two sides would meet. The
# first place is at EDGE_APPROACH_RATIO of the distance to that line, and each further one at EDGE_APPROACH_STEP_RATIO
# of the distance of the one before, down to about half a percent. A convex side meets the other side before the line.
# Near the middle of a circular top, the places that are in plastic and thin enough span a factor of only about 1.4 in
# distance, so the step is small.
EDGE_APPROACH_RATIO = 0.9
EDGE_APPROACH_STEP_RATIO = 0.8
TAPER_PLACE_COUNT = 24
# At one of those places, a taper is thinner than this part of its thickness at the measured point. Flat sides are
# thinner than that everywhere past a quarter of the distance to the line, but a concave side thins later.
MAX_TAPER_THICKNESS_RATIO = 0.75
# A rounded or chamfered tip of a rib is thin too, but its sides are further from parallel than this. A circular top
# needs more than MAX_ANGLE_FROM_PARALLEL, because it gets steeper towards its edge. Where it is three quarters of its
# full height, it has half the slope of its edge.
MAX_TAPER_ANGLE_FROM_PARALLEL = 2 * MAX_ANGLE_FROM_PARALLEL


@dataclass(frozen=True)
class ThinWall:
    """A wall of a solid that is thinner than MAX_MEASURED_THICKNESS."""

    thickness: float
    position: tuple[float, float, float]
    """X, Y and Z of a point on one side of the wall."""


def find_thinnest_wall(solid: manifold3d.Manifold) -> ThinWall | None:
    """The thinnest wall of the solid. None when no wall is thinner than MAX_MEASURED_THICKNESS.

    A wall has nearly parallel sides. A wall whose sides are more than MAX_ANGLE_FROM_PARALLEL degrees from parallel is
    not measured, also when its thin end is flat. A tapered edge and a corner are not walls.
    """
    points, normals = sample_surface(solid)
    candidates = []
    starts = points - normals * RAY_DEPTH
    ends = points - normals * MAX_MEASURED_THICKNESS
    min_facing_cosine = np.cos(np.radians(MAX_ANGLE_FROM_PARALLEL))
    for index, (start, end) in enumerate(zip(starts, ends, strict=True)):
        ray_hits = solid.ray_cast(start, end)
        if ray_hits and np.dot(ray_hits[0].normal, normals[index]) <= -min_facing_cosine:
            # A hit's distance is the fraction of the ray before it.
            thickness = RAY_DEPTH + ray_hits[0].distance * (MAX_MEASURED_THICKNESS - RAY_DEPTH)
            if thickness < MAX_MEASURED_THICKNESS - THICKNESS_ROUNDING:
                candidates.append((thickness, index, np.array(ray_hits[0].normal)))

    for thickness, index, hit_normal in sorted(candidates, key=lambda candidate: candidate[:2]):
        if not is_taper(solid, points[index], normals[index], hit_normal, thickness):
            x, y, z = points[index].tolist()
            return ThinWall(thickness, (x, y, z))
    return None


def is_taper(
    solid: manifold3d.Manifold,
    point: NDArray[np.float64],
    normal: NDArray[np.float64],
    far_normal: NDArray[np.float64],
    thickness: float,
) -> bool:
    """Whether a wall gets clearly thinner towards the line where the flat planes of its two sides would meet.

    `point` is on one side, with the outward `normal`. The other side lies `thickness` below the point and has the
    outward `far_normal`. The thickness is measured at a series of places, from near that line back towards the point,
    until one of them is thin enough. A place outside the solid does not count.
    """
    cosine = -np.dot(normal, far_normal)
    towards_line = far_normal + cosine * normal
    sine = np.linalg.norm(towards_line)
    if sine == 0:
        return False
    distance_to_line = thickness * cosine / sine
    for step in range(TAPER_PLACE_COUNT):
        approach = EDGE_APPROACH_RATIO * EDGE_APPROACH_STEP_RATIO**step
        expected_thickness = (1 - approach) * thickness  # For flat sides.
        middle = point - normal * expected_thickness / 2 + towards_line / sine * approach * distance_to_line
        if is_thin_place(solid, middle, normal, thickness):
            return True
    return False


def is_thin_place(
    solid: manifold3d.Manifold, middle: NDArray[np.float64], normal: NDArray[np.float64], thickness: float
) -> bool:
    """Whether `middle` is in plastic that is clearly thinner than `thickness` and has sides that are nearly parallel.

    The thickness is measured along `normal`. The sides are at most MAX_TAPER_ANGLE_FROM_PARALLEL degrees from parallel.
    """
    thickness_there = 0.0
    side_normals = []
    for direction in (normal, -normal):
        ray_hits = solid.ray_cast(middle, middle + direction * thickness)
        if not ray_hits or np.dot(ray_hits[0].normal, direction) <= 0:
            return False
        thickness_there += ray_hits[0].distance * thickness
        side_normals.append(ray_hits[0].normal)
    if thickness_there >= MAX_TAPER_THICKNESS_RATIO * thickness:
        return False
    return bool(np.dot(*side_normals) <= -np.cos(np.radians(MAX_TAPER_ANGLE_FROM_PARALLEL)))


def sample_surface(solid: manifold3d.Manifold) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Points (n, 3) on the solid's surface and their outward normals (n, 3).

    The points are centres of triangles, after the edges of the triangles are split to roughly SAMPLE_SPACING. There is
    one point for each cell of CELL_SIZE and each rough facing direction that the surface has there.
    """
    corners, normals = surface_triangles(solid.refine_to_length(SAMPLE_SPACING))
    points = corners.mean(axis=1)
    cells = np.column_stack([np.floor(points / CELL_SIZE), np.round(normals)])
    _, first = np.unique(cells, axis=0, return_index=True)
    return points[first], normals[first]
