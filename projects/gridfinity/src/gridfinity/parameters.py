"""Every dimension in mm, unless its comment says otherwise."""

from pathlib import Path

from workshop.projects import Filament

type Profile = list[tuple[float, float]]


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
# Percent a part shrinks in X and Y more than PLA, which the clearances are set for. PETG: 0.8 is a published
# starting value, to be replaced by a measured print.
FILAMENT_SHRINK = {Filament.PLA: 0.0, Filament.PETG: 0.8}

# default, from the inner face of a 1.2 mm wall, so a thinner wall leaves the shelf and label as they are
SHELF_DEPTH = 12.0
SHELF_FRONT_FACE = 1.6
SHELF_UNDERSIDE_ANGLE = 45.0  # from horizontal
SHELF_TOP_BELOW_RIM = 1.2
TEXT_DEPTH = 0.6
TEXT_HEIGHT = 5.0  # default cap height; straight strokes are 1.0 mm wide at 5 mm
TEXT_SIDE_MARGIN = 2.0
LABEL_TEXT_SIDE_MARGIN = 0.5  # from the ends of a label insert, which stand clear of the box walls
LABEL_TEXT_FRONT_GAP = 1.4  # from the front edge of a label insert to its letters
TEXT_MARGIN = 1.0  # above the capitals and below the descenders
FONT_PATH = Path(__file__).parent / "fonts" / "BarlowSemiCondensed-Bold.ttf"
FONT_CAP_HEIGHT = 0.7  # of the font size, from the font's OS/2 table
# Symbols written as {name} in a label, drawn as seen from above, centred on the capitals.
SYMBOL_SCALE = 1.15  # symbol height over the text height
SYMBOL_GAP = 0.2  # between a symbol and the text next to it, over the text height
# Printed label insert (label_style = "insert"): the label drops straight into a pocket that ends at the lip edge,
# and ribs on the pocket's front and back walls click into a groove round the label. The label prints face down, so
# the lip under its groove is printed last: it is two layers thick, and the rib stands two layers above the floor.
# The label fills the finger notch in the front wall and is lifted out by that block.
LABEL_THICKNESS = 1.2
LINE_WIDTH = 0.4  # nozzle; the label's length and depth are whole lines
LABEL_CLEARANCE_PER_SIDE = 0.12  # round the label
NOTCH_CLEARANCE_PER_SIDE = 0.18  # between the notch filler and the notch sides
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
FINGER_NOTCH_WIDTH = NOTCH_FILLER_WIDTH + 2 * NOTCH_CLEARANCE_PER_SIDE
MAGNET_DIAMETER = 6.5
MAGNET_DEPTH = 2.4
MAGNET_FROM_CELL_EDGE = 8.0

# Stacking lip inner surface as (z above the rim, inset from the outer face), from its ledge up.
LIP_INNER = [(-1.2, 2.6), (0.0, 2.6), (0.7, 1.9), (2.5, 1.9), (4.4, 0.0)]

# Baseplate. Connector dimensions follow GridFlock's edge puzzle defaults.
BED_SIZE = 256.0
BED_MARGIN = 2.0
PLATE_CLEARANCE = 0.5
LAYER_PLAIN = 2.25  # bottom layer that carries the connectors
MAGNET_FLOOR = 1.0
SKELETON_BAND = 6.0  # solid band along every cell edge: socket depth 3.85 plus a 2.15 wall
MAGNET_PAD = 13.0  # solid square in each cell corner around a magnet
CONNECTOR_HEAD = (2.5, 10.0)  # depth across the seam, width along it
CONNECTOR_NECK = (1.2, 3.0)
CONNECTOR_CLEARANCE_PER_SIDE = 0.15
CONNECTOR_HEIGHT_FEMALE = 2.25
CONNECTOR_HEIGHT_MALE = 2.0

# Screw heads seen from the side, head up, `height` tall and centred on the origin. Proportions follow the
# M3 to M5 sizes of each standard, scaled so the head is HEAD_WIDTH of the symbol height wide.
HEAD_WIDTH = 0.85
SHANK_WIDTH = 0.5  # of the head width
HEX_HEAD_GAP = 0.4  # mm, the edges between the faces of a hex head

SEAM_STRIP = 0.3  # mm each side of the seam line
SEAM_REACH = 8.0  # mm from the corner: the strip marks the corner, not the far end of the diagonal
