"""Every dimension in mm, unless its comment says otherwise."""

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# Shared by every part of the system.
CELL_SIZE = 50.0
HALF_CELL_SIZE = CELL_SIZE / 2
HEIGHT_UNIT = 20.0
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
# A longer pin needs a deeper slot, which leaves less plastic to the side of the ridge.
PIN_REACH = 0.9
PIN_ROOT_DEPTH = 0.5  # How far a pin runs back into its own ridge, so that the two join into one body.
PIN_TIP_CHAMFER = 0.4  # Of the two tip corners, in plan.
PIN_CENTRE_FROM_JOINT_END = CELL_SIZE / 4
# Not a named fit, because it leaves room for glue.
PIN_CLEARANCE_PER_SIDE = 0.15
PIN_SLOT_EXTRA_DEPTH = 0.3  # How much deeper a slot is than its pin reaches, so that the joint faces close.
PIN_SLOT_HEIGHT = PIN_HEIGHT + 2 * LAYER_HEIGHT  # Two layers stay free above a pin.

# The corner radii of the outlines, each the same at every height. The outside one is 0.7 mm larger than the inside one,
# so that a wall is thin enough on the diagonal of a corner for Arachne to print it as whole loops. With a difference of
# 0.5 mm, the 1.2 mm wall still has separate pieces in its corners. With 0.8 mm, the 0.8 mm wall would be no thicker on
# the diagonal than on its sides, and the top of the rim only 0.23 mm.
OUTSIDE_CORNER_RADIUS = 1.3  # Of the outer edge of a box and of the frame.
INSIDE_CORNER_RADIUS = 0.6  # Of the cavity, rim and hollows of a box and of the openings of the frame.
FOOT_GROOVE_CORNER_RADIUS = 0.9  # Of a corner of a foot with at least one side at a groove.

# The fit of a box in the frame and on another box. Insets are horizontal distances from the lines of an area: the cell
# lines for the outer edge and walls of a box and for the frame, and the cell lines and half cell lines of a Footprint
# for a foot or a hollow.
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
FRAME_CLEARANCE_PER_SIDE = 0.15
# Added to both clearances above on a side of a foot in a groove. The straight sides of the outer edge normally
# position and carry a box, so the grooves in the middle keep more space. Where no rim or ridge is at the outer edge,
# the grooves do so, and this value then affects how low the box sits in a stack and how far it can shift in the frame.
GROOVE_EXTRA_CLEARANCE_PER_SIDE = 0.1
# Of a ridge of the frame, and of a rim above the height units of its box. Both go into the grooves of a box.
RIM_AND_RIDGE_HEIGHT = 12 * LAYER_HEIGHT
# Added to the height of a rim. A positive value raises the box above. Only multiples of the 0.2 mm layer height keep
# the layers in phase.
SEAT_HEIGHT_CORRECTION = 0.0
# The straight sides of the outer edge of a box are one 45 degree chamfer from the flat underside to the body.
FOOT_BOTTOM_INSET = RIM_INNER_INSET + SEAT_CLEARANCE_PER_SIDE + RIM_AND_RIDGE_HEIGHT
BOX_BODY_BOTTOM_Z = FOOT_BOTTOM_INSET - BOX_CLEARANCE_PER_SIDE  # Where the chamfer of the outer edge ends.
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
GROOVE_ROOF_Z = 14 * LAYER_HEIGHT  # The flat top of a groove, on a layer line so that it prints as a bridge.
FLAT_FLOOR_TOP_Z = 19 * LAYER_HEIGHT
FOOT_FLOOR_THICKNESS = 6 * LAYER_HEIGHT  # Below a hollow of a ribbed floor.
DEFAULT_FLOOR = "flat"
# A bevel goes from a floor up to the walls and, in the hollows of a ribbed floor, also to the ribs. On the flat floor
# it makes the change to the wall gradual, which is intended to avoid a visible line on the outside where the walls
# start.
DEFAULT_FLAT_FLOOR_BEVEL = "curved"
DEFAULT_RIBBED_FLOOR_BEVEL = "straight"
# Also the radius of each arc of the curved bevel that starts level with a floor, at a wall or at a rib.
BEVEL_HEIGHT = 15 * LAYER_HEIGHT
RIB_TOP_Z = FOOT_FLOOR_THICKNESS + BEVEL_HEIGHT
# The top of a rib over a groove: flat with the straight bevel and round with the curved one. A narrower rib leaves the
# bridge lines over the groove without support on the feet.
STRAIGHT_RIB_TOP_HALF_WIDTH = 0.65
CURVED_RIB_TOP_RADIUS = 1.55
# At the very top of a round rib, so that two hollows do not meet in a line of no width.
MIN_CURVED_RIB_HALF_WIDTH = 0.02
# Of the plastic between the curved bevel and the outer chamfer of the box, at right angles to the chamfer. Where a
# quarter circle would leave less, the middle of the curve is a 45 degree line at this distance.
MIN_CURVED_BEVEL_THICKNESS = 0.85
# Straight segments that follow a quarter circle of the curved bevel, and other arcs in steps of the same angle. They
# stay within 0.01 mm of their arc. An even count puts a point at 45 degrees, where an arc meets a 45 degree line.
CURVED_BEVEL_SEGMENT_COUNT = 10
# Heights of a hollow that are closer than this would make sliver layers, which are fragile and slow to build.
HEIGHT_MERGE_TOLERANCE = 0.005
THIN_WALL_THICKNESS = 0.8
THICK_WALL_THICKNESS = 1.2
DEFAULT_WALL_THICKNESS = THICK_WALL_THICKNESS

# Painted seam. Bambu Studio also uses paint up to 0.42 mm away, one outer wall line.
# How far below the rim the lines up the two walls end. The rim is so narrow at its top that paint on one wall can also
# mark the other: with the line of the inside wall 0.4 mm below the rim, the seam of the outside wall moves on the top
# two layers. As sliced with Arachne, 0.2 mm layers and 0.42 mm outer wall lines, these values keep the seams of both
# walls at their corners on boxes of 1 unit. The seam of the outside wall still moves on the top layer of a box of
# 6 units. With the Classic wall generator, the wall seams stay at their corners below the top layer of the rim. On that
# layer, Classic prints no loop round the box. It prints each side of the rim as its own closed loop with its own start,
# so the layer has starts at several corners.
OUTSIDE_WALL_SEAM_END_BELOW_RIM = 0.65
INSIDE_WALL_SEAM_END_BELOW_RIM = 0.65
# Where the seam of a foot ends when it does not run on up the outside wall. Found by slicing: paint that ends a layer
# below the groove roof also marks the outside wall near groove ends, and paint that ends 0.8 mm below it leaves the top
# layer of a foot further from its corner.
FOOT_SEAM_END_Z = GROOVE_ROOF_Z - 3 * LAYER_HEIGHT
# Where the seam of a hollow ends when it does not run on up the corner of the cavity. Found by slicing: with the curved
# bevel, paint that ends 0.1 mm lower leaves the top layer of a hollow at a wall more than 0.7 mm from its corner, and
# paint that ends 0.4 mm higher moves the seam of the inside wall on the first layer above the ribs. This value does not
# keep every seam of a hollow at its corner: as sliced with Arachne, the seam of one hollow in a widened ribbed box with
# 0.8 mm walls and the curved bevel moves to another corner on the top layer of the hollow.
HOLLOW_SEAM_END_Z = RIB_TOP_Z - 2 * LAYER_HEIGHT
