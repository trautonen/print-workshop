"""Turns seam strokes into Bambu Studio's paint codes, and reads the painted pieces back from the codes.

The codes paint parts of a triangle without changing the mesh. A code is a tree of hexadecimal digits with its root
last. A digit is a painted or an unpainted triangle, or it marks a triangle split in four, whose codes stand before it.
"""

from collections.abc import Iterator, Sequence
from itertools import batched, pairwise

import numpy as np
from numpy.typing import NDArray

from workshop.model import SeamStroke

SEAM_ENFORCER = "4"  # Bambu Studio's paint code for a whole triangle marked "enforce seam".
UNPAINTED = "0"
SPLIT_IN_FOUR = "3"
SEAM_STRIP_WIDTH_PER_SIDE = 0.25
MAX_PIECE_RADIUS = 0.3


def find_seam_codes(
    vertices: NDArray[np.float64], triangles: NDArray[np.int64], strokes: Sequence[SeamStroke]
) -> list[str]:
    """The seam paint code of each triangle, empty for an unpainted one.

    Along a line, a triangle is split until the radius of each piece, from its centre to its furthest corner, is at
    most MAX_PIECE_RADIUS. A piece is painted when its centre is at most SEAM_STRIP_WIDTH_PER_SIDE from the line.
    Splitting stops sooner for a piece that lies whole within that distance of one segment, or that cannot be that near.
    """
    corners = vertices[triangles]  # Indexed by triangle, corner and axis.
    lowest, highest = corners.min(axis=1), corners.max(axis=1)
    is_whole = np.zeros(len(triangles), dtype=bool)
    is_near_any_line = np.zeros(len(triangles), dtype=bool)
    lines = []
    for stroke in strokes:
        if stroke.line is None:
            is_whole |= stroke.mask
            continue
        # A triangle whose bounding box is out of the strip's reach needs no distances to this line.
        is_near = stroke.mask & np.all(
            (lowest <= stroke.line.max(axis=0) + SEAM_STRIP_WIDTH_PER_SIDE)
            & (highest >= stroke.line.min(axis=0) - SEAM_STRIP_WIDTH_PER_SIDE),
            axis=1,
        )
        is_near_any_line |= is_near
        lines.append((stroke.line, is_near))

    codes = [SEAM_ENFORCER if whole else "" for whole in is_whole]
    nearby_triangles = np.flatnonzero(is_near_any_line & ~is_whole)
    for triangle, code in zip(nearby_triangles, strip_codes(corners, nearby_triangles, lines), strict=True):
        if code != UNPAINTED:
            codes[triangle] = code
    return codes


def painted_pieces(
    vertices: NDArray[np.float64], triangles: NDArray[np.int64], codes: Sequence[str]
) -> NDArray[np.float64]:
    """The corners (n, 3, 3) of each painted piece of the triangles, from the seam paint code of each triangle."""
    painted: list[NDArray[np.float64]] = []

    def read(digits: Iterator[str], piece: NDArray[np.float64]) -> None:
        digit = next(digits)
        if digit == SEAM_ENFORCER:
            painted.append(piece)
        elif digit == SPLIT_IN_FOUR:
            # A code has its root last, so reading it backwards gives the last of the four pieces first.
            for child in split_in_four(piece[None])[::-1]:
                read(digits, child)

    for corners, code in zip(vertices[triangles], codes, strict=True):
        if code:
            read(reversed(code), corners)
    return np.array(painted).reshape(-1, 3, 3)


def strip_codes(
    corners: NDArray[np.float64],
    nearby_triangles: NDArray[np.int64],
    lines: Sequence[tuple[NDArray[np.float64], NDArray[np.bool_]]],
) -> list[str]:
    """The paint code of each of the `nearby_triangles`, which are indices into `corners`.

    Each line comes with a mask over `corners` of the triangles that it may paint.
    """
    pieces = corners[nearby_triangles]
    # The triangle that each piece is part of.
    owners = nearby_triangles
    # For each level of splitting, which pieces are painted and which are split into the pieces of the next level.
    levels: list[tuple[NDArray[np.bool_], NDArray[np.bool_]]] = []
    while len(pieces):
        centres = pieces.mean(axis=1)
        is_small = np.linalg.norm(pieces - centres[:, None], axis=2).max(axis=1) <= MAX_PIECE_RADIUS
        is_painted = np.zeros(len(pieces), dtype=bool)
        may_reach = np.zeros(len(pieces), dtype=bool)
        for line, may_paint in lines:
            of_line = may_paint[owners]
            is_centre_near, is_inside, line_may_reach = strip_overlaps(pieces[of_line], centres[of_line], line)
            is_painted[of_line] |= is_inside | (is_small[of_line] & is_centre_near)
            may_reach[of_line] |= line_may_reach
        is_split = ~is_small & ~is_painted & may_reach
        levels.append((is_painted, is_split))
        pieces = split_in_four(pieces[is_split])
        owners = np.repeat(owners[is_split], 4)

    codes: list[str] = []
    for is_painted, is_split in reversed(levels):
        child_codes = codes
        codes = [SEAM_ENFORCER if painted else UNPAINTED for painted in is_painted]
        for piece, children in zip(np.flatnonzero(is_split), batched(child_codes, 4, strict=True), strict=True):
            codes[piece] = joined_code(children)
    return codes


def strip_overlaps(
    pieces: NDArray[np.float64], centres: NDArray[np.float64], line: NDArray[np.float64]
) -> tuple[NDArray[np.bool_], NDArray[np.bool_], NDArray[np.bool_]]:
    """How each triangle (n, 3, 3) with its centre (n, 3) lies on the strip along the polyline (k, 3).

    The three answers are whether the centre is in the strip, whether the whole triangle is and whether any of it may
    be. A triangle in the strip can be reported as only reaching it, and one out of reach as reaching it.
    """
    is_centre_near = np.zeros(len(pieces), dtype=bool)
    is_inside = np.zeros(len(pieces), dtype=bool)
    may_reach = np.zeros(len(pieces), dtype=bool)
    for start, end in pairwise(line):
        offsets = segment_offsets(centres, start, end)
        distances = np.linalg.norm(offsets, axis=1)
        is_centre_near |= distances <= SEAM_STRIP_WIDTH_PER_SIDE
        # Segment by segment: the area near one segment is convex, so it holds a triangle whose corners it holds. The
        # area near a bent line is not.
        corner_distances = np.linalg.norm(segment_offsets(pieces, start, end), axis=2)
        is_inside |= np.all(corner_distances <= SEAM_STRIP_WIDTH_PER_SIDE, axis=1)
        # Seen towards the centre, no point of the segment is further than the one nearest to the centre. Each product
        # is how far a corner is past that point, times the distance of the centre.
        products = np.sum((pieces - centres[:, None] + offsets[:, None]) * offsets[:, None], axis=2)
        may_reach |= ~np.all(products > SEAM_STRIP_WIDTH_PER_SIDE * distances[:, None], axis=1)
    return is_centre_near, is_inside, may_reach


def segment_offsets(
    points: NDArray[np.float64], start: NDArray[np.float64], end: NDArray[np.float64]
) -> NDArray[np.float64]:
    """The vector to each point (..., 3) from the point of the segment nearest to it."""
    along = end - start
    # A segment of no length is its start point.
    fractions = np.clip((points - start) @ along / max(along @ along, np.finfo(float).tiny), 0.0, 1.0)
    return points - start - fractions[..., None] * along


def split_in_four(pieces: NDArray[np.float64]) -> NDArray[np.float64]:
    """The four triangles of each triangle (n, 3, 3), one after another, in the order of Bambu Studio's codes."""
    a, b, c = pieces[:, 0], pieces[:, 1], pieces[:, 2]
    ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
    children = [(a, ab, ca), (ab, b, bc), (bc, c, ca), (ab, bc, ca)]
    return np.stack([np.stack(child, axis=1) for child in children], axis=1).reshape(-1, 3, 3)


def joined_code(children: Sequence[str]) -> str:
    """The code of a triangle from the codes of its four pieces."""
    first = children[0]
    if len(first) == 1 and all(child == first for child in children):
        return first
    return "".join(children) + SPLIT_IN_FOUR
