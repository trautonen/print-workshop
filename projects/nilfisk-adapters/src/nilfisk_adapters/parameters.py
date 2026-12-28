"""Every dimension in mm, unless its comment says otherwise."""

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# The diameters at the mating face, where a spigot joins the hose socket. Measured on the printed adapter. The hose
# socket and every spigot share the throat diameter. Only the hose socket and the DeWalt spigot share the outer
# diameter, because the collar of the Bosch spigot surrounds the joint.
MATING_OUTER_DIAMETER = 45.3
THROAT_DIAMETER = 35.4

# The socket for the Nilfisk Attix hose. Measured on the printed adapter.
SOCKET_HEIGHT = 30.0  # From the mating face to the mouth.
SOCKET_OUTER_DIAMETER = 48.0
SOCKET_OUTER_FLARE_HEIGHT = 17.0  # Where the outside reaches its full diameter.
# The change of the outer radius per mm of height.
SOCKET_OUTER_FLARE_SLOPE = (SOCKET_OUTER_DIAMETER - MATING_OUTER_DIAMETER) / 2 / SOCKET_OUTER_FLARE_HEIGHT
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

# The Bosch GCM 8 SJL spigot. Its _Z levels count up from the tip of its sleeve, not from the mating face, which is at
# BOSCH_MATING_FACE_Z. A distance from the axis is measured towards a clip.
BOSCH_MATING_FACE_Z = 33.0

# The sleeve and its bore. Measured on the original adapter.
BOSCH_SLEEVE_TIP_DIAMETER = 45.2
BOSCH_SLEEVE_DIAMETER = 45.4  # At the mating face.
BOSCH_BORE_DIAMETER = 40.0
BOSCH_BORE_NARROWING_Z = 24.5  # From here the bore narrows to the throat at the mating face.

# The clip and its hook.
BOSCH_CLIP_END_Z = 5.0  # The free end.
BOSCH_CLIP_ROOT_Z = 34.0  # Also the top of the channel and of the full diameter of the collar.
BOSCH_CLIP_INNER_FROM_AXIS = 20.3
BOSCH_CLIP_END_INNER_FROM_AXIS = 21.5
# The width of the clip, the level it applies at and its slope were measured on the original adapter.
BOSCH_CLIP_WIDTH = 8.42  # At BOSCH_CLIP_WIDTH_Z.
BOSCH_CLIP_WIDTH_Z = 5.5
BOSCH_CLIP_WIDTH_SLOPE = 0.306  # Per mm of height.
# Both faces widen into the root along a quarter ellipse.
BOSCH_CLIP_ROOT_CURVE_HEIGHT = 3.0
BOSCH_CLIP_ROOT_CURVE_START_Z = BOSCH_CLIP_ROOT_Z - BOSCH_CLIP_ROOT_CURVE_HEIGHT
BOSCH_CLIP_ROOT_INNER_GROWTH = 1.0
BOSCH_CLIP_ROOT_OUTER_GROWTH = 0.6
BOSCH_CLIP_ROOT_OVERLAP = 0.5  # How far the clip reaches into the solid above its root, so that the two join.
BOSCH_CLIP_TOP_Z = BOSCH_CLIP_ROOT_Z + BOSCH_CLIP_ROOT_OVERLAP
# The inner face of the clip slopes below this level. The channel floor and the wall face are flat up to it and slope
# above it.
BOSCH_HOOK_TOP_Z = 13.0
BOSCH_HOOK_DIAMETER = 49.0  # At the hook top.
BOSCH_HOOK_SLOPE_Z = 6.5
BOSCH_HOOK_SLOPE_DIAMETER = 48.2
BOSCH_HOOK_END_DIAMETER = 46.6  # At the free end of the clip.
BOSCH_HOOK_NARROWING_Z = 11.0  # From here the hook narrows to its top.
BOSCH_HOOK_TOP_WIDTH = 5.0

# The closed wall between the channel of a clip and the airway.
BOSCH_AIRWAY_WIDTH = 33.4  # Between the flat faces of the two walls, up to the hook top.
# Starts at the tip. Room for the two blocks in the port. A design value that a saw trial may correct.
BOSCH_WALL_NOTCH_HEIGHT = 3.0

# The channel that each clip moves in.
BOSCH_CHANNEL_FLOOR_FROM_AXIS = 17.9  # Up to the hook top.
BOSCH_CHANNEL_TOP_FLOOR_FROM_AXIS = 19.0  # Where the sloping floor turns into the rounded top.
BOSCH_CHANNEL_TOP_RADIUS = 0.3
BOSCH_CHANNEL_TOP_SKIN_ROUNDING_WIDTH = 0.2
BOSCH_SLIT_WIDTH = 2.0  # On each side of the clip.

# The collar, which is a skin outside the channels.
BOSCH_COLLAR_DIAMETER = 49.4
SOCKET_OUTER_DIAMETER_AT_BOSCH_CLIP_ROOT = MATING_OUTER_DIAMETER + 2 * SOCKET_OUTER_FLARE_SLOPE * (
    BOSCH_CLIP_ROOT_Z - BOSCH_MATING_FACE_Z
)
# The 45 degree slope of the collar starts at the clip root and ends where it meets the flared outside of the hose
# socket.
BOSCH_COLLAR_TOP_DIAMETER = BOSCH_COLLAR_DIAMETER - (
    BOSCH_COLLAR_DIAMETER - SOCKET_OUTER_DIAMETER_AT_BOSCH_CLIP_ROOT
) / (1 + SOCKET_OUTER_FLARE_SLOPE)
BOSCH_SKIN_INNER_DIAMETER = 47.0
# Measured on the saw with a printed adapter, from the tip of its sleeve.
BOSCH_PRINTED_HOOK_TOP_Z = 12.8
BOSCH_PRINTED_PORT_RIM_Z = 24.0
BOSCH_PORT_RIM_GAP = 0.2  # A design value that a trial on the saw may correct.
# The collar edge that faces the saw, the gap above the rim of the port.
BOSCH_COLLAR_EDGE_Z = BOSCH_HOOK_TOP_Z + (BOSCH_PRINTED_PORT_RIM_Z - BOSCH_PRINTED_HOOK_TOP_Z) + BOSCH_PORT_RIM_GAP
