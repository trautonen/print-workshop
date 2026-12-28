"""Baseplate tiles.

The origin is the front left corner of the whole plate, on its underside. X is its width, Y its length and Z
points up.
"""

import math
from dataclasses import dataclass
from functools import cache

from build123d import Align, Box, Cylinder, Polygon, Pos, Rectangle, Rot, Sketch, extrude, offset
from build123d.topology import Shape

from workshop.error import WorkshopError
from workshop.printer import Printer

from .cell import Baseplate, Cell, Grid
from .config import Floor, Magnets
from .parameters import (
    BASE_HEIGHT,
    CELL_SIZE,
    CUT_OVERSHOOT,
    DOVETAIL_CLEARANCE_PER_SIDE,
    DOVETAIL_HEAD_DEPTH,
    DOVETAIL_HEAD_WIDTH,
    DOVETAIL_HEIGHT,
    DOVETAIL_NECK_DEPTH,
    DOVETAIL_NECK_WIDTH,
    DOVETAIL_ROOT_DEPTH,
    DOVETAIL_SLOT_HEIGHT,
    MAGNET_HOLE_DEPTH,
    MAGNET_HOLE_DIAMETER,
    MAGNET_PAD_SIZE,
    MIN_FLOOR_THICKNESS_ABOVE_SLOT,
    OPENING_FROM_CELL_EDGE,
    PIN_CLEARANCE_PER_SIDE,
    PIN_HEIGHT,
    PIN_REACH,
    PIN_ROOT_DEPTH,
    PIN_SLOT_EXTRA_DEPTH,
    PIN_SLOT_HEIGHT,
    PIN_TIP_CHAMFER,
    PIN_WIDTH,
    PRINTER_MARGIN_PER_SIDE,
    SOCKET_CORNER_RADIUS,
    SOCKET_DEPTH,
    SOCKET_PROFILE,
    TILE_SEAM_CLEARANCE_PER_SIDE,
)
from .profile import as_sketch, profile_stack, rounded_slab

RIGHT = Rot(0, 0, 0)  # Directions in which a connector points.
BACK = Rot(0, 0, 90)


@dataclass(frozen=True)
class Tile:
    """The columns and rows of the plate that one tile covers."""

    grid: Grid
    """The grid of the whole baseplate, not only the cells of this tile."""
    columns: range
    rows: range

    @property
    def has_tile_on_left(self) -> bool:
        return self.columns.start > 0

    @property
    def has_tile_on_right(self) -> bool:
        return self.columns.stop < len(self.grid.column_widths)

    @property
    def has_tile_in_front(self) -> bool:
        return self.rows.start > 0

    @property
    def has_tile_behind(self) -> bool:
        return self.rows.stop < len(self.grid.row_lengths)


def check_baseplate(baseplate: Baseplate) -> None:
    """Stops with a message when the base is too low for a dovetail slot or the floor above the slots is too thin.

    A shallow baseplate has neither dovetail slots nor a floor, so it always passes.
    """
    if baseplate.floor == Floor.OPEN:
        return
    if DOVETAIL_HEIGHT <= 0:
        raise WorkshopError(
            f"baseplate: a BASE_HEIGHT of {BASE_HEIGHT:g} mm is too low for a dovetail slot, its top gap and "
            f"{MIN_FLOOR_THICKNESS_ABOVE_SLOT:g} mm of floor above it. Raise BASE_HEIGHT in parameters.py"
        )
    if baseplate.base_height - MIN_FLOOR_THICKNESS_ABOVE_SLOT < DOVETAIL_SLOT_HEIGHT:
        raise WorkshopError(
            f"baseplate: the {baseplate.base_height:g} mm socket floor leaves less than "
            f"{MIN_FLOOR_THICKNESS_ABOVE_SLOT:g} mm above the {DOVETAIL_SLOT_HEIGHT:g} mm dovetail slots. "
            "Raise MAGNET_FLOOR_THICKNESS in parameters.py"
        )


def plate_tiles(grid: Grid, printer: Printer) -> list[Tile]:
    """The fewest tiles that fit the nozzle that reaches the largest area."""
    nozzle = max(printer.nozzles, key=lambda nozzle: nozzle.reach_width * nozzle.reach_length)
    column_groups = split_evenly(grid.column_widths, nozzle.reach_width - 2 * PRINTER_MARGIN_PER_SIDE)
    row_groups = split_evenly(grid.row_lengths, nozzle.reach_length - 2 * PRINTER_MARGIN_PER_SIDE)
    return [Tile(grid, columns, rows) for rows in row_groups for columns in column_groups]


def split_evenly(sizes: list[float], limit: float) -> list[range]:
    """The fewest groups of neighbours that each fit the limit, with the largest group as small as possible."""
    if max(sizes) > limit:
        advice = (
            "Use a smaller area or no widened side in that direction"
            if limit >= CELL_SIZE
            else "Choose a larger printer with --printer or in settings.local.toml"
        )
        raise WorkshopError(
            f"baseplate: a cell of {max(sizes):g} mm does not fit the printer, "
            f"which has room for {limit:g} mm. {advice}"
        )

    # The cache holds each remainder for these sizes and this limit. Without it the time grows exponentially.
    @cache
    def split_into(count: int, start: int) -> list[range] | None:
        """The sizes from `start` on in `count` groups, or None when they do not fit."""
        if count == 1:
            return [range(start, len(sizes))] if sum(sizes[start:]) <= limit else None
        best, smallest = None, math.inf
        for end in range(start + 1, len(sizes)):
            if sum(sizes[start:end]) > limit:
                break
            rest = split_into(count - 1, end)
            if rest is None:
                continue
            groups = [range(start, end), *rest]
            largest = max(sum(sizes[index] for index in group) for group in groups)
            if largest < smallest:
                best, smallest = groups, largest
        return best

    splits = (split_into(count, 0) for count in range(1, len(sizes) + 1))
    return next(split for split in splits if split is not None)


def build_tile(baseplate: Baseplate, tile: Tile) -> Shape:
    """The tile where it lies in the plate, with a socket per cell.

    Where another tile meets it, it has connectors on the right and back and slots on the left and front. The
    connectors are dovetails, or guidance pins on a shallow tile, which has no floor.
    """
    has_magnets = baseplate.magnets != Magnets.NONE
    base_height = baseplate.base_height
    body = tile_slab(tile, base_height + SOCKET_DEPTH)
    cells = [tile.grid.cell(column, row) for column in tile.columns for row in tile.rows]
    if baseplate.floor == Floor.OPEN:
        frame = body - [cell_socket(cell, base_height, is_open_below=True) for cell in cells]
        pin = extrude(pin_outline(PIN_ROOT_DEPTH), PIN_HEIGHT)
        slot_outline = pin_outline(CUT_OVERSHOOT, PIN_CLEARANCE_PER_SIDE, PIN_SLOT_EXTRA_DEPTH)
        slot = Pos(0, 0, -CUT_OVERSHOOT) * extrude(slot_outline, PIN_SLOT_HEIGHT + CUT_OVERSHOOT)
        return frame + connectors(tile, pin) - connector_slots(tile, slot)
    for cell in cells:
        body = body - cell_socket(cell, base_height) - cell_opening(cell, base_height, has_magnets=has_magnets)
        if has_magnets:
            # Every cell gets all four, so a box's corner magnets find one wherever it stands.
            body = body - magnet_holes(cell, base_height)
    dovetail = extrude(dovetail_outline(), DOVETAIL_HEIGHT)
    slot_outline = dovetail_outline(DOVETAIL_CLEARANCE_PER_SIDE)
    dovetail_slot = Pos(0, 0, -CUT_OVERSHOOT) * extrude(slot_outline, DOVETAIL_SLOT_HEIGHT + CUT_OVERSHOOT)
    return body + connectors(tile, dovetail) - connector_slots(tile, dovetail_slot)


def tile_slab(tile: Tile, height: float) -> Shape:
    """The tile's share of the plate, so only the plate's own corners are round.

    Where another tile meets it, the share stops short of the grid line.
    """
    grid = tile.grid
    plate = Pos(grid.width / 2, grid.length / 2) * rounded_slab(
        grid.width, grid.length, SOCKET_CORNER_RADIUS, 0, height
    )
    left_x, right_x = grid.column_edges[tile.columns.start], grid.column_edges[tile.columns.stop]
    front_y, back_y = grid.row_edges[tile.rows.start], grid.row_edges[tile.rows.stop]
    if tile.has_tile_on_left:
        left_x += TILE_SEAM_CLEARANCE_PER_SIDE
    if tile.has_tile_on_right:
        right_x -= TILE_SEAM_CLEARANCE_PER_SIDE
    if tile.has_tile_in_front:
        front_y += TILE_SEAM_CLEARANCE_PER_SIDE
    if tile.has_tile_behind:
        back_y -= TILE_SEAM_CLEARANCE_PER_SIDE
    share = Box(right_x - left_x, back_y - front_y, height, align=Align.MIN)
    return (Pos(left_x, front_y) * share) & plate


def cell_socket(cell: Cell, base_height: float, *, is_open_below: bool = False) -> Shape:
    """The space for a box's foot. With `is_open_below`, it also goes straight down through the underside."""
    profile = SOCKET_PROFILE
    if is_open_below:
        profile = [(-CUT_OVERSHOOT, SOCKET_PROFILE[0][1]), *SOCKET_PROFILE]
    # The profile passes the top of the tile by RIDGE_CUT_DEPTH, so it also cuts the land on the ridges.
    socket = profile_stack(cell.width, cell.length, SOCKET_CORNER_RADIUS, profile, base_height)
    return Pos(cell.centre_x, cell.centre_y) * socket


def cell_opening(cell: Cell, base_height: float, *, has_magnets: bool) -> Shape:
    """The hole in the middle of a cell, which saves filament. It leaves a pad round each magnet."""
    outline: Sketch = Rectangle(cell.width - 2 * OPENING_FROM_CELL_EDGE, cell.length - 2 * OPENING_FROM_CELL_EDGE)
    if has_magnets:
        pad_x, pad_y = (cell.width - MAGNET_PAD_SIZE) / 2, (cell.length - MAGNET_PAD_SIZE) / 2
        pad = Rectangle(MAGNET_PAD_SIZE, MAGNET_PAD_SIZE)
        outline = as_sketch(outline - [Pos(x, y) * pad for x in (-pad_x, pad_x) for y in (-pad_y, pad_y)])
    opening = extrude(outline, base_height + 2 * CUT_OVERSHOOT)
    return Pos(cell.centre_x, cell.centre_y, -CUT_OVERSHOOT) * opening


def magnet_holes(cell: Cell, base_height: float) -> list[Shape]:
    """The four magnet holes of one cell, which open upwards at `base_height`."""
    hole = Cylinder(MAGNET_HOLE_DIAMETER / 2, MAGNET_HOLE_DEPTH, align=(Align.CENTER, Align.CENTER, Align.MAX))
    return [Pos(x, y, base_height) * hole for x, y in cell.magnet_centres]


def connectors(tile: Tile, connector: Shape) -> list[Shape]:
    """Copies of `connector` on the right and back, which reach into the next tiles."""
    shapes = []
    if tile.has_tile_on_right:
        shapes += connector_row(tile, tile.columns.stop, RIGHT, connector)
    if tile.has_tile_behind:
        shapes += connector_row(tile, tile.rows.stop, BACK, connector)
    return shapes


def connector_slots(tile: Tile, slot: Shape) -> list[Shape]:
    """Copies of `slot` on the left and front, for the connectors of the tiles before this one."""
    shapes = []
    if tile.has_tile_on_left:
        shapes += connector_row(tile, tile.columns.start, RIGHT, slot)
    if tile.has_tile_in_front:
        shapes += connector_row(tile, tile.rows.start, BACK, slot)
    return shapes


def connector_row(tile: Tile, edge: int, direction: Rot, connector: Shape) -> list[Shape]:
    """One connector per cell along the edge between two columns or rows.

    `connector` is given pointing right from an edge at x = 0.
    """
    turned = direction * connector
    if direction is RIGHT:
        x = tile.grid.column_edges[edge]
        return [Pos(x, tile.grid.cell(tile.columns.start, row).centre_y) * turned for row in tile.rows]
    y = tile.grid.row_edges[edge]
    return [Pos(tile.grid.cell(column, tile.rows.start).centre_x, y) * turned for column in tile.columns]


def dovetail_outline(clearance_per_side: float = 0.0) -> Sketch:
    """A dovetail that points right, from an edge at x = 0."""
    head_x = DOVETAIL_NECK_DEPTH
    tip_x = DOVETAIL_NECK_DEPTH + DOVETAIL_HEAD_DEPTH
    neck_y, head_y = DOVETAIL_NECK_WIDTH / 2, DOVETAIL_HEAD_WIDTH / 2
    outline = Polygon(
        (-DOVETAIL_ROOT_DEPTH, -neck_y),
        (head_x, -neck_y),
        (head_x, -head_y),
        (tip_x, -head_y),
        (tip_x, head_y),
        (head_x, head_y),
        (head_x, neck_y),
        (-DOVETAIL_ROOT_DEPTH, neck_y),
    )
    return as_sketch(offset(outline, clearance_per_side)) if clearance_per_side else outline


def pin_outline(root_depth: float, clearance_per_side: float = 0.0, extra_depth: float = 0.0) -> Sketch:
    """A guidance pin that points right, from an edge at x = 0.

    It starts `root_depth` to the left of the edge. For its slot, it is wider by the clearance on each side and reaches
    further by the extra depth.
    """
    half_width = PIN_WIDTH / 2 + clearance_per_side
    tip_x = PIN_REACH + extra_depth
    return Polygon(
        (-root_depth, -half_width),
        (tip_x - PIN_TIP_CHAMFER, -half_width),
        (tip_x, -half_width + PIN_TIP_CHAMFER),
        (tip_x, half_width - PIN_TIP_CHAMFER),
        (tip_x - PIN_TIP_CHAMFER, half_width),
        (-root_depth, half_width),
    )
