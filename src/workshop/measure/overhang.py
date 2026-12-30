"""Finds the largest overhang from one layer of a solid to the next."""

from dataclasses import dataclass

import manifold3d
import numpy as np
from numpy.typing import NDArray
from scipy.spatial import KDTree

from workshop.measure.solid import surface_triangles
from workshop.mesh import TOLERANCE
from workshop.model import DEFAULT_LAYER_HEIGHT

SECTION_SHIFT = 0.00001  # Upwards, so that a section plane never lies exactly in a flat face.
OUTLINE_SPACING = 0.1
LOWER_SPACING = 0.05
# The distance to the nearest sample of an outline is at most this much more than the distance to the outline.
SAMPLING_ERROR = LOWER_SPACING / 2
# Half of the last printed digit. Without it, every point of a ring that reaches equally far would be measured.
REACH_RESOLUTION = 0.005
LINE_DEPTH = 0.00001  # From a free edge into the new plastic.
CROSSING_TOLERANCE = 0.01


@dataclass(frozen=True)
class Overhang:
    """Plastic of one layer that reaches out from the layer below."""

    reach: float
    """Distance in mm from the layer below."""
    position: tuple[float, float, float]
    """X and Y of the point that reaches furthest, and Z of the middle of its layer."""


def find_largest_overhang(
    solid: manifold3d.Manifold,
    layer_height: float = DEFAULT_LAYER_HEIGHT,
    first_layer_height: float | None = None,
) -> Overhang | None:
    """The largest overhang of a solid that stands on z = 0. None when no layer reaches out further than SAMPLING_ERROR.

    The section of each layer is taken in the middle of the layer's height, as Bambu Studio does in
    PrintObjectSlice.cpp. New plastic on a straight line that reaches the layer below at both ends is a bridge, not an
    overhang. So a roof round a hole counts as a bridge only when such a line along the edge of the hole reaches the
    layer below at both ends, as in a counterbore. Otherwise the edge of the hole is an overhang, as in the roof of a
    slot that is open at one side. A layer above an empty layer is skipped, because there is nothing to measure its
    reach from. The first layer is `first_layer_height` high, or `layer_height` when that is None, and every later layer
    is `layer_height` high. An incomplete last layer is left out.
    """
    top_z = solid.bounding_box()[5]
    if first_layer_height is None:
        first_layer_height = layer_height
    # Exactly 0 for equal heights, so that rounding cannot pick another of several points that reach equally far.
    first_layer_extra_height = first_layer_height - layer_height
    # A first layer higher than the solid gives no layers. The limit comes before int, which fails on -inf.
    count = int(max((top_z - first_layer_extra_height + TOLERANCE) / layer_height, 0))
    layer_centres_z = (np.arange(count, dtype=np.float64) + 0.5) * layer_height + first_layer_extra_height
    layer_centres_z[:1] = first_layer_height / 2
    section_z = layer_centres_z + SECTION_SHIFT
    largest = None
    for layer in find_layers_with_new_plastic(solid, section_z).tolist():
        lower = solid.slice(float(section_z[layer - 1]))
        # Simplifying removes tiny edges, whose directions say nothing about the direction of a bridge.
        new_plastic = (solid.slice(float(section_z[layer])) - lower).simplify(TOLERANCE)
        if new_plastic.is_empty() or lower.is_empty():
            continue
        lower_edges, new_edges = outline_edges(lower), outline_edges(new_plastic)
        points, edge_indices = sample_edges(new_edges, OUTLINE_SPACING)
        lower_points, _ = sample_edges(lower_edges, LOWER_SPACING)
        distances, _ = KDTree(lower_points).query(points)
        for candidate in np.argsort(-distances, kind="stable"):
            best = SAMPLING_ERROR if largest is None else largest.reach + REACH_RESOLUTION
            if distances[candidate] <= best:
                break
            point = points[candidate]
            reach = distance_to_edges(point, lower_edges)
            free_edge = new_edges[edge_indices[candidate]]
            if reach > best and not is_on_bridge(point, free_edge, lower_edges, new_edges, layer_height):
                x, y = point.tolist()
                largest = Overhang(reach, (x, y, float(layer_centres_z[layer])))
    return largest


def find_layers_with_new_plastic(solid: manifold3d.Manifold, section_z: NDArray[np.float64]) -> NDArray[np.int64]:
    """The layers, without the first, that can have plastic where the layer below has none.

    `section_z` holds the heights of the layers' section planes, in rising order. Such plastic has a downward face
    between the planes of the two layers that is not vertical.
    """
    corners, normals = surface_triangles(solid)
    z = corners[normals[:, 2] < -1e-6, :, 2]
    first = np.searchsorted(section_z, z.min(axis=1))
    last = np.searchsorted(section_z, z.max(axis=1), side="right")
    changes = np.zeros(len(section_z) + 2)
    np.add.at(changes, first, 1)
    np.add.at(changes, last + 1, -1)
    layers = np.flatnonzero(np.cumsum(changes)[: len(section_z)] > 0)
    return layers[layers > 0]


def outline_edges(section: manifold3d.CrossSection) -> NDArray[np.float64]:
    """The edges (n, 2, 2) of the section's outline. The section lies to the left of each edge."""
    return np.concatenate(outline_polygon_edges(section))


def outline_polygon_edges(section: manifold3d.CrossSection) -> list[NDArray[np.float64]]:
    """The edges (n, 2, 2) of each closed polygon of the section's outline, in their order round the polygon.

    The section lies to the left of each edge.
    """
    return [np.stack([polygon, np.roll(polygon, -1, axis=0)], axis=1) for polygon in section.to_polygons()]


def sample_edges(edges: NDArray[np.float64], spacing: float) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Points (n, 2) at most `spacing` apart on the edges, and the index of the edge of each point.

    The outer points of an edge are TOLERANCE from its ends. An edge of at most twice TOLERANCE has one point, in its
    middle.
    """
    vectors = edges[:, 1] - edges[:, 0]
    lengths = np.linalg.norm(vectors, axis=1)
    insets = np.minimum(TOLERANCE, lengths / 2)
    spans = lengths - 2 * insets
    counts = np.ceil(spans / spacing).astype(np.int64) + 1
    indices = np.repeat(np.arange(len(edges)), counts)
    steps = np.arange(len(indices)) - np.repeat(np.cumsum(counts) - counts, counts)
    distances = insets[indices] + steps / np.maximum(counts - 1, 1)[indices] * spans[indices]
    return edges[indices, 0] + vectors[indices] * (distances / lengths[indices])[:, None], indices


def distance_to_edges(point: NDArray[np.float64], edges: NDArray[np.float64]) -> float:
    """The distance from the point to the nearest edge."""
    return float(np.linalg.norm(closest_point_on_edges(point, edges) - point))


def closest_point_on_edges(point: NDArray[np.float64], edges: NDArray[np.float64]) -> NDArray[np.float64]:
    """The point of the edges (n, 2, 2) that is closest to the point."""
    vectors = edges[:, 1] - edges[:, 0]
    fractions = np.clip(np.sum((point - edges[:, 0]) * vectors, axis=1) / np.sum(vectors**2, axis=1), 0, 1)
    closest = edges[:, 0] + vectors * fractions[:, None]
    return closest[np.linalg.norm(closest - point, axis=1).argmin()]


def is_on_bridge(
    point: NDArray[np.float64],
    free_edge: NDArray[np.float64],
    lower_edges: NDArray[np.float64],
    new_edges: NDArray[np.float64],
    layer_height: float,
) -> bool:
    """Whether a line through the new plastic, along its free edge at the point, is supported at both ends.

    One line runs just inside the free edge. A second one runs one layer height deeper, where the new plastic is that
    wide, so that a bridge also counts when it stands out past the sides of its supports.
    """
    direction = free_edge[1] - free_edge[0]
    direction /= np.linalg.norm(direction)
    inwards = np.array([-direction[1], direction[0]])
    start = point + LINE_DEPTH * inwards
    starts = [start]
    # A line beyond the new plastic runs through the layer below, which would make every narrow overhang a bridge.
    if crossing_distances(start, inwards, new_edges)[0] > layer_height:
        starts.append(start + layer_height * inwards)
    return any(is_supported_line(line_start, direction, lower_edges, new_edges) for line_start in starts)


def is_supported_line(
    start: NDArray[np.float64],
    direction: NDArray[np.float64],
    lower_edges: NDArray[np.float64],
    new_edges: NDArray[np.float64],
) -> bool:
    """Whether the line through `start` reaches the layer below in both directions before it leaves the new plastic."""
    to_lower = crossing_distances(start, direction, lower_edges)
    to_outline = crossing_distances(start, direction, new_edges)
    return all(
        np.isfinite(lower_distance) and lower_distance <= outline_distance + CROSSING_TOLERANCE
        for lower_distance, outline_distance in zip(to_lower, to_outline, strict=True)
    )


def crossing_distances(
    start: NDArray[np.float64], direction: NDArray[np.float64], edges: NDArray[np.float64]
) -> tuple[float, float]:
    """The distances from `start` to the nearest edge ahead and behind along the line. Infinite without an edge."""
    vectors = edges[:, 1] - edges[:, 0]
    offsets = edges[:, 0] - start
    denominators = direction[0] * vectors[:, 1] - direction[1] * vectors[:, 0]
    crosses = np.abs(denominators) > 1e-12  # A parallel edge does not cross the line.
    vectors, offsets, denominators = vectors[crosses], offsets[crosses], denominators[crosses]
    on_edge = (offsets[:, 0] * direction[1] - offsets[:, 1] * direction[0]) / denominators
    on_line = (offsets[:, 0] * vectors[:, 1] - offsets[:, 1] * vectors[:, 0]) / denominators
    on_line = on_line[(on_edge >= 0) & (on_edge <= 1)]
    return (
        float(np.min(on_line[on_line > 0], initial=np.inf)),
        float(np.min(-on_line[on_line < 0], initial=np.inf)),
    )
