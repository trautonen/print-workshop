"""Where the seam of a box is painted."""

import math

import numpy as np
from numpy.typing import NDArray

from .parameters import SEAM_REACH, SEAM_STRIP


def seam_mask(
    vertices: NDArray[np.float64], triangles: NDArray[np.int64], *, width: float, length: float
) -> NDArray[np.bool_]:
    """Triangles to paint as seam enforcers on a box centred on the origin.

    The outside is painted down its back-left corner and the inside down its back-right corner, so the two seams do
    not stack in one corner. Every rounded corner of a box, outside or inside, has its centre on the corner's 45 degree
    diagonal, so a strip SEAM_STRIP wide along that diagonal marks the corner at every height.
    """
    corners = vertices[triangles]  # (n, 3, 3)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals_xy = normals[:, :2] / np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]

    def strip(corner_x: int, facing: int) -> NDArray[np.bool_]:
        """corner_x is -1 for the back-left corner, +1 for the back-right; facing +1 paints outward faces, -1 inward."""
        diagonal = np.array([corner_x, 1.0]) / math.sqrt(2)  # from the box centre towards the corner
        offset = (corners[:, :, 0] * corner_x - corners[:, :, 1] - (width - length) / 2) / math.sqrt(2)
        touches = (abs(offset) <= SEAM_STRIP).any(axis=1) | ((offset.min(axis=1) < 0) & (offset.max(axis=1) > 0))
        near_corner = (
            (corners[:, :, 0] * corner_x > width / 2 - SEAM_REACH) & (corners[:, :, 1] > length / 2 - SEAM_REACH)
        ).all(axis=1)
        faces_right_way = facing * (normals_xy @ diagonal) > 0.1
        return touches & near_corner & faces_right_way

    return strip(-1, 1) | strip(1, -1)
