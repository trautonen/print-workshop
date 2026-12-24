"""Every dimension in mm, unless its comment says otherwise."""

BLOCK_WIDTH = 118.0  # Chosen. All blocks share this width.
BLOCK_LENGTH = 26.0  # Chosen.
BLOCK_CORNER_RADIUS = 3.0  # Chosen.
CUT_OVERSHOOT = 1.0  # Chosen. How far a cut passes the surface it cuts, so that no skin remains.

TEXT_HEIGHT = 3.2  # Chosen. Strokes are 0.65 mm wide.
TEXT_DEPTH = 0.6  # Chosen. Three layers of 0.2 mm.
FRONT_TEXT_Y = -9.0  # Chosen.
BACK_TEXT_Y = 9.5  # Chosen.

LID_THICKNESS = 6.0  # Chosen. Leaves 3.1 mm under the deepest recess.
BASE_THICKNESS = 13.0  # Chosen. Covers the tip of the longest screw.
LID_TOP_Z = BASE_THICKNESS + LID_THICKNESS
SCREW_SPACING = 19.0  # Chosen.
NUT_SEAT = 11.0  # Chosen. From the top of the lid. Leaves 5 mm of the base between the nut and the lid.

GAUGE_HEIGHT = 16.0  # Chosen.
GAUGE_CENTRE_Y = 45.0  # Chosen.
FEATURE_Y = 3.0  # Chosen. From the centre of the gauge block.

PIN_WIDTH = 5.3  # Chosen.
PIN_CORNER_RADIUS = 1.0  # Chosen. More than the chamfer at the tip.
PIN_LENGTH = 8.0  # Chosen.
PIN_ROOT_FLARE = 1.0  # Chosen. The root is wider on each side, because pins break there.
PIN_HANDLE_WIDTH = 14.0  # Chosen.
PIN_HANDLE_HEIGHT = 8.0  # Chosen.
PIN_HANDLE_CORNER_RADIUS = 2.0  # Chosen.
PIN_HOLE_EXTRA_DEPTH = 0.5  # Chosen.
PIN_CENTRE_X = -43.0  # Chosen.

SD_CARD_WIDTH = 24.0  # From the SD Association specification.
SD_CARD_THICKNESS = 2.1  # From the SD Association specification.
SD_SLOT_DEPTH = 12.0  # Chosen.
SD_CENTRE_X = -12.0  # Chosen.

SLIDER_WIDTH = 9.0  # Chosen.
SLIDER_HEIGHT = 15.0  # Chosen.
SLIDER_CORNER_RADIUS = 1.0  # Chosen.
SLIDER_CENTRE_X = 16.0  # Chosen.

HINGE_PIN_DIAMETER = 5.0  # Chosen.
HINGE_PIN_HEAD_DIAMETER = 8.0  # Chosen.
HINGE_PIN_HEAD_THICKNESS = 2.0  # Chosen.
HINGE_PIN_END = 3.0  # Chosen. Shows at the far side.
HINGE_LEAF_WIDTH = 8.0  # Chosen. Along the pin.
HINGE_EAR_THICKNESS = 5.0  # Chosen.
HINGE_KNUCKLE_DIAMETER = 11.0  # Chosen.
HINGE_LEAF_LENGTH = 18.0  # Chosen. From the axis.
HINGE_ROOM_TO_TURN = 1.0  # Chosen. Between the leaf and the gauge block.
HINGE_AXIS_Z = GAUGE_HEIGHT + HINGE_KNUCKLE_DIAMETER / 2 + HINGE_ROOM_TO_TURN
HINGE_CENTRE_X = 42.0  # Chosen.

FIRST_LAYER_CHAMFER = 0.5  # Chosen. Keeps a squeezed first layer from changing a fit.
