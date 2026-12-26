"""Every dimension in mm, unless its comment says otherwise."""

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# Shared by every part of the system.
CELL_SIZE = 50.0
HALF_CELL_SIZE = CELL_SIZE / 2
HEIGHT_UNIT = 20.0
CELL_CORNER_RADIUS = 5.0  # At the lines of an area. An outline inset from them has this radius minus the inset.
LAYER_HEIGHT = 0.2  # Of the print. Heights that have to fall between two layers are whole multiples of it.

# Frame.
DEFAULT_AREA_CLEARANCE = 0.5  # How much smaller than its area the frame is, in total.
DEFAULT_CORNERS = "rounded"
# A size that differs from a whole number of cells by no more than this, above or below, counts as that whole number,
# because the difference is floating-point noise.
LEFTOVER_TOLERANCE = 1e-6
# A piece that is longer than the reach of the nozzle by no more than this still fits, because the difference is
# floating-point noise.
REACH_TOLERANCE = 1e-6
# The guidance pins of a joint between two pieces of the frame, and the slots that they go into.
PIN_WIDTH = 5.0  # Along the joint.
PIN_HEIGHT = 3 * LAYER_HEIGHT
PIN_LENGTH = 1.2  # Past the joint face.
PIN_ROOT_DEPTH = 0.5  # How far a pin runs back into its own ridge, so that the two join into one body.
PIN_TIP_CHAMFER = 0.4  # Of the two tip corners, in plan.
PIN_FROM_JOINT_END = CELL_SIZE / 4  # To the middle of the pin.
# Not a named fit, because it leaves room for glue.
PIN_CLEARANCE_PER_SIDE = 0.15
SLOT_EXTRA_DEPTH = 0.3  # How much deeper a slot is than its pin reaches, so that the joint faces close.
SLOT_HEIGHT = PIN_HEIGHT + 2 * LAYER_HEIGHT  # Two layers stay free above a pin.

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
# Added to both clearances above on a side of a foot in a groove. The outer edge normally positions and carries a box,
# so the middle keeps more space. Where no rim or ridge is at the outer edge, the grooves do so, and this value then
# affects how low the box sits in a stack and how far it can shift in the frame.
GROOVE_MARGIN_PER_SIDE = 0.2
# Of a ridge of the frame, and of a rim above the height units of its box. Both go into the grooves of a box.
RIM_AND_RIDGE_HEIGHT = 3.0
# Added to the height of a rim. A positive value raises the box above. Only multiples of the 0.2 mm layer height keep
# the layers in phase.
SEAT_HEIGHT_CORRECTION = 0.0
GROOVE_CEILING_Z = RIM_AND_RIDGE_HEIGHT + 2 * LAYER_HEIGHT  # Two layers stay free above a ridge or a rim.
# The outer edge of a box is one 45 degree chamfer from the flat underside to the body.
FOOT_BOTTOM_INSET = RIM_INNER_INSET + SEAT_CLEARANCE_PER_SIDE + RIM_AND_RIDGE_HEIGHT
FOOT_TOP_INSET = FOOT_BOTTOM_INSET - GROOVE_CEILING_Z
BODY_BOTTOM_Z = FOOT_BOTTOM_INSET - BOX_CLEARANCE_PER_SIDE  # Where the chamfer of the outer edge ends.
RIDGE_BOTTOM_INSET = FOOT_BOTTOM_INSET - FRAME_CLEARANCE_PER_SIDE  # Where the 45 degree side would reach the plate.
RIDGE_TOP_INSET = RIDGE_BOTTOM_INSET - RIM_AND_RIDGE_HEIGHT
# Of each side of a ridge, from the plate up to the 45 degree side. It leaves no thin edge at the plate, which would
# print badly and lift.
RIDGE_VERTICAL_FACE_HEIGHT = 2 * LAYER_HEIGHT

# Box size.
BOX_CELLS_STEP = HALF_CELL_SIZE / CELL_SIZE  # In cells.
MIN_BOX_CELLS = BOX_CELLS_STEP

# Box floor and walls.
FOOT_FLOOR_THICKNESS = 5 * LAYER_HEIGHT  # Below a hollow of a ribbed floor.
GROOVE_FLOOR_THICKNESS = 4 * LAYER_HEIGHT  # From a groove ceiling to the floor top.
FLOOR_TOP_Z = GROOVE_CEILING_Z + GROOVE_FLOOR_THICKNESS  # Of the flat floor and of the ribs.
DEFAULT_FLOOR = "flat"
# The width and height of the 45 degree chamfer from a floor up to the wall. It is the depth of a hollow, so that the
# chamfer of a hollow ends at the rib tops. On the flat floor the change to the wall is then gradual, which is intended
# to avoid a visible line on the outside where the walls start.
FLOOR_CHAMFER = FLOOR_TOP_Z - FOOT_FLOOR_THICKNESS
# The horizontal distance from the outside of a foot to its hollow along the straight sides of the grooves, which is
# three lines of a 0.4 mm nozzle. The outer sides are thicker. The corners where grooves cross are thinner: 0.91 mm with
# 1.2 mm walls and 1.08 mm with 0.8 mm walls.
FOOT_SIDE_THICKNESS = 1.2
THIN_WALL_THICKNESS = 0.8
THICK_WALL_THICKNESS = 1.2
DEFAULT_WALL_THICKNESS = THICK_WALL_THICKNESS
