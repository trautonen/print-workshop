"""Where the seam of a box is painted.

The painter works on the mesh of a box that is centred on the origin in X and Y, with its back at positive Y.
"""

import math

import numpy as np
from numpy.typing import NDArray

from workshop.model import SeamStroke

from .parameters import SEAM_STRIP_LENGTH, SEAM_STRIP_WIDTH_PER_SIDE


def seam_strokes(
    vertices: NDArray[np.float64], triangles: NDArray[np.int64], *, width: float, length: float
) -> list[SeamStroke]:
    """The stroke that paints whole triangles as seam enforcers on a box centred on the origin.

    The outside is painted down its back left corner and the inside down its back right corner, so the two seams do
    not stack in one corner.
    """
    corners = vertices[triangles]  # Indexed by triangle, corner and axis.
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    directions = normals[:, :2] / np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    back_left, back_right = np.array([-1.0, 1.0]), np.array([1.0, 1.0])
    outside = is_at_corner(corners, back_left, width, length) & faces_towards(directions, back_left)
    inside = is_at_corner(corners, back_right, width, length) & faces_towards(directions, -back_right)
    return [SeamStroke(outside | inside)]


def is_at_corner(
    corners: NDArray[np.float64], side: NDArray[np.float64], width: float, length: float
) -> NDArray[np.bool_]:
    """Whether each triangle touches the strip along the 45 degree diagonal of the box corner on this side.

    Every rounded corner of a box, outside or inside, has its centre on that diagonal, so the strip marks the corner at
    every height.
    """
    from_corner = corners[:, :, :2] * side - np.array([width, length]) / 2
    from_diagonal = (from_corner[:, :, 0] - from_corner[:, :, 1]) / math.sqrt(2)
    touches_strip = (abs(from_diagonal) <= SEAM_STRIP_WIDTH_PER_SIDE).any(axis=1)
    crosses_strip = (from_diagonal.min(axis=1) < 0) & (from_diagonal.max(axis=1) > 0)
    is_near = (from_corner > -SEAM_STRIP_LENGTH).all(axis=(1, 2))
    return (touches_strip | crosses_strip) & is_near


def faces_towards(directions: NDArray[np.float64], side: NDArray[np.float64]) -> NDArray[np.bool_]:
    """Whether the horizontal part of each triangle's normal points towards the box corner on this side."""
    return directions @ (side / math.sqrt(2)) > 0.1
