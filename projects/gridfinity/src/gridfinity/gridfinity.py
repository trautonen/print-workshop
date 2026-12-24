"""Gridfinity baseplates of any size, and boxes that fit them.

The config has a [base] table and any number of [[box]] tables.
The plate fills the area with standard 42 mm cells and widens the last
column and row (on the sides named in edge_sides) by the leftover space.
A box with `edge = "x" | "y" | "both"` includes those widened cells.
A box with inlaid text has the box and its text as two bodies, so the text can get the second colour in the slicer.

A box with a label gets a shelf under its back lip. With label_style = "inlay"
(the default) the text is inlaid in the shelf top. With label_style = "insert"
the shelf has a pocket for a separately printed label.

Box walls are 1.2 mm (three 0.4 mm lines). `wall = 0.8` in a [[box]] gives two-line walls for light use.

`filament = "pla" | "petg"` in [base] or a [[box]] (default "pla") names the box's filament. The fits are set for
PLA: a petg box is enlarged in X and Y by PETG's extra shrinkage. A box's `label_filament` (default: the box's
filament) does the same for its label insert. The filament is in the file, object and part names, e.g.
box_1_petg.3mf with the parts "box (PETG)" and "text (PETG)".
"""

import math
import re
from dataclasses import dataclass

import numpy as np
from build123d import (
    Align,
    Axis,
    Box,
    Circle,
    Cylinder,
    Ellipse,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    RectangleRounded,
    Text,
    extrude,
    fillet,
    loft,
    offset,
)

from workshop.errors import WorkshopError

# Gridfinity dimensions, from Gridfinity Rebuilt src/core/standard.scad.
GRID = 42.0
CELL_GAP = 0.5  # a box foot is 0.5 mm smaller than its cell
BOX_RADIUS = 3.75
POCKET_RADIUS = 4.0
HEIGHT_UNIT = 7.0
FOOT_PROFILE = [(0.0, 2.95), (0.8, 2.15), (2.6, 2.15), (4.75, 0.0)]  # (z, inset from the foot's top outline)
# (z above the pocket bottom, inset from the cell). The straight 0.35 mm at the bottom leaves 0.25 mm under
# a box's 4.75 mm feet, so a box rests on the 45 degree faces, not on the floor.
POCKET_PROFILE = [(0.0, 2.85), (0.35, 2.85), (1.05, 2.15), (2.85, 2.15), (5.0, 0.0)]

# Box construction choices for PETG on a 0.4 mm nozzle.
WALL = 1.2  # default, a box can set `wall`
FLOOR_TOP = 6.0
FLOOR_FILLET = 3.5
WALL_RANGE = (0.8, 2.0)
FILAMENT = "pla"  # default
# Percent a part shrinks in X and Y more than PLA, which the clearances are set for. PETG: 0.8 is a published
# starting value, to be replaced by a measured print.
FILAMENT_SHRINK = {"pla": 0.0, "petg": 0.8}


def filament_scale(filament):
    """X and Y scale that makes a part of this filament print at the size of the model."""
    return 1 + FILAMENT_SHRINK[filament] / 100


def filament_tag(filament):
    return f"({filament.upper()})"


def scale_note(filament):
    shrink = FILAMENT_SHRINK[filament]
    return f", exported {shrink:g} % larger in X and Y for {filament.upper()} shrinkage" if shrink else ""


def cavity_corner_radius(wall):
    """Inside corners from the floor up to the lip. The floor fillet runs round a corner only when the corner is
    rounder than the fillet: at equal radii the floor's corner shrinks to a point, which meshes with open edges."""
    return max(BOX_RADIUS - wall, FLOOR_FILLET + 0.25)


SHELF_DEPTH = (
    12.0  # default, from the inner face of a 1.2 mm wall, so a thinner wall leaves the shelf and label as they are
)
SHELF_FRONT_FACE = 1.6
SHELF_UNDERSIDE_ANGLE = 45.0  # from horizontal
SHELF_TOP_BELOW_RIM = 1.2
TEXT_DEPTH = 0.6
TEXT_HEIGHT = 5.0  # default cap height; 5 mm Arial Bold strokes are 0.96 to 1.01 mm wide
TEXT_SIDE_MARGIN = 2.0
LABEL_TEXT_SIDE_MARGIN = 0.5  # from the ends of a label insert, which stand clear of the box walls
LABEL_TEXT_FRONT_GAP = 1.4  # from the front edge of a label insert to its letters
TEXT_MARGIN = 1.0  # above the capitals and below the descenders
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
ARIAL_CAP_HEIGHT = 0.716  # of the font size
# Symbols written as {name} in a label, drawn as seen from above, centred on the capitals.
SYMBOL_SCALE = 1.15  # symbol height over the text height
SYMBOL_GAP = 0.2  # between a symbol and the text next to it, over the text height
# Printed label insert (label_style = "insert"): the label drops straight into a pocket that ends at the lip edge,
# and ribs on the pocket's front and back walls click into a groove round the label. The label prints face down, so
# the lip under its groove is printed last: it is two layers thick, and the rib stands two layers above the floor.
# The label fills the finger notch in the front wall and is lifted out by that block.
LABEL_THICKNESS = 1.2
LINE_WIDTH = 0.4  # nozzle; the label's length and depth are whole lines
LABEL_CLEARANCE = 0.12  # round the label
NOTCH_CLEARANCE = 0.18  # between the notch filler and the notch sides
NOTCH_FILLER_WIDTH = 7.6  # 19 lines
LABEL_FRONT_WALL = 1.2
LABEL_SIDE_WALL = 1.5
LABEL_CORNER_RADIUS = 1.0
RIB_REACH = 0.3  # from the pocket wall, 0.18 mm past the label's edge
RIB_HEIGHT = 0.4  # at the wall
RIB_LIFT = 0.4  # rib bottom above the pocket floor: two layers
RIB_LEAD_IN = 0.15  # the rib's top slopes down this much from the wall to its tip, to guide the label over it
GROOVE_DEPTH = 0.3  # the seated rib's tip stands 0.12 mm clear of the groove bottom
GROOVE_BOTTOM = 0.4  # above the label's underside: the two-layer lip that catches under the rib
GROOVE_TOP = 1.0
LIP_CHAMFER = 0.15  # 45 degrees on the lip's lower edge, so it slides over the rib
FINGER_NOTCH_WIDTH = NOTCH_FILLER_WIDTH + 2 * NOTCH_CLEARANCE
MAGNET_DIAMETER = 6.5
MAGNET_DEPTH = 2.4
MAGNET_FROM_CELL_EDGE = 8.0

# Stacking lip inner surface as (z above the rim, inset from the outer face), from its ledge up.
LIP_INNER = [(-1.2, 2.6), (0.0, 2.6), (0.7, 1.9), (2.5, 1.9), (4.4, 0.0)]


def lip_inner(wall):
    """The lip's inner surface, starting where it leaves the wall and widens at 45 degrees to the ledge."""
    ledge_z, ledge_inset = LIP_INNER[0]
    return [(ledge_z - (ledge_inset - wall), wall)] + LIP_INNER


# Baseplate. Connector dimensions follow GridFlock's edge puzzle defaults.
BED_MARGIN = 2.0  # each side of a tile; two of them also hold the connectors on its right and back
PLATE_CLEARANCE = 0.5
LAYER_PLAIN = 2.25  # bottom layer that carries the connectors
MAGNET_FLOOR = 1.0
SKELETON_BAND = 6.0  # solid band along every cell edge: socket depth 3.85 plus a 2.15 wall
MAGNET_PAD = 13.0  # solid square in each cell corner around a magnet
CONNECTOR_HEAD = (2.5, 10.0)  # depth across the seam, width along it
CONNECTOR_NECK = (1.2, 3.0)
CONNECTOR_GAP = 0.15
CONNECTOR_HEIGHT_FEMALE = 2.25
CONNECTOR_HEIGHT_MALE = 2.0


# Mesh export: at most 0.001 mm from the true surface, well under Bambu Studio's 0.012 mm slicing resolution.
def rounded_slab(width, length, inset, z0, z1, radius):
    return Pos(0, 0, z0) * extrude(RectangleRounded(width - 2 * inset, length - 2 * inset, radius - inset), z1 - z0)


def rounded_frustum(width, length, inset0, z0, inset1, z1, radius):
    if inset0 == inset1:
        return rounded_slab(width, length, inset0, z0, z1, radius)
    faces = [
        Plane.XY.offset(z) * RectangleRounded(width - 2 * d, length - 2 * d, radius - d)
        for d, z in ((inset0, z0), (inset1, z1))
    ]
    return loft(faces)


def profile_stack(width, length, profile, radius, z_base=0.0):
    parts = [
        rounded_frustum(width, length, d0, z_base + z0, d1, z_base + z1, radius)
        for (z0, d0), (z1, d1) in zip(profile, profile[1:])
    ]
    result = parts[0]
    for part in parts[1:]:
        result = result + part
    return result


def edges_of(widths):
    edges = [0.0]
    for width in widths:
        edges.append(edges[-1] + width)
    return edges


@dataclass
class Base:
    widths_x: list
    widths_y: list
    edge_right: bool
    edge_back: bool
    magnets: str
    filament: str

    @classmethod
    def from_config(cls, table):
        sides = table.get("edge_sides", ["right", "back"])
        clearance = table.get("clearance", PLATE_CLEARANCE)
        width, depth = (size - clearance for size in table["area"])
        edge_right, edge_back = "right" in sides, "back" in sides
        return cls(
            axis_widths(width, edge_right),
            axis_widths(depth, edge_back),
            edge_right,
            edge_back,
            table.get("magnets", "none"),
            table.get("filament", FILAMENT),
        )

    @property
    def layer_height(self):
        return MAGNET_FLOOR + MAGNET_DEPTH if self.magnets != "none" else LAYER_PLAIN

    @property
    def edge_extra_x(self):
        return (self.widths_x[-1] if self.edge_right else self.widths_x[0]) - GRID

    @property
    def edge_extra_y(self):
        return (self.widths_y[-1] if self.edge_back else self.widths_y[0]) - GRID


def axis_widths(length, edge_at_end):
    count = int(length // GRID)
    widths = [GRID] * count
    widths[-1 if edge_at_end else 0] += length - count * GRID
    return widths


def split_balanced(widths, limit):
    """Contiguous groups of cells, each at most `limit` wide, with the widest group as narrow as possible."""
    for count in range(1, len(widths) + 1):
        best = _best_split(widths, count, limit)
        if best is not None:
            return best
    raise WorkshopError(
        f"a baseplate cell of {max(widths):g} mm does not fit the printer, which has room for {limit:g} mm"
    )


def _best_split(widths, count, limit):
    if count == 1:
        return [list(range(len(widths)))] if sum(widths) <= limit else None
    best, best_widest = None, math.inf
    for cut in range(1, len(widths)):
        head = widths[:cut]
        if sum(head) > limit:
            break
        rest = _best_split(widths[cut:], count - 1, limit)
        if rest is None:
            continue
        groups = [list(range(cut))] + [[i + cut for i in g] for g in rest]
        widest = max(sum(widths[i] for i in g) for g in groups)
        if widest < best_widest:
            best, best_widest = groups, widest
    return best


def connector_outline(grow=0.0):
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


def connector(x, y, direction, grow, height):
    """Dovetail at (x, y) on a seam, pointing +X (direction 0) or +Y (direction 90) into the neighbouring tile."""
    shape = extrude(connector_outline(grow), height)
    if direction == 90:
        shape = shape.rotate(Axis.Z, 90)
    return Pos(x, y, 0) * shape


def build_tile(base, columns, rows):
    edges_x, edges_y = edges_of(base.widths_x), edges_of(base.widths_y)
    plate_w, plate_d = edges_x[-1], edges_y[-1]
    x0, x1 = edges_x[columns[0]], edges_x[columns[-1] + 1]
    y0, y1 = edges_y[rows[0]], edges_y[rows[-1] + 1]
    layer = base.layer_height
    top = layer + POCKET_PROFILE[-1][0]

    outline = Pos(plate_w / 2, plate_d / 2, 0) * rounded_slab(plate_w, plate_d, 0, 0, top, POCKET_RADIUS)
    tile = outline & (Pos((x0 + x1) / 2, (y0 + y1) / 2, top / 2) * Box(x1 - x0, y1 - y0, top))

    for i in columns:
        for j in rows:
            w, d = base.widths_x[i], base.widths_y[j]
            cx, cy = edges_x[i] + w / 2, edges_y[j] + d / 2
            pocket = profile_stack(w, d, POCKET_PROFILE, POCKET_RADIUS, layer)
            pocket = pocket + rounded_slab(w, d, 0, top, top + 1, POCKET_RADIUS)
            tile = tile - Pos(cx, cy, 0) * pocket
            tile = tile - Pos(cx, cy, 0) * skeleton_opening(w, d, layer, base.magnets != "none")
            if base.magnets != "none":
                # Every cell gets all four, so a box's corner magnets find one wherever it stands.
                for mx, my in magnet_positions(w, d, "all", cx, cy):
                    hole_center_z = layer - MAGNET_DEPTH / 2
                    tile = tile - Pos(mx, my, hole_center_z) * Cylinder(MAGNET_DIAMETER / 2, MAGNET_DEPTH)

    # Male dovetails point east and north into the neighbouring tile, sockets take the ones from west and south.
    for j in rows:
        y = edges_y[j] + base.widths_y[j] / 2
        if columns[-1] + 1 < len(base.widths_x):
            tile = tile + connector(x1, y, 0, 0, CONNECTOR_HEIGHT_MALE)
        if columns[0] > 0:
            tile = tile - connector(x0, y, 0, CONNECTOR_GAP, CONNECTOR_HEIGHT_FEMALE)
    for i in columns:
        x = edges_x[i] + base.widths_x[i] / 2
        if rows[-1] + 1 < len(base.widths_y):
            tile = tile + connector(x, y1, 90, 0, CONNECTOR_HEIGHT_MALE)
        if rows[0] > 0:
            tile = tile - connector(x, y0, 90, CONNECTOR_GAP, CONNECTOR_HEIGHT_FEMALE)
    return tile


def skeleton_opening(width, depth, layer, has_magnets):
    opening = Rectangle(width - 2 * SKELETON_BAND, depth - 2 * SKELETON_BAND)
    if has_magnets:
        for sx in (-1, 1):
            for sy in (-1, 1):
                corner = Pos(sx * (width / 2 - MAGNET_PAD / 2), sy * (depth / 2 - MAGNET_PAD / 2)) * Rectangle(
                    MAGNET_PAD, MAGNET_PAD
                )
                opening = opening - corner
    return Pos(0, 0, -0.5) * extrude(opening, layer + 1)


def magnet_positions(width, depth, mode, cx, cy, span_w=0.0, span_d=0.0):
    """Magnet centres in one cell, MAGNET_FROM_CELL_EDGE in from its corners.

    With mode "corners" only the ones at the outer corners of the box (span, centred on the origin) are kept.
    """
    positions = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = cx + sx * (width / 2 - MAGNET_FROM_CELL_EDGE)
            y = cy + sy * (depth / 2 - MAGNET_FROM_CELL_EDGE)
            near_x = span_w / 2 - abs(x) < GRID / 2
            near_y = span_d / 2 - abs(y) < GRID / 2
            if mode == "all" or (near_x and near_y):
                positions.append((x, y))
    return positions


def box_widths(count, extra, edge, edge_at_end):
    widths = [GRID] * count
    if edge:
        widths[-1 if edge_at_end else 0] += extra
    return widths


def cavity(width, length, rim, has_lip, wall):
    corner_radius = wall + cavity_corner_radius(wall)
    if not has_lip:
        lower = rounded_slab(width, length, wall, FLOOR_TOP, rim + 1, corner_radius)
        return fillet(lower.edges().group_by(Axis.Z)[0], FLOOR_FILLET)
    profile = [(rim + z, d) for z, d in lip_inner(wall)]
    lower = rounded_slab(width, length, wall, FLOOR_TOP, profile[0][0], corner_radius)
    lower = fillet(lower.edges().group_by(Axis.Z)[0], FLOOR_FILLET)
    upper = [
        rounded_frustum(width, length, d0, z0, d1, z1, BOX_RADIUS) for (z0, d0), (z1, d1) in zip(profile, profile[1:])
    ]
    top_z, top_inset = profile[-1]
    result = lower
    for part in upper + [rounded_slab(width, length, top_inset, top_z, top_z + 1, BOX_RADIUS)]:
        result = result + part
    return result


@dataclass
class BoxShape:
    name: str
    widths_x: list
    widths_y: list
    units: int
    has_lip: bool
    has_shelf: bool
    shelf_depth: float
    text_height: float
    label: str
    label_style: str
    wall: float
    filament: str
    label_filament: str

    @classmethod
    def from_spec(cls, spec, base):
        nx, ny, units = spec["size"]
        edge = spec.get("edge", "")
        return cls(
            name=spec.get("name", spec.get("label", str(spec["size"]))),
            widths_x=box_widths(nx, base.edge_extra_x, edge in ("x", "both"), base.edge_right),
            widths_y=box_widths(ny, base.edge_extra_y, edge in ("y", "both"), base.edge_back),
            units=units,
            has_lip=spec.get("stacking_lip", True),
            has_shelf=spec.get("label_shelf", "label" in spec),
            shelf_depth=spec.get("shelf_depth", SHELF_DEPTH),
            text_height=spec.get("text_height", TEXT_HEIGHT),
            label=spec.get("label", ""),
            label_style=spec.get("label_style", "inlay"),
            wall=spec.get("wall", WALL),
            filament=spec.get("filament", base.filament),
            label_filament=spec.get("label_filament", spec.get("filament", base.filament)),
        )

    @property
    def width(self):
        return sum(self.widths_x) - CELL_GAP

    @property
    def length(self):
        return sum(self.widths_y) - CELL_GAP

    @property
    def rim(self):
        return self.units * HEIGHT_UNIT

    @property
    def is_insert(self):
        return self.label_style == "insert"

    @property
    def ledge_z(self):
        """Height of the lip edge, which the back of the insert pocket lies under, or the same height without a lip."""
        return self.rim + LIP_INNER[0][0]

    @property
    def ledge_y(self):
        return self.length / 2 - LIP_INNER[0][1]

    @property
    def shelf_top(self):
        if self.is_insert:
            return self.ledge_z - 0.2
        return self.rim - SHELF_TOP_BELOW_RIM

    @property
    def shelf_front_face(self):
        return SHELF_FRONT_FACE

    @property
    def shelf_front_y(self):
        return self.length / 2 - WALL - self.shelf_depth

    @property
    def shelf_wall_z(self):
        """Height where the shelf's straight underside meets the inner wall."""
        slope = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
        return self.shelf_top - self.shelf_front_face - self.shelf_depth * slope

    @property
    def label_width(self):
        room = self.width - 2 * WALL - 2 * LABEL_SIDE_WALL - 2 * LABEL_CLEARANCE  # the same label whatever the wall
        return round(room / LINE_WIDTH) * LINE_WIDTH

    @property
    def label_depth(self):
        room = self.ledge_y - self.shelf_front_y - LABEL_FRONT_WALL - 2 * LABEL_CLEARANCE
        return round(room / LINE_WIDTH) * LINE_WIDTH

    @property
    def pocket_front_y(self):
        return self.ledge_y - self.label_depth - 2 * LABEL_CLEARANCE

    @property
    def pocket_width(self):
        return self.label_width + 2 * LABEL_CLEARANCE

    @property
    def insert_floor_z(self):
        return self.shelf_top - LABEL_THICKNESS


def check_box(shape):
    """Stop with a message when the label shelf or its text does not fit the box."""
    if shape.label_style not in ("inlay", "insert"):
        raise SystemExit(f'box {shape.name!r}: label_style must be "inlay" or "insert", not {shape.label_style!r}')
    for key, filament in (("filament", shape.filament), ("label_filament", shape.label_filament)):
        if filament not in FILAMENT_SHRINK:
            raise SystemExit(
                f"box {shape.name!r}: {key} must be {' or '.join(map(repr, FILAMENT_SHRINK))}, not {filament!r}"
            )
    if not WALL_RANGE[0] <= shape.wall <= WALL_RANGE[1]:
        raise SystemExit(
            f"box {shape.name!r}: wall must be {WALL_RANGE[0]:g} to {WALL_RANGE[1]:g} mm, not {shape.wall:g}"
        )
    if not shape.has_shelf:
        return
    lowest = FLOOR_TOP + FLOOR_FILLET
    if shape.shelf_wall_z < lowest:
        needed = math.ceil((shape.rim + lowest - shape.shelf_wall_z) / HEIGHT_UNIT)
        raise SystemExit(
            f"box {shape.name!r}: {shape.units} height units is too short for a {shape.shelf_depth:g} mm label shelf, "
            f"its underside would end {lowest - shape.shelf_wall_z:.1f} mm below the top of the floor fillet. "
            f"Use at least {needed} height units, a shallower shelf_depth, or no label shelf."
        )
    if shape.label:
        label_text(shape)


def label_shelf(shape):
    top, wall_z, front_y = shape.shelf_top, shape.shelf_wall_z, shape.shelf_front_y
    slope = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
    if shape.is_insert:
        # Up to the rim behind the lip edge, so a box without a lip still has the pocket's back wall and rib.
        top_edge = [(front_y, top), (shape.ledge_y, top), (shape.ledge_y, shape.rim), (shape.length / 2, shape.rim)]
    else:
        top_edge = [(front_y, top), (shape.length / 2, top)]
    outline = top_edge + [
        (shape.length / 2, wall_z - shape.wall * slope),
        (front_y, top - shape.shelf_front_face),
    ]
    return extrude(Plane.YZ * Polygon(*outline, align=None), shape.width / 2, both=True)


def yz_prism(points, half_width):
    return extrude(Plane.YZ * Polygon(*points, align=None), half_width, both=True)


def insert_pocket(shape):
    """Material to remove from the shelf for the label insert, and the ribs to add back."""
    radius = LABEL_CORNER_RADIUS + LABEL_CLEARANCE
    front_y, back_y, floor = shape.pocket_front_y, shape.ledge_y, shape.insert_floor_z
    footprint = RectangleRounded(shape.pocket_width, back_y - front_y, radius).moved(Pos(0, (front_y + back_y) / 2))
    pocket = Pos(0, 0, floor) * extrude(footprint, shape.ledge_z - floor)

    rib_length = shape.pocket_width - 2 * radius
    rib_bottom, rib_top = floor + RIB_LIFT, floor + RIB_LIFT + RIB_HEIGHT

    def rib(wall_y, inward):
        """Flat underside that the label's lip catches on, sloped top; 0.1 mm into the wall to join it."""
        tip_y = wall_y + inward * RIB_REACH
        return yz_prism(
            [
                (wall_y - inward * 0.1, rib_bottom),
                (tip_y, rib_bottom),
                (tip_y, rib_top - RIB_LEAD_IN),
                (wall_y, rib_top),
                (wall_y - inward * 0.1, rib_top),
            ],
            rib_length / 2,
        )

    ribs = rib(front_y, 1) + rib(back_y, -1)

    notch_front = shape.shelf_front_y - 1.0
    notch_back = front_y + RIB_REACH + 0.05
    notch_bottom = floor
    notch_height = shape.shelf_top + 1.0 - notch_bottom
    notch = Pos(0, (notch_front + notch_back) / 2, notch_bottom + notch_height / 2) * Box(
        FINGER_NOTCH_WIDTH, notch_back - notch_front, notch_height
    )
    return pocket, ribs, notch


def label_outline(shape):
    """Label insert in its place in the box: (width, front y, back y)."""
    return shape.label_width, shape.pocket_front_y + LABEL_CLEARANCE, shape.ledge_y - LABEL_CLEARANCE


def build_label(shape):
    """Label insert in its place in the box, with a block that fills the finger notch. Returns (body, text or None)."""
    width, front_y, back_y = label_outline(shape)
    floor = shape.insert_floor_z
    plate = RectangleRounded(width, back_y - front_y, LABEL_CORNER_RADIUS).moved(Pos(0, (front_y + back_y) / 2))
    # A block filling the finger notch, flush with the shelf's front face.
    filler_width = NOTCH_FILLER_WIDTH
    filler_back = front_y + LABEL_CORNER_RADIUS
    filler = Rectangle(filler_width, filler_back - shape.shelf_front_y).moved(
        Pos(0, (shape.shelf_front_y + filler_back) / 2)
    )
    body = Pos(0, 0, floor) * extrude(plate + filler, LABEL_THICKNESS)
    groove_outline = plate - offset(plate, -GROOVE_DEPTH) - offset(filler, 0.01)
    groove = Pos(0, 0, floor + GROOVE_BOTTOM) * extrude(groove_outline, GROOVE_TOP - GROOVE_BOTTOM)
    # 45 degree chamfer round the lip's lower edge, but not on the notch filler, whose front is the shelf's face.
    edge_band = offset(plate, 1.0) - offset(plate, -LIP_CHAMFER)
    chamfer = (
        Pos(0, 0, floor) * extrude(edge_band, LIP_CHAMFER)
        - Pos(0, 0, floor) * extrude(offset(plate, -LIP_CHAMFER), LIP_CHAMFER, taper=-45)
        - Pos(0, 0, floor) * extrude(offset(filler, 0.01), LIP_CHAMFER)
    )
    body = body - groove - chamfer
    text = None
    if shape.label:
        text = label_text(shape)
        body = body - text
    return body, text


def hexagon(across_flats, flat_on_top):
    radius = across_flats / math.sqrt(3)
    start = 0 if flat_on_top else 30
    return Polygon(
        *[
            (radius * math.cos(math.radians(start + 60 * k)), radius * math.sin(math.radians(start + 60 * k)))
            for k in range(6)
        ]
    )


def at(x, y, sketch):
    return Pos(x, y) * sketch


# Screw heads seen from the side, head up, `height` tall and centred on the origin. Proportions follow the
# M3 to M5 sizes of each standard, scaled so the head is HEAD_WIDTH of the symbol height wide.
HEAD_WIDTH = 0.85
SHANK_WIDTH = 0.5  # of the head width
HEX_HEAD_GAP = 0.4  # mm, the edges between the faces of a hex head


def head_profile(name, height):
    width = HEAD_WIDTH * height
    top = height / 2

    def shank(head_height):
        length = height - head_height
        return at(0, -top + length / 2 + 0.05, Rectangle(SHANK_WIDTH * width, length + 0.1))

    if name == "button":  # ISO 7380 dome
        k = 0.29 * width
        dome = at(0, top - k, Ellipse(width / 2, k)) - at(0, top - 1.5 * k, Rectangle(width, k))
        return dome + shank(k)
    if name == "socket":  # ISO 4762 cylinder head
        k = 0.55 * width
        chamfer_size = 0.08 * width
        head = Polygon(
            (-width / 2, top - k),
            (width / 2, top - k),
            (width / 2, top - chamfer_size),
            (width / 2 - chamfer_size, top),
            (-width / 2 + chamfer_size, top),
            (-width / 2, top - chamfer_size),
        )
        return head + shank(k)
    if name == "countersunk":  # ISO 10642, 90 degree cone
        k = (width - SHANK_WIDTH * width) / 2
        head = Polygon(
            (-width / 2, top), (-SHANK_WIDTH * width / 2, top - k), (SHANK_WIDTH * width / 2, top - k), (width / 2, top)
        )
        return head + shank(k)
    if name == "pan":  # ISO 7045 / 14583, flat top with round edges
        k = 0.38 * width
        head = at(0, top - k / 2, RectangleRounded(width, k, 0.45 * k)) + at(0, top - 0.75 * k, Rectangle(width, k / 2))
        return head + shank(k)
    if name == "flange":  # ISO 7380-2, dome on a thin flange
        k = 0.29 * width
        flange = 0.08 * width
        dome = at(0, top - k, Ellipse(0.4 * width, k - flange)) - at(0, top - 1.5 * k, Rectangle(width, k))
        return dome + at(0, top - k + flange / 2, Rectangle(width, flange)) + shank(k)
    if name == "hex":  # ISO 4017, three faces of the hex seen across the corners
        k = 0.4 * width
        head = at(0, top - k / 2, Rectangle(width, k))
        for x in (-width / 4, width / 4):
            head = head - at(x, top - k / 2, Rectangle(HEX_HEAD_GAP, k - 2 * HEX_HEAD_GAP))
        return head + shank(k)
    raise SystemExit(f"unknown screw head {name!r}, use {', '.join(SCREW_HEADS)}")


SCREW_HEADS = ("button", "socket", "countersunk", "pan", "flange", "hex")


def drive_recess(name, height):
    """Recess of a drive, centred on the origin, for a head `height` across."""
    bar = 0.13 * height
    if name == "hex":
        return hexagon(0.60 * height, flat_on_top=False)
    if name == "torx":
        radius = 0.25 * height
        recess = Circle(radius)
        for k in range(6):
            angle = math.radians(30 + 60 * k)
            recess = recess - at(1.2 * radius * math.cos(angle), 1.2 * radius * math.sin(angle), Circle(0.42 * radius))
        return recess
    if name in ("phillips", "pozidriv"):
        arm = 0.62 * height
        recess = Rectangle(arm, bar) + Rectangle(bar, arm) + Circle(0.12 * height)
        if name == "pozidriv":
            # The ticks run through the centre: ticks that stop at the centre circle leave slivers beside the arms.
            for angle in (45, 135):
                recess = recess + Rectangle(0.56 * height, 0.07 * height).rotate(Axis.Z, angle)
        return recess
    if name == "slot":
        return Rectangle(0.75 * height, bar)
    if name == "square":
        return Rectangle(0.32 * height, 0.32 * height)
    raise SystemExit(f"unknown screw drive {name!r}, use {', '.join(SCREW_DRIVES)}")


SCREW_DRIVES = ("hex", "torx", "phillips", "pozidriv", "slot", "square")


def screw_symbol(head, drive, height):
    """Head from the side, then the head from above with its drive."""
    profile = head_profile(head, height)
    if head == "hex":
        if drive != "hex":
            raise SystemExit(f"{{screw hex {drive}}}: a hex head is driven by its outside, give no drive")
        top_view = hexagon(height, flat_on_top=True)
    else:
        top_view = Circle(height / 2) - drive_recess(drive, height)
    gap = 0.12 * height
    left = profile.bounding_box().max.X + gap
    return profile + at(left - top_view.bounding_box().min.X, 0, top_view)


def symbol(words, height):
    """Fastener symbol `height` tall, centred vertically on the origin."""
    name, options = words[0], words[1:]
    if name == "screw":
        head = options[0] if options else "button"
        drive = options[1] if len(options) > 1 else "hex"
        if len(options) > 2:
            raise SystemExit(f"{{screw {' '.join(options)}}}: give at most a head and a drive")
        return screw_symbol(head, drive, height)
    if options:
        raise SystemExit(f"{{{name}}} takes no options")
    if name == "nut":
        return hexagon(height, flat_on_top=True) - Circle(0.655 * height / 2)
    if name == "washer":
        return Circle(height / 2) - Circle(0.549 * height / 2)
    raise SystemExit(f"unknown label symbol {{{name}}}, use {{screw [head] [drive]}}, {{nut}} or {{washer}}")


def label_outline_sketch(label, text_height):
    """Label text with {symbol} names replaced by symbols, laid out left to right on the font's baseline.
    Returns (sketch, (symbol bottom, symbol top) or None)."""
    font_size = text_height / ARIAL_CAP_HEIGHT
    baseline = Text("H", font_size, font_path=FONT_PATH, align=(Align.MIN, Align.NONE)).bounding_box().min.Y
    symbol_height = SYMBOL_SCALE * text_height
    symbol_center = baseline + text_height / 2
    gap = SYMBOL_GAP * text_height
    pieces, cursor, has_symbol = [], 0.0, False
    for part in re.split(r"(\{[^}]*\})", label):
        if part.startswith("{") and part.endswith("}"):
            piece = symbol(part[1:-1].split(), symbol_height)
            piece = Pos(cursor - piece.bounding_box().min.X, symbol_center) * piece
            has_symbol = True
        elif part.strip():
            piece = Text(part.strip(), font_size, font_path=FONT_PATH, align=(Align.MIN, Align.NONE))
            piece = Pos(cursor - piece.bounding_box().min.X, 0) * piece
        else:
            continue
        pieces.append(piece)
        cursor = piece.bounding_box().max.X + gap
    sketch = pieces[0]
    for piece in pieces[1:]:
        sketch = sketch + piece
    extent = (symbol_center - symbol_height / 2, symbol_center + symbol_height / 2) if has_symbol else None
    return sketch, extent


def text_block(shape, visible_front, visible_back, available_width, where, front_gap=None):
    """Text at its given size centred in a band, or with its letters front_gap behind the band's front;
    stops with a message when it does not fit."""
    font_size = shape.text_height / ARIAL_CAP_HEIGHT
    outline, symbol_extent = label_outline_sketch(shape.label, shape.text_height)
    block = Text("Hg", font_size, font_path=FONT_PATH).bounding_box()  # capital top to descender bottom
    block_bottom, block_top = block.min.Y, block.max.Y
    if symbol_extent:
        block_bottom, block_top = min(block_bottom, symbol_extent[0]), max(block_top, symbol_extent[1])
    available_depth = visible_back - visible_front - 2 * TEXT_MARGIN
    bounds = outline.bounding_box()
    if bounds.size.X > available_width:
        raise SystemExit(
            f"box {shape.name!r}: label {shape.label!r} is {bounds.size.X:.1f} mm wide at {shape.text_height:g} mm text "
            f"height, the {where} has room for {available_width:.1f} mm. Shorten the label or use a wider box."
        )
    if block_top - block_bottom > available_depth:
        raise SystemExit(
            f"box {shape.name!r}: {shape.text_height:g} mm text needs {block_top - block_bottom + 2 * TEXT_MARGIN:.1f} mm, "
            f"the visible {where} is {visible_back - visible_front:.1f} mm. Use a smaller text_height or a deeper shelf_depth."
        )
    shift_x = -(bounds.min.X + bounds.max.X) / 2
    if front_gap is None:
        shift_y = (visible_front + visible_back) / 2 - (block_bottom + block_top) / 2
    else:
        shift_y = visible_front + front_gap - bounds.min.Y
        if bounds.max.Y + shift_y > visible_back - TEXT_MARGIN:
            raise SystemExit(
                f"box {shape.name!r}: {shape.text_height:g} mm text {front_gap:g} mm from the front of the {where} "
                f"comes within {TEXT_MARGIN:g} mm of its back. Use a smaller text_height or a deeper shelf_depth."
            )
    # Upward whatever way an outline runs: a clockwise symbol face would otherwise extrude down.
    return Pos(shift_x, shift_y, shape.shelf_top - TEXT_DEPTH) * extrude(outline, TEXT_DEPTH, dir=(0, 0, 1))


def label_text(shape):
    """Text inlaid in the shelf top, or in the face of the label insert, seen from above."""
    if shape.is_insert:
        width, front_y, _ = label_outline(shape)
        return text_block(
            shape,
            front_y,
            shape.ledge_y - LABEL_CLEARANCE,
            width - 2 * LABEL_TEXT_SIDE_MARGIN,
            "label",
            front_gap=LABEL_TEXT_FRONT_GAP,
        )
    visible_back = shape.length / 2 - (LIP_INNER[0][1] if shape.has_lip else shape.wall)
    return text_block(
        shape, shape.shelf_front_y, visible_back, shape.width - 2 * shape.wall - 2 * TEXT_SIDE_MARGIN, "shelf"
    )


def build_box(spec, base):
    """Box centred on the origin, standing on z = 0. Returns (body, inlaid text or None)."""
    shape = BoxShape.from_spec(spec, base)
    check_box(shape)
    widths_x, widths_y = shape.widths_x, shape.widths_y
    span_w, span_d = sum(widths_x), sum(widths_y)
    width, length, rim, has_lip = shape.width, shape.length, shape.rim, shape.has_lip
    top = rim + LIP_INNER[-1][0] if has_lip else rim

    body = rounded_slab(width, length, 0, FOOT_PROFILE[-1][0], top, BOX_RADIUS)
    edges_x, edges_y = edges_of(widths_x), edges_of(widths_y)
    for i, w in enumerate(widths_x):
        for j, d in enumerate(widths_y):
            cx, cy = edges_x[i] + w / 2 - span_w / 2, edges_y[j] + d / 2 - span_d / 2
            body = body + Pos(cx, cy, 0) * profile_stack(w - CELL_GAP, d - CELL_GAP, FOOT_PROFILE, BOX_RADIUS)
            if base.magnets != "none":
                for mx, my in magnet_positions(w, d, base.magnets, cx, cy, span_w, span_d):
                    body = body - Pos(mx, my, MAGNET_DEPTH / 2) * Cylinder(MAGNET_DIAMETER / 2, MAGNET_DEPTH)

    inside = cavity(width, length, rim, has_lip, shape.wall)
    if shape.has_shelf:
        inside = inside - label_shelf(shape)
    body = body - inside

    if shape.has_shelf and shape.is_insert:
        pocket, ribs, notch = insert_pocket(shape)
        body = body - pocket + ribs - notch
        return body, None

    text = None
    if shape.has_shelf and shape.label:
        text = label_text(shape)
        body = body - text
    return body, text


def plate_tiles(base, printer):
    """The cells of each tile. Tiles fit the nozzle that reaches the largest area."""
    nozzle = max(printer.nozzles, key=lambda nozzle: nozzle.reach_width * nozzle.reach_length)
    column_groups = split_balanced(base.widths_x, nozzle.reach_width - 2 * BED_MARGIN)
    row_groups = split_balanced(base.widths_y, nozzle.reach_length - 2 * BED_MARGIN)
    return [(columns, rows) for rows in row_groups for columns in column_groups]


SEAM_STRIP = 0.3  # mm each side of the seam line
SEAM_REACH = 8.0  # mm from the corner: the strip marks the corner, not the far end of the diagonal


def box_seam(width, length):
    """Seam lines of a box centred on the origin: the outside down its back-left corner, the inside down its
    back-right corner, so the two seams do not stack in one corner."""
    return width, length


def seam_mask(vertices, triangles, seam):
    """Triangles to paint as seam enforcers. Every rounded corner of a box, outside or inside, has its centre on the
    corner's 45 degree diagonal, so a strip SEAM_STRIP wide along that diagonal marks the corner at every height.
    At the back-left corner only faces pointing out of the box are painted, at the back-right only faces pointing
    into it."""
    width, length = seam
    corners = vertices[triangles]  # (n, 3, 3)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals_xy = normals[:, :2] / np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]

    def strip(corner_x, facing):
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
