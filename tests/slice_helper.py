"""The helpers that build hand-written extrusions for the slice tests."""

import numpy as np

from workshop.slice.layer import Extrusion, LineKind


def line(kind: LineKind, *points: tuple[float, float], continues: bool = False) -> Extrusion:
    return Extrusion(kind, 0.4, np.array(points, dtype=float), continues)


def square(left: float, front: float, size: float, kind: LineKind = LineKind.OUTER_WALL) -> Extrusion:
    """A wall loop that starts at its front left corner."""
    right, back = left + size, front + size
    return line(kind, (left, front), (right, front), (right, back), (left, back), (left, front))
