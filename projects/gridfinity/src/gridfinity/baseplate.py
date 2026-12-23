"""Baseplate tiles.

The origin is the front left corner of the whole plate, on its underside. X is the drawer's width, Y its depth and
Z points up.
"""

import math
from typing import Literal

from build123d import Axis, Box, Cylinder, Part, Polygon, Pos, Rectangle, extrude, offset
from build123d.topology import Shape

from .cells import Base, edges_of, magnet_positions
from .config import Magnets
from .parameters import (
    BED_MARGIN,
    BED_SIZE,
    CONNECTOR_CLEARANCE_PER_SIDE,
    CONNECTOR_HEAD,
    CONNECTOR_HEIGHT_FEMALE,
    CONNECTOR_HEIGHT_MALE,
    CONNECTOR_NECK,
    MAGNET_DEPTH,
    MAGNET_DIAMETER,
    MAGNET_PAD,
    POCKET_PROFILE,
    POCKET_RADIUS,
    SKELETON_BAND,
)
from .profiles import as_sketch, profile_stack, rounded_slab


def plate_tiles(base: Base) -> list[tuple[list[int], list[int]]]:
    limit = BED_SIZE - 2 * BED_MARGIN
    column_groups = split_balanced(base.widths_x, limit)
    row_groups = split_balanced(base.widths_y, limit)
    return [(columns, rows) for rows in row_groups for columns in column_groups]


def split_balanced(widths: list[float], limit: float) -> list[list[int]]:
    """Contiguous groups of cells, each at most `limit` wide, with the widest group as narrow as possible."""
    for count in range(1, len(widths) + 1):
        best = best_split(widths, count, limit)
        if best is not None:
            return best
    raise ValueError(f"a single cell is wider than {limit} mm")


def best_split(widths: list[float], count: int, limit: float) -> list[list[int]] | None:
    if count == 1:
        return [list(range(len(widths)))] if sum(widths) <= limit else None
    best, best_widest = None, math.inf
    for cut in range(1, len(widths)):
        head = widths[:cut]
        if sum(head) > limit:
            break
        rest = best_split(widths[cut:], count - 1, limit)
        if rest is None:
            continue
        groups = [list(range(cut)), *([i + cut for i in group] for group in rest)]
        widest = max(sum(widths[i] for i in group) for group in groups)
        if widest < best_widest:
            best, best_widest = groups, widest
    return best


def build_tile(base: Base, columns: list[int], rows: list[int]) -> Shape:
    edges_x, edges_y = edges_of(base.widths_x), edges_of(base.widths_y)
    plate_w, plate_d = edges_x[-1], edges_y[-1]
    x0, x1 = edges_x[columns[0]], edges_x[columns[-1] + 1]
    y0, y1 = edges_y[rows[0]], edges_y[rows[-1] + 1]
    layer = base.layer_height
    top = layer + POCKET_PROFILE[-1][0]

    outline = Pos(plate_w / 2, plate_d / 2, 0) * rounded_slab(plate_w, plate_d, 0, 0, top, POCKET_RADIUS)
    tile: Shape = outline & (Pos((x0 + x1) / 2, (y0 + y1) / 2, top / 2) * Box(x1 - x0, y1 - y0, top))

    for i in columns:
        for j in rows:
            w, d = base.widths_x[i], base.widths_y[j]
            cx, cy = edges_x[i] + w / 2, edges_y[j] + d / 2
            pocket = profile_stack(w, d, POCKET_PROFILE, POCKET_RADIUS, layer)
            pocket = pocket + rounded_slab(w, d, 0, top, top + 1, POCKET_RADIUS)
            tile = tile - Pos(cx, cy, 0) * pocket
            tile = tile - Pos(cx, cy, 0) * skeleton_opening(w, d, layer, base.magnets != Magnets.NONE)
            if base.magnets != Magnets.NONE:
                # Every cell gets all four, so a box's corner magnets find one wherever it stands.
                for mx, my in magnet_positions(w, d, Magnets.ALL, cx, cy):
                    hole_center_z = layer - MAGNET_DEPTH / 2
                    tile = tile - Pos(mx, my, hole_center_z) * Cylinder(MAGNET_DIAMETER / 2, MAGNET_DEPTH)

    # Male dovetails point east and north into the neighbouring tile, sockets take the ones from west and south.
    for j in rows:
        y = edges_y[j] + base.widths_y[j] / 2
        if columns[-1] + 1 < len(base.widths_x):
            tile = tile + connector(x1, y, 0, 0, CONNECTOR_HEIGHT_MALE)
        if columns[0] > 0:
            tile = tile - connector(x0, y, 0, CONNECTOR_CLEARANCE_PER_SIDE, CONNECTOR_HEIGHT_FEMALE)
    for i in columns:
        x = edges_x[i] + base.widths_x[i] / 2
        if rows[-1] + 1 < len(base.widths_y):
            tile = tile + connector(x, y1, 90, 0, CONNECTOR_HEIGHT_MALE)
        if rows[0] > 0:
            tile = tile - connector(x, y0, 90, CONNECTOR_CLEARANCE_PER_SIDE, CONNECTOR_HEIGHT_FEMALE)
    return tile


def skeleton_opening(width: float, depth: float, layer: float, has_magnets: bool) -> Part:
    opening: Shape = Rectangle(width - 2 * SKELETON_BAND, depth - 2 * SKELETON_BAND)
    if has_magnets:
        for sx in (-1, 1):
            for sy in (-1, 1):
                corner = Pos(sx * (width / 2 - MAGNET_PAD / 2), sy * (depth / 2 - MAGNET_PAD / 2)) * Rectangle(
                    MAGNET_PAD, MAGNET_PAD
                )
                opening = opening - corner
    return Pos(0, 0, -0.5) * extrude(as_sketch(opening), layer + 1)


def connector(x: float, y: float, direction: Literal[0, 90], grow: float, height: float) -> Part:
    """Dovetail at (x, y) on a seam, pointing +X (direction 0) or +Y (direction 90) into the neighbouring tile."""
    shape = extrude(as_sketch(connector_outline(grow)), height)
    if direction == 90:
        shape = shape.rotate(Axis.Z, 90)
    return Pos(x, y, 0) * shape


def connector_outline(grow: float) -> Shape:
    neck_depth, neck_width = CONNECTOR_NECK
    head_depth, head_width = CONNECTOR_HEAD
    points = [
        (-0.5, -neck_width / 2),
        (neck_depth, -neck_width / 2),
        (neck_depth, -head_width / 2),
        (neck_depth + head_depth, -head_width / 2),
        (neck_depth + head_depth, head_width / 2),
        (neck_depth, head_width / 2),
        (neck_depth, neck_width / 2),
        (-0.5, neck_width / 2),
    ]
    outline = Polygon(*points, align=None)
    return offset(outline, grow) if grow else outline
