"""Every dimension in mm, unless its comment says otherwise."""

import math

from workshop.filament import Filament

type Profile = list[tuple[float, float]]  # Each point is (z, inset from the outer face), from the bottom up.

LINE_WIDTH = 0.4  # Chosen. Of a 0.4 mm nozzle.
CUT_OVERSHOOT = 1.0  # Chosen. How far a cut passes the surface it cuts, so that no skin remains.

# Percent that a part shrinks in X and Y more than PLA, which the clearances are set for.
# PETG: 0.8 is a published starting value, to be replaced by a measured print.
EXTRA_SHRINKAGE_PERCENT = {Filament.PLA: 0.0, Filament.PETG: 0.8}

# Gridfinity standard, from Gridfinity Rebuilt src/core/standard.scad.
CELL_SIZE = 42.0
HEIGHT_UNIT = 7.0
BOX_CLEARANCE_PER_SIDE = 0.25  # Between a box and the edge of its cells. Fixed by the standard, so not a named fit.
BOX_CORNER_RADIUS = 3.75
STANDARD_FOOT_HEIGHT = 4.75
# Chosen. A straight on top of every foot. gridfinity_extended_openscad and cq-gridfinity start the underside of a box
# at 5.0 mm, Gridfinity Rebuilt at 4.75 mm. With 45 degree chamfers a box sinks as much as its clearance per side c, so
# the gap between the underside of a box and the ridges is s + t - c, where s is this straight and t is
# RIDGE_CUT_DEPTH. With both at 0.25 mm the gap is 0.05 to 0.45 mm for a clearance of 0.05 to 0.45 mm, which is each
# part up to 0.1 mm per side too large or too small.
FOOT_STRAIGHT_HEIGHT = 0.25
FOOT_PROFILE: Profile = [
    (0.0, 2.95),
    (0.8, 2.15),
    (2.6, 2.15),
    (STANDARD_FOOT_HEIGHT, 0.0),
    (STANDARD_FOOT_HEIGHT + FOOT_STRAIGHT_HEIGHT, 0.0),
]
# At nominal size the chamfers of foot and socket meet when the underside of a foot is level with the start of this
# profile. The profile alone therefore leaves no gap under a box, and the baseplate adds SEAT_GAP below it.
SOCKET_PROFILE: Profile = [(0.0, 2.85), (0.35, 2.85), (1.05, 2.15), (2.85, 2.15), (5.0, 0.0)]
SOCKET_CORNER_RADIUS = 4.0
# Z is above the rim. The first point is the ledge, the lip's lower edge.
LIP_PROFILE: Profile = [(-1.2, 2.6), (0.0, 2.6), (0.7, 1.9), (2.5, 1.9), (4.4, 0.0)]
# Chosen. Cut off the top of the standard lip profile. The chamfer there is at 45 degrees, so the lip ends in a flat
# land as wide as the cut. cq-gridfinity ends its lip at the same 3.8 mm above the rim. The next box rests on the
# chamfers below the land, so the stacking height does not depend on the cut.
LIP_CUT_DEPTH = 0.6
LEDGE_BELOW_RIM = -LIP_PROFILE[0][0]
LEDGE_INSET = LIP_PROFILE[0][1]
LIP_HEIGHT = LIP_PROFILE[-1][0] - LIP_CUT_DEPTH

# Magnets.
MAGNET_DIAMETER = 6.0  # From the Gridfinity specification at gridfinity.xyz.
MAGNET_HEIGHT = 2.0  # From the Gridfinity specification at gridfinity.xyz.
# Gives Gridfinity Rebuilt's 6.5 mm hole. Fixed by the standard, so not a named fit.
MAGNET_CLEARANCE_PER_SIDE = 0.25
MAGNET_HOLE_EXTRA_DEPTH = 0.4  # Two layers of 0.2 mm, as in Gridfinity Rebuilt.
MAGNET_HOLE_DIAMETER = MAGNET_DIAMETER + 2 * MAGNET_CLEARANCE_PER_SIDE
MAGNET_HOLE_DEPTH = MAGNET_HEIGHT + MAGNET_HOLE_EXTRA_DEPTH
MAGNET_FROM_CELL_EDGE = 8.0  # To the magnet's centre, as Gridfinity Rebuilt places the hole from the side.

# Baseplate. The connectors follow GridFlock's edge puzzle defaults.
DEFAULT_AREA_CLEARANCE = 0.5  # Chosen. How much smaller than its area the baseplate is, in total.
PRINTER_MARGIN_PER_SIDE = 2.0  # Chosen. Also holds the connectors, which stick out on one side.
# Chosen. A size that differs from a whole number of cells by no more than this, above or below, counts as that whole
# number, because the difference is floating-point noise.
LEFTOVER_TOLERANCE = 1e-6
BASE_HEIGHT = 2.85  # Chosen. Of the socket floor, without magnets.
MAGNET_FLOOR_THICKNESS = 1.0  # Chosen.
# Chosen. Between the socket floor or magnet pads and the feet of a seated box, so that elephant foot, a proud magnet or
# glue does not lift the box off the chamfers. Small, to keep the magnets close. A box sinks deeper when the real
# clearance per side is larger than 0.25 mm, so the gap under its feet is 0.05 mm at the largest clearance of 0.45 mm
# and never closes. Not a named fit, because a fit is for parts that go together, and these faces must not touch.
SEAT_GAP = 0.25
# Chosen. Cut off the top of the standard socket profile, so that each ridge ends in a flat land. The 0.5 mm between two
# cells takes one extrusion line. Deeper than the 0.10 mm of cq-gridfinity. FOOT_STRAIGHT_HEIGHT explains the gap above
# the ridges.
RIDGE_CUT_DEPTH = 0.25
SOCKET_DEPTH = SEAT_GAP + SOCKET_PROFILE[-1][0] - RIDGE_CUT_DEPTH  # From the socket floor to the top of a tile.
OPENING_FROM_CELL_EDGE = 6.0  # Chosen. Leaves the socket's 3.85 plus a 2.15 wall.
MAGNET_PAD_SIZE = 13.0  # Chosen. Solid square in each corner of a cell.
CONNECTOR_NECK_DEPTH = 1.2  # Depth is across the seam, width along it.
CONNECTOR_NECK_WIDTH = 3.0
CONNECTOR_HEAD_DEPTH = 2.5
CONNECTOR_HEAD_WIDTH = 10.0
CONNECTOR_ROOT_DEPTH = 0.5  # Inside the connector's own tile, to join it.
MIN_FLOOR_THICKNESS_ABOVE_SLOT = 0.6  # Chosen. Three 0.2 mm layers.
CONNECTOR_SLOT_HEIGHT = BASE_HEIGHT - MIN_FLOOR_THICKNESS_ABOVE_SLOT
# From GridFlock. Not a named fit, because it is a gap on one side only, under the bridged ceiling of the slot.
CONNECTOR_TOP_GAP = 0.25
CONNECTOR_HEIGHT = CONNECTOR_SLOT_HEIGHT - CONNECTOR_TOP_GAP
CONNECTOR_CLEARANCE_PER_SIDE = 0.15  # GridFlock's default, so not a named fit.

# Box.
DEFAULT_WALL_THICKNESS = 1.2  # Chosen. Three lines.
MIN_WALL_THICKNESS = 0.8  # Chosen. Two lines.
MAX_WALL_THICKNESS = 2.0  # Chosen.
FLOOR_TOP_Z = 6.0  # Chosen.
FLOOR_FILLET_RADIUS = 3.5  # Chosen.
FLOOR_FILLET_TOP_Z = FLOOR_TOP_Z + FLOOR_FILLET_RADIUS  # Where the rounding of the floor ends.
# Chosen. 0.25 mm rounder than the fillet, because the floor fillet runs round a corner only when the corner is rounder
# than the fillet. At equal radii the floor's corner shrinks to a point, which meshes with open edges.
MIN_CAVITY_CORNER_RADIUS = FLOOR_FILLET_RADIUS + 0.25

# Label shelf.
DEFAULT_SHELF_DEPTH = 12.0  # Chosen. From the inner face of a wall of default thickness, whatever the box's own wall.
SHELF_FRONT_HEIGHT = 1.6  # Chosen.
SHELF_UNDERSIDE_ANGLE = 45.0  # Chosen. From horizontal, so it prints without supports.
# A ratio, not a length in mm: the height that the underside drops per mm of shelf depth.
SHELF_UNDERSIDE_SLOPE = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
SHELF_BELOW_RIM = 1.2  # Chosen.
INSERT_SHELF_BELOW_LEDGE = 0.2  # Chosen. For a shelf that holds a label insert.
# Chosen. A number of decimals, not a length in mm. A smaller difference counts as floating-point noise when a shelf is
# compared with its limits.
SHELF_COMPARISON_DECIMALS = 6
# Chosen. A count of steps per mm, not a length in mm. A message rounds the deepest shelf_depth down to such a step.
SHELF_DEPTH_STEPS_PER_MM = 10
# Chosen. An inlay shelf under the stacking lip needs about 7.3 mm for capitals of MIN_TEXT_HEIGHT, and a shelf for a
# label insert needs about 8.7 mm for the same text. The one value still decides correctly for both styles: a 2 unit box
# allows a shelf of only 5.2 mm for an inlay and 5.0 mm for an insert, and a 3 unit box allows 12.2 and 12.0 mm, so no
# height gives a depth between the two needs. The limit applies to the depth that the height of a box allows, not to the
# shelf_depth option. A box whose height allows only a shallower shelf takes none.
MIN_SHELF_DEPTH_FOR_TEXT = 7.5

# Label insert. It drops into a pocket that ends at the lip's ledge. Ribs on the pocket's front and back walls click
# into a groove round the label. The label prints face down, so the lip under its groove is printed last: it is two
# layers thick, and the rib stands two layers above the floor. The label fills the finger notch in the shelf's front
# and is lifted out by that tab.
LABEL_THICKNESS = 1.2  # From Cullenect Labels.
LABEL_CORNER_RADIUS = 1.0  # Chosen.
# Chosen. Not a named fit, because the snap-in label needs its own clearance. Its test print is
# examples/test_label_insert.toml.
LABEL_CLEARANCE_PER_SIDE = 0.12
LABEL_FRONT_WALL_THICKNESS = 1.2  # Chosen. Of the shelf, in front of the pocket.
LABEL_SIDE_WALL_THICKNESS = 1.5  # Chosen.
TAB_WIDTH = 19 * LINE_WIDTH  # Chosen. Nineteen lines.
# Chosen. Not a named fit, because the snap-in label's tab needs its own clearance. Its test print is
# examples/test_label_insert.toml.
TAB_CLEARANCE_PER_SIDE = 0.18
NOTCH_WIDTH = TAB_WIDTH + 2 * TAB_CLEARANCE_PER_SIDE
NOTCH_BEHIND_RIB = 0.05  # Chosen. How far the notch cuts past the front rib's tip.
RIB_REACH = 0.3  # Chosen. From the pocket wall, 0.18 mm past the label's edge.
RIB_HEIGHT = 0.4  # From Cullenect Labels. At the wall.
RIB_ABOVE_FLOOR = 0.4  # Chosen.
RIB_LEAD_IN = 0.15  # Chosen. The rib's top slopes down this much from the wall to its tip, to guide the label over it.
RIB_ROOT_DEPTH = 0.1  # Chosen. Inside the wall, to join it.
GROOVE_DEPTH = 0.3  # Chosen. The seated rib's tip stands 0.12 mm clear of the groove bottom.
GROOVE_BOTTOM_Z = 0.4  # Chosen. Above the label's underside.
GROOVE_TOP_Z = 1.0  # Chosen.
LIP_CHAMFER = 0.15  # Chosen. At 45 degrees on the lip's lower edge, so it slides over the rib.
TAB_KEEP_OUT = 0.01  # Chosen. Keeps the groove and the chamfer from leaving a skin on the tab.

# Label text.
# Chosen. Of the capitals. At 5 mm the font's vertical strokes are 1.0 mm wide and its horizontal strokes about 0.8 mm.
DEFAULT_TEXT_HEIGHT = 5.0
# Chosen. At 3 mm the font's vertical strokes are 0.6 mm wide and its horizontal strokes about 0.5 mm.
MIN_TEXT_HEIGHT = 3.0
TEXT_DEPTH = 0.6  # Chosen. Three layers of 0.2 mm.
SHELF_TEXT_SIDE_MARGIN = 2.0  # Chosen. From the box walls.
MIN_BODY_WIDTH_BESIDE_GROOVE = 0.8  # Chosen. Two lines, between the text and the groove at an end of the label insert.
# From the ends of the label insert, which stand clear of the box walls.
INSERT_TEXT_SIDE_MARGIN = GROOVE_DEPTH + MIN_BODY_WIDTH_BESIDE_GROOVE
INSERT_TEXT_FRONT_MARGIN = 1.4  # Chosen. From the front edge of the label insert.
TEXT_MARGIN = 1.0  # Chosen. Above the capitals and below the descenders.

# Label symbols.
SYMBOL_HEIGHT_RATIO = 1.15  # Chosen. Of the text height.
SYMBOL_GAP_RATIO = 0.2  # Chosen. Of the text height, between a symbol and the text next to it.
SYMBOL_SHANK_OVERLAP = 0.1  # Chosen. How far the shank of a screw reaches into its head to join it.
SYMBOL_HEX_FACE_GAP = 0.4  # Chosen. The lines between the faces of a hex head.

# Painted seam.
SEAM_STRIP_WIDTH_PER_SIDE = 0.3  # Chosen.
SEAM_STRIP_LENGTH = 8.0  # Chosen. From the corner, so the strip does not reach the far end of the diagonal.
