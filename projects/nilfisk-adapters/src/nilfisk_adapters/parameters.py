"""Every dimension in mm, unless its comment says otherwise."""

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# Shared by the hose socket and every spigot at the mating face, where they join. Measured on the printed adapter.
MATING_OUTER_DIAMETER = 45.3
THROAT_DIAMETER = 35.4

# The socket for the Nilfisk Attix hose. Measured on the printed adapter.
SOCKET_HEIGHT = 30.0  # From the mating face to the mouth.
SOCKET_OUTER_DIAMETER = 48.0
SOCKET_OUTER_FLARE_HEIGHT = 17.0  # Where the outside reaches its full diameter.
# The outer surface of the wall as (radius, z) points, from the mating face to the mouth.
SOCKET_OUTER_PROFILE = (
    (MATING_OUTER_DIAMETER / 2, 0.0),
    (SOCKET_OUTER_DIAMETER / 2, SOCKET_OUTER_FLARE_HEIGHT),
    (SOCKET_OUTER_DIAMETER / 2, SOCKET_HEIGHT),
)
HOSE_STOP_Z = 5.0
HOSE_STOP_THROAT_DIAMETER = 36.4
BORE_DIAMETER = 40.0
MOUTH_STEP_Z = 25.0
MOUTH_BORE_DIAMETER = 44.0

CLIP_POCKET_START_ANGLE = 52.7  # Degrees from +X. The pocket ends at the same angle from -X.
CLIP_POCKET_DIAMETER = 44.0
CLIP_POCKET_FLAT_FROM_AXIS = 20.1
CLIP_RAMP_BOTTOM_Z = 17.0  # The ramp ends at the mouth step.
CLIP_RAMP_TOP_DIAMETER = 44.4
CLIP_WINDOW_WIDTH = 11.0
CLIP_WINDOW_BOTTOM_Z = 11.5
CLIP_WINDOW_TOP_Z = 15.5

KEY_GROOVE_WIDTH = 3.0  # Along Y, across the groove.
KEY_GROOVE_END_FROM_AXIS = 21.94

THROAT_LIP_FROM_AXIS = 15.85  # At the mating face.
THROAT_LIP_FROM_AXIS_AT_HOSE_STOP = 16.35

# The DeWalt DWE7492 spigot. The dust port of the saw was measured: it takes an insert 39 mm deep, about 59 mm across
# at its mouth and 56 mm at its bottom.
DEWALT_SPIGOT_HEIGHT = 39.0
DEWALT_SPIGOT_DIAMETER = 59.0  # At the transition.
DEWALT_SPIGOT_TIP_DIAMETER = 56.0

# The transition, the wall and the tip chamfer of the DeWalt DWE7492 spigot. Measured on the printed adapter.
DEWALT_TRANSITION_HEIGHT = 14.0  # From the mating face to the spigot.
DEWALT_SPIGOT_WALL_THICKNESS = 2.4  # Measured horizontally.
DEWALT_TIP_CHAMFER_HEIGHT = 0.8
DEWALT_TIP_CHAMFER_DIAMETER = 54.4  # On the tip face.
