"""Every dimension in mm, unless its comment says otherwise."""

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# Shared by every part of the system.
CELL_SIZE = 50.0
HALF_CELL_SIZE = CELL_SIZE / 2
HEIGHT_UNIT = 20.0
# At the lines of an area. An outline inset from them has this radius minus the inset, but never less than
# MIN_OUTLINE_CORNER_RADIUS. A ProfilePoint can add an extra radius to it.
CELL_CORNER_RADIUS = 4.4
# It keeps the same eight edges in an outline that is inset further than the cell corner radius, so that a loft to
# another outline closes. It is too small to matter in print.
MIN_OUTLINE_CORNER_RADIUS = 0.1
LAYER_HEIGHT = 0.2  # Of the print. Heights that have to fall between two layers are whole multiples of it.

# Frame.
DEFAULT_AREA_MARGIN = 0.5  # How much smaller than its area the frame is, in total.
DEFAULT_CORNERS = "rounded"
# A size that differs from a whole number of cells by no more than this, above or below, counts as that whole number,
# because the difference is floating-point noise.
LEFTOVER_TOLERANCE = 1e-6
# A piece that is longer than the reach of the nozzle by no more than this still fits, because the difference is
# floating-point noise.
NOZZLE_REACH_TOLERANCE = 1e-6
# The guidance pins of a joint between two pieces of the frame, and the slots that they go into.
PIN_WIDTH = 5.0  # Along the joint.
PIN_HEIGHT = 3 * LAYER_HEIGHT
# A longer pin needs a slot that nearly breaks through the side of the ridge.
PIN_REACH = 0.9
PIN_ROOT_DEPTH = 0.5  # How far a pin runs back into its own ridge, so that the two join into one body.
PIN_TIP_CHAMFER = 0.4  # Of the two tip corners, in plan.
PIN_CENTRE_FROM_JOINT_END = CELL_SIZE / 4
# Not a named fit, because it leaves room for glue.
PIN_CLEARANCE_PER_SIDE = 0.15
PIN_SLOT_EXTRA_DEPTH = 0.3  # How much deeper a slot is than its pin reaches, so that the joint faces close.
PIN_SLOT_HEIGHT = PIN_HEIGHT + 2 * LAYER_HEIGHT  # Two layers stay free above a pin.

# The fit of a box in the frame and on another box. Insets are horizontal distances from the lines of an area: the cell
# lines for the outer edge and walls of a box and for the frame, and the lines of a Footprint for a foot or a hollow. A
# footprint line stays on the cell line at the outer edge of a box and is off the middle of the groove on a groove side.
RIM_WIDTH = 0.4  # Of the blunt top of a rim.
# The space between the body of a box and its cell line, so two neighbours have twice this between them. Not a named
# fit, because the insets of the rim and the foot are calculated from it, so a corrected fit in hardware/fits.toml must
# not move it.
BOX_CLEARANCE_PER_SIDE = 0.15
RIM_INNER_INSET = BOX_CLEARANCE_PER_SIDE + RIM_WIDTH
# Between a side of a foot at the outer edge of a box and the rim chamfer of a box below. Both print as steps, which
# overlap by the layer height minus this clearance, so the upper box stands on them. Not a named fit, because it also
# sets the insets of the foot, so a corrected fit in hardware/fits.toml must not move it.
SEAT_CLEARANCE_PER_SIDE = 0.1
# Between a side of a foot at the outer edge of a box and a ridge of the frame. Not a named fit, because it also sets
# the insets of the ridges, so a corrected fit in hardware/fits.toml must not move it.
FRAME_CLEARANCE_PER_SIDE = 0.35
# Added to both clearances above on a side of a foot in a groove. The straight sides of the outer edge normally
# position and carry a box, so the grooves in the middle keep more space. Where no rim or ridge is at the outer edge,
# the grooves do so, and this value then affects how low the box sits in a stack and how far it can shift in the frame.
GROOVE_EXTRA_CLEARANCE_PER_SIDE = 0.2
# Of a ridge of the frame, and of a rim above the height units of its box. Both go into the grooves of a box.
RIM_AND_RIDGE_HEIGHT = 12 * LAYER_HEIGHT
# Added to the height of a rim. A positive value raises the box above. Only multiples of the 0.2 mm layer height keep
# the layers in phase.
SEAT_HEIGHT_CORRECTION = 0.0
# The straight sides of the outer edge of a box are one 45 degree chamfer from the flat underside to the body.
FOOT_BOTTOM_INSET = RIM_INNER_INSET + SEAT_CLEARANCE_PER_SIDE + RIM_AND_RIDGE_HEIGHT
BOX_BODY_BOTTOM_Z = FOOT_BOTTOM_INSET - BOX_CLEARANCE_PER_SIDE  # Where the chamfer of the outer edge ends.
# Added to the corner radius of the outer edge at the four outer corners of a box, from the underside of the box up to
# RIM_AND_RIDGE_HEIGHT above it. One sloped step above that returns to the corner of the body. Straight sides print more
# accurately than rounded corners, so the sides must carry a stack and the corners must not touch the rim below. This
# adds about 0.2 mm of clearance along the diagonal, which makes 0.3 mm to the rim chamfer below.
FOOT_OUTER_CORNER_EXTRA_RADIUS = 0.5
# Where the 45 degree side would reach the plate.
RIDGE_SLOPE_INSET_AT_PLATE = FOOT_BOTTOM_INSET - FRAME_CLEARANCE_PER_SIDE
RIDGE_TOP_INSET = RIDGE_SLOPE_INSET_AT_PLATE - RIM_AND_RIDGE_HEIGHT
# Of each side of a ridge, from the plate up to the 45 degree side. It leaves no thin edge at the plate, which would
# print badly and lift.
RIDGE_VERTICAL_FACE_HEIGHT = 2 * LAYER_HEIGHT

# Box size.
BOX_CELLS_STEP = HALF_CELL_SIZE / CELL_SIZE  # In cells.
MIN_BOX_CELLS = BOX_CELLS_STEP

# Box floor and walls.
FOOT_FLOOR_THICKNESS = 5 * LAYER_HEIGHT  # Below a hollow of a ribbed floor.
# Of the flat floor and of the ribs. It lies above the highest point of the grooves, which is where they cross, at about
# 5.16 mm.
FLOOR_TOP_Z = 30 * LAYER_HEIGHT
DEFAULT_FLOOR = "flat"
# A bevel goes from a floor up to the walls and, in the hollows of a ribbed floor, also to the ribs. On the flat floor
# it makes the change to the wall gradual, which is intended to avoid a visible line on the outside where the walls
# start.
DEFAULT_BEVEL = "curved"
# The width and height of the straight bevel, which is at 45 degrees. It also positions the hollows of a ribbed floor
# with the curved bevel, so that the faces of the ribs and walls are the same with both.
FLOOR_STRAIGHT_BEVEL_HEIGHT = 13 * LAYER_HEIGHT
# Of the quarter circle of the curved bevel. It keeps the plastic along the grooves about as thick as the straight bevel
# does.
FLOOR_CURVED_BEVEL_RADIUS = 22 * LAYER_HEIGHT
# Straight segments that follow the quarter circle. They stay within 0.01 mm of it, on the side of thicker plastic.
FLOOR_CURVED_BEVEL_SEGMENT_COUNT = 12
# The horizontal distance from the outside of a foot to its hollow along the straight sides of the grooves. With the
# straight bevel, this distance is three lines of a 0.4 mm nozzle. The outer sides are thicker. The corners where
# grooves cross are thinner, also as horizontal distances with the straight bevel: 0.91 mm with 1.2 mm walls and 1.08 mm
# with 0.8 mm walls.
FOOT_SIDE_THICKNESS = 1.2
THIN_WALL_THICKNESS = 0.8
THICK_WALL_THICKNESS = 1.2
DEFAULT_WALL_THICKNESS = THICK_WALL_THICKNESS

# Painted seam. Bambu Studio also uses paint up to 0.42 mm away, one outer wall line.
# How far below the rim the lines up the two walls end. The rim is so narrow at its top that paint on one wall also
# marks the other on the top layer, which moves that wall's seam there. Found by slicing with 0.2 mm layers and 0.42 mm
# outer wall lines, where 0.05 mm more or less can already move a seam.
OUTSIDE_WALL_SEAM_END_BELOW_RIM = 0.65
INSIDE_WALL_SEAM_END_BELOW_RIM = 2 * LAYER_HEIGHT
# Where the seam of a foot ends when it does not run on up the back wall. Neighbouring feet meet at about 3.25 mm, and
# paint nearer to that height would also mark the facing foot.
FOOT_SEAM_END_Z = BOX_BODY_BOTTOM_Z - LAYER_HEIGHT
# Where the seam of a hollow ends when it does not run on up the front wall. Higher paint would also mark the first
# layer above the ribs, which has only the seam of the inside wall.
HOLLOW_SEAM_END_BELOW_RIBS = 0.5
HOLLOW_SEAM_END_Z = FLOOR_TOP_Z - HOLLOW_SEAM_END_BELOW_RIBS
