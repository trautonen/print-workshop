"""Every dimension in mm, unless its comment says otherwise."""

import math
from dataclasses import dataclass

from workshop.filament import Filament

type Profile = list[tuple[float, float]]  # Each point is (z, inset from the outer face), from the bottom up.


@dataclass(frozen=True)
class PocketClearance:
    """The clearances between the label and the walls of its pocket from front to back."""

    front: float
    """At the front wall."""
    back: float
    """At the back wall."""


@dataclass(frozen=True)
class RibReach:
    """How far a rib reaches from its wall of the label insert's pocket, so the clearance is included."""

    catch: float
    step: float | None = None
    """Of the step under the catch. Without it, the rib has no step."""


CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# Gridfinity standard, from Gridfinity Rebuilt src/core/standard.scad.
CELL_SIZE = 42.0
HEIGHT_UNIT = 7.0
BOX_CLEARANCE_PER_SIDE = 0.25  # Between a box and the edge of its cells. Fixed by the standard, so not a named fit.
BOX_CORNER_RADIUS = 3.75
STANDARD_FOOT_HEIGHT = 4.75
# A straight on top of every foot. gridfinity_extended_openscad and cq-gridfinity start the underside of a box at
# 5.0 mm, Gridfinity Rebuilt at 4.75 mm. A box stands with its feet on the socket floor or, in a shallow baseplate, on
# the surface below. In both, the gap between its underside and the ridges is 0.6 mm: this 0.25 mm straight, the 0.1 mm
# by which the standard foot is higher than the standard socket, and the 0.25 mm of RIDGE_CUT_DEPTH.
FOOT_STRAIGHT_HEIGHT = 0.25
FOOT_PROFILE: Profile = [
    (0.0, 2.95),
    (0.8, 2.15),
    (2.6, 2.15),
    (STANDARD_FOOT_HEIGHT, 0.0),
    (STANDARD_FOOT_HEIGHT + FOOT_STRAIGHT_HEIGHT, 0.0),
]
# As in the baseplate profile drawing of github.com/Stu142/Gridfinity-Documentation. The heights start at the socket
# floor or, in a shallow baseplate, at the surface below. At nominal size the feet of a box stand on that floor or
# surface, and the chamfers of foot and socket stay 0.35 mm apart, measured vertically.
SOCKET_PROFILE: Profile = [(0.0, 2.85), (0.7, 2.15), (2.5, 2.15), (4.65, 0.0)]
SOCKET_CORNER_RADIUS = 4.0
# Z is above the rim. The first point is the ledge, the lip's lower edge.
LIP_PROFILE: Profile = [(-1.2, 2.6), (0.0, 2.6), (0.7, 1.9), (2.5, 1.9), (4.4, 0.0)]
# Cut off the top of the standard lip profile. The chamfer there is at 45 degrees, so the lip ends in a flat land as
# wide as the cut. cq-gridfinity ends its lip at the same 3.8 mm above the rim. The next box rests on the chamfers below
# the land, so the stacking height does not depend on the cut.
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

# Baseplate. The dovetail connectors follow GridFlock's edge puzzle defaults.
DEFAULT_AREA_MARGIN = 0.5  # How much smaller than its area the baseplate is, in total.
DEFAULT_BASEPLATE_FLOOR = "solid"
PRINTER_MARGIN_PER_SIDE = 2.0  # Also holds the connectors, which stick out on one side.
# A size that differs from a whole number of cells by no more than this, above or below, counts as that whole number,
# because the difference is floating-point noise.
LEFTOVER_TOLERANCE = 1e-6
BASE_HEIGHT = 2.85  # Of the socket floor, without magnets.
MAGNET_FLOOR_THICKNESS = 1.0
# Cut off the top of the standard socket profile, so that each ridge ends in a flat land. The 0.5 mm between two cells
# takes one extrusion line. Deeper than the 0.10 mm of cq-gridfinity. FOOT_STRAIGHT_HEIGHT explains the gap above the
# ridges.
RIDGE_CUT_DEPTH = 0.25
# To the top of a tile, from the socket floor or, in a shallow baseplate, from the surface below. So it is also the full
# height of the shallow frame.
SOCKET_DEPTH = SOCKET_PROFILE[-1][0] - RIDGE_CUT_DEPTH
# The socket floor starts 2.85 mm from the cell edge, so this leaves a 3.15 mm wide ring of floor. A foot rests on
# 2.8 mm of it.
OPENING_FROM_CELL_EDGE = 6.0
MAGNET_PAD_SIZE = 13.0  # Solid square in each corner of a cell.
DOVETAIL_NECK_DEPTH = 1.2  # Depth is across the seam, width along it.
DOVETAIL_NECK_WIDTH = 3.0
DOVETAIL_HEAD_DEPTH = 2.5
DOVETAIL_HEAD_WIDTH = 10.0
DOVETAIL_ROOT_DEPTH = 0.5  # From the grid line into the dovetail's own tile, to join it.
MIN_FLOOR_THICKNESS_ABOVE_SLOT = 0.6  # Three 0.2 mm layers.
DOVETAIL_SLOT_HEIGHT = BASE_HEIGHT - MIN_FLOOR_THICKNESS_ABOVE_SLOT
# From GridFlock. Not a named fit, because it is a gap on one side only, under the bridged ceiling of the slot.
DOVETAIL_TOP_GAP = 0.25
DOVETAIL_HEIGHT = DOVETAIL_SLOT_HEIGHT - DOVETAIL_TOP_GAP
DOVETAIL_CLEARANCE_PER_SIDE = 0.15  # GridFlock's default, so not a named fit.
# The default plate edge clearance of FusionGridfinityGenerator. Not a named fit, because it sets a gap between the
# facing edges of joined tiles, not the clearance of one part that goes into another.
TILE_SEAM_CLEARANCE_PER_SIDE = 0.05
# The guidance pins on a seam between two shallow tiles, and the slots that they go into. Half a ridge is too narrow
# for a dovetail.
PIN_WIDTH = 5.0  # Along the seam.
PIN_HEIGHT = 0.6  # Three 0.2 mm layers.
PIN_REACH = 1.0  # Past the grid line. It leaves 0.85 mm, about two lines, beside a slot.
PIN_ROOT_DEPTH = 0.5  # From the grid line into the pin's own tile, to join it.
PIN_TIP_CHAMFER = 0.4  # Of the two tip corners, in plan.
# Not the push_together fit, because all pins of a seam go in at once.
PIN_CLEARANCE_PER_SIDE = 0.15
PIN_SLOT_EXTRA_DEPTH = 0.3  # So that a pin's tip never holds the tiles further apart than the gap between them.
# Not a named fit, because it is a gap on one side only, under the bridged ceiling of the slot.
PIN_TOP_GAP = 0.4
PIN_SLOT_HEIGHT = PIN_HEIGHT + PIN_TOP_GAP

# Box.
FINE_NOZZLE_DIAMETER = 0.2
STANDARD_NOZZLE_DIAMETER = 0.4
DEFAULT_NOZZLE_DIAMETER = STANDARD_NOZZLE_DIAMETER
DEFAULT_WALL_THICKNESS = 1.2  # Three lines of a 0.4 mm nozzle.
MIN_WALL_THICKNESS = 0.8  # Two lines of a 0.4 mm nozzle.
MAX_WALL_THICKNESS = 2.0
FLOOR_TOP_Z = 6.0
FLOOR_FILLET_RADIUS = 3.5
FLOOR_FILLET_TOP_Z = FLOOR_TOP_Z + FLOOR_FILLET_RADIUS  # Where the rounding of the floor ends.
# The corner is 0.25 mm rounder than the fillet, because the floor fillet runs round a corner only when the corner is
# rounder than the fillet. At equal radii the floor's corner shrinks to a point, which meshes with open edges.
MIN_CAVITY_CORNER_RADIUS = FLOOR_FILLET_RADIUS + 0.25

# Label shelf.
DEFAULT_SHELF_DEPTH = 12.0  # From the inner face of a wall of default thickness, whatever the box's own wall.
SHELF_FRONT_HEIGHT = 1.6
SHELF_UNDERSIDE_ANGLE = 45.0  # From horizontal, so it prints without supports.
# A ratio, not a length in mm: the height that the underside drops per mm of shelf depth.
SHELF_UNDERSIDE_SLOPE = math.tan(math.radians(SHELF_UNDERSIDE_ANGLE))
SHELF_BELOW_RIM = 1.2
INSERT_SHELF_BELOW_LEDGE = 0.2  # For a shelf that holds a label insert.
# A number of decimals, not a length in mm. A smaller difference counts as floating-point noise when a shelf is compared
# with its limits.
SHELF_COMPARISON_DECIMALS = 6
# A count of steps per mm, not a length in mm. A message rounds the deepest shelf_depth down to such a step.
SHELF_DEPTH_STEPS_PER_MM = 10
# An inlay shelf under the stacking lip needs about 7.3 mm for capitals of MIN_TEXT_HEIGHT, and a shelf for a label
# insert needs about 8.6 mm for the same text. The one value still decides correctly for both styles: a 2 unit box
# allows a shelf of only 5.2 mm for an inlay and 5.0 mm for an insert, and a 3 unit box allows 12.2 and 12.0 mm, so no
# height gives a depth between the two needs. The limit applies to the depth that the height of a box allows, not to the
# shelf_depth option. A box whose height allows only a shallower shelf takes none.
MIN_SHELF_DEPTH_FOR_TEXT = 7.5

# Label insert. It goes into a pocket that ends at the lip's ledge. Ribs on the pocket's front and back walls click
# into grooves along the label's front and back edges. Its two short sides have no groove. The label prints face down
# at 0.08 mm layers with a first layer of 0.16 mm, and the box prints at 0.2 mm layers. The heights of the grooves and
# of the ribs follow from those layers. The label fills the finger notch in the shelf's front and is lifted out by that
# tab.
LABEL_LAYER_HEIGHT = 0.08
LABEL_FIRST_LAYER_HEIGHT = 0.16
BOX_LAYER_HEIGHT = 0.2
LABEL_THICKNESS = LABEL_FIRST_LAYER_HEIGHT + 15 * LABEL_LAYER_HEIGHT
# Below the shelf top. It is more than LABEL_THICKNESS, because a printed label rests on the pocket floor with its face
# 0.04 mm below the shelf top.
POCKET_DEPTH = 7 * BOX_LAYER_HEIGHT
LABEL_FRONT_CORNER_RADIUS = 1.0
LABEL_BACK_CORNER_RADIUS = 2.0
# Not a named fit, because the snap-in label needs its own clearance. Its test print is examples/test_label_insert.toml.
LABEL_WIDTH_CLEARANCE_PER_SIDE = 0.12
# Smaller than in the width, because the label is pushed against the back wall when it goes in, and the clearance of
# both sides is then at the front ribs.
LABEL_LENGTH_CLEARANCE_PER_SIDE = 0.08
# PETG has less clearance, because label inserts always print in PLA, and a PLA label sits looser in a PETG pocket than
# in a PLA pocket of the same size. The whole difference is at the front wall.
POCKET_LENGTH_CLEARANCE_PER_SIDE = {
    Filament.PLA: PocketClearance(front=LABEL_LENGTH_CLEARANCE_PER_SIDE, back=LABEL_LENGTH_CLEARANCE_PER_SIDE),
    Filament.PETG: PocketClearance(front=0.0, back=LABEL_LENGTH_CLEARANCE_PER_SIDE),
}
POCKET_FRONT_WALL_THICKNESS = 1.2
POCKET_SIDE_WALL_THICKNESS = 1.5
# Does not follow nozzle_diameter, so that a label insert has the same size for both nozzles. Lines of 0.4 mm are also
# whole lines of a 0.2 mm nozzle.
LABEL_LINE_WIDTH = 0.4
# From both sides of the box, whatever its own wall, so that a label fits boxes of every wall thickness.
BOX_WIDTH_BESIDE_LABEL = 2 * (DEFAULT_WALL_THICKNESS + POCKET_SIDE_WALL_THICKNESS + LABEL_WIDTH_CLEARANCE_PER_SIDE)
# The label of a box 2 cells wide, in whole lines. Wider boxes take the same label, because a wider one is harder to get
# in.
MAX_LABEL_WIDTH = (
    round((2 * CELL_SIZE - 2 * BOX_CLEARANCE_PER_SIDE - BOX_WIDTH_BESIDE_LABEL) / LABEL_LINE_WIDTH) * LABEL_LINE_WIDTH
)
TAB_WIDTH = 19 * LABEL_LINE_WIDTH
# Not a named fit, because the snap-in label's tab needs its own clearance. Its test print is
# examples/test_label_insert.toml.
TAB_CLEARANCE_PER_SIDE = 0.18
NOTCH_WIDTH = TAB_WIDTH + 2 * TAB_CLEARANCE_PER_SIDE
FRONT_RIB_REACH = RibReach(catch=0.3, step=0.06)
BACK_RIB_REACH = RibReach(catch=0.2)
# The slicer cuts each layer at its middle height. A face this far above a layer boundary is clear of the middles, so a
# rib prints in exactly the layers between its faces.
RIB_ABOVE_LAYER_BOUNDARY = 0.05
RIB_STEP_BOTTOM_ABOVE_POCKET_FLOOR = 2 * BOX_LAYER_HEIGHT + RIB_ABOVE_LAYER_BOUNDARY
RIB_CATCH_BOTTOM_ABOVE_POCKET_FLOOR = 3 * BOX_LAYER_HEIGHT + RIB_ABOVE_LAYER_BOUNDARY
RIB_CATCH_TOP_ABOVE_POCKET_FLOOR = 5 * BOX_LAYER_HEIGHT + RIB_ABOVE_LAYER_BOUNDARY
MAX_FRONT_RIB_WIDTH = 18.0  # Of each of the two front ribs, one on each side of the finger notch.
MIN_FRONT_RIB_END_MARGIN = 0.5  # From the end of a front rib to the nearest corner of the pocket or the finger notch.
# From each end of the label to the end of the back rib. The overhang starts well after the rounded corner, which leaves
# room for the drop that prints at the end of the rib.
BACK_RIB_END_MARGIN = 4.0
# The reach of a rib grows from nothing to its full value over this much of its width at each end, so that the overhang
# starts gradually.
RIB_TAPER_WIDTH = 1.0
RIB_ROOT_DEPTH = 0.1  # Inside the wall, to join it.
# The thickness of the label's front and back lips, from its underside to a groove. A lip is thinner at its edge than at
# its root, next to the body of the label. A groove therefore has a smaller depth just above the edge thickness and its
# full depth from the root thickness up. Depth is measured inward from the label's edge.
LABEL_LIP_EDGE_THICKNESS = 6 * LABEL_LAYER_HEIGHT
LABEL_LIP_ROOT_THICKNESS = 7 * LABEL_LAYER_HEIGHT
GROOVE_TOP_ABOVE_LABEL_BOTTOM = 13 * LABEL_LAYER_HEIGHT
FRONT_GROOVE_DEPTH_AT_LIP_EDGE = 0.2
FRONT_GROOVE_DEPTH_AT_LIP_ROOT = 0.26
BACK_GROOVE_DEPTH_AT_LIP_EDGE = 0.22
BACK_GROOVE_DEPTH_AT_LIP_ROOT = 0.3
LABEL_LOWER_EDGE_CHAMFER = 0.12  # At 45 degrees, so the label's front and back lips slide over the ribs.
TAB_KEEP_OUT = 0.01  # Keeps the grooves and the chamfer from leaving a skin on the tab.

# Label text.
# Of the capitals. At 5 mm the font's vertical strokes are 1.0 mm wide and its horizontal strokes about 0.8 mm.
DEFAULT_TEXT_HEIGHT = 5.0
# At 3 mm the font's vertical strokes are 0.6 mm wide and its horizontal strokes about 0.5 mm.
MIN_TEXT_HEIGHT = 3.0
SHELF_TEXT_DEPTH = 0.6  # Three layers of 0.2 mm.
INSERT_TEXT_DEPTH = LABEL_FIRST_LAYER_HEIGHT + 2 * LABEL_LAYER_HEIGHT
SHELF_TEXT_SIDE_MARGIN = 2.0  # From the box walls.
# From the ends of the label insert, which stand clear of the box walls. It leaves at least two 0.4 mm lines of label
# beside the text, measured from left to right.
INSERT_TEXT_SIDE_MARGIN = 1.1
INSERT_TEXT_FRONT_MARGIN = 1.4  # From the front edge of the label insert.
TEXT_MARGIN = 1.0  # Above the capitals and below the descenders.

# Label symbols.
SYMBOL_HEIGHT_RATIO = 1.15  # Of the text height.
SYMBOL_GAP_RATIO = 0.2  # Of the text height, between a symbol and the text next to it.
SYMBOL_SHANK_OVERLAP = 0.1  # How far the shank of a screw reaches into its head to join it.
SYMBOL_HEX_FACE_GAP = 0.4  # The lines between the faces of a hex head.

# Painted seam.
SEAM_STRIP_WIDTH_PER_SIDE = 0.3
SEAM_STRIP_LENGTH = 8.0  # From the corner, so the strip does not reach the far end of the diagonal.
