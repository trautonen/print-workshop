"""Every dimension in mm, unless its comment says otherwise."""

# The original adapter is the design credited in the Credits section of README.md. The reference adapters are two
# adapters that existed before this project, one for the Bosch saw and one for the DeWalt saw. The reference Bosch
# adapter is an edited version of the original adapter by Sam, and the reference adapters keep the hose socket of the
# original.

LAYER_HEIGHT = 0.16

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.

# The diameters at the mating face, where a spigot joins the hose socket. Measured on the reference adapters. The hose
# socket and every spigot share the throat diameter. Only the hose socket and the DeWalt spigot share the outer
# diameter, because the collar of the Bosch spigot surrounds the joint.
MATING_OUTER_DIAMETER = 45.3
THROAT_DIAMETER = 35.4

# The socket for the Nilfisk Attix hose. The sizes below were measured on the reference adapters, except that the mouth,
# the clip ramps, the sides of the clip pockets and the key grooves are larger, so that the hose goes in more easily.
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
MOUTH_BORE_DIAMETER = 44.5

# The direction of a reference line from the axis for one straight side of a clip pocket, in degrees from the middle of
# a key groove. The line for the other side is at the same angle from the other key groove.
CLIP_POCKET_START_ANGLE = 52.7
CLIP_POCKET_DIAMETER = 44.0
CLIP_POCKET_FLAT_FROM_AXIS = 20.1
# Each straight side of a clip pocket is parallel to its reference line and lies this far from it towards the key groove
# beside it, measured square to the side.
CLIP_POCKET_WIDENING_PER_SIDE = 0.1
CLIP_RAMP_BOTTOM_Z = 17.0  # The ramp ends at the mouth step.
CLIP_RAMP_TOP_DIAMETER = 44.9
CLIP_WINDOW_WIDTH = 11.0
CLIP_WINDOW_BOTTOM_Z = 11.5
CLIP_WINDOW_TOP_Z = 15.5

KEY_GROOVE_WIDTH = 3.2  # Measured across the groove.
# The floor of each key groove slopes evenly from the mouth wall at the mouth step to this diameter at the hose stop,
# where the outer wall is at its thinnest beside the groove.
KEY_GROOVE_FLOOR_DIAMETER_AT_HOSE_STOP = 44.0

# The DeWalt DWE7492 spigot. The dust port of the saw was measured: it takes an insert 39 mm deep, about 59 mm across
# at its mouth and 56 mm at its bottom.
DEWALT_SPIGOT_HEIGHT = 39.0
DEWALT_SPIGOT_DIAMETER = 59.0  # At the transition.
DEWALT_SPIGOT_TIP_DIAMETER = 56.0

# The transition, the wall and the tip chamfer of the DeWalt DWE7492 spigot. Measured on the reference DeWalt adapter.
DEWALT_TRANSITION_HEIGHT = 14.0  # From the mating face to the spigot.
DEWALT_SPIGOT_WALL_THICKNESS = 2.4  # Measured horizontally.
DEWALT_TIP_CHAMFER_HEIGHT = 0.8
DEWALT_TIP_CHAMFER_DIAMETER = 54.4  # On the tip face.

# The distance from the axis to the flat side of each throat lip in the DeWalt adapter. At the mating face the lips are
# flush with the round throat.
DEWALT_THROAT_LIP_FROM_AXIS = THROAT_DIAMETER / 2
DEWALT_THROAT_LIP_FROM_AXIS_AT_HOSE_STOP = 16.35  # Measured on the reference adapters.

# The Bosch GCM 8 SJL spigot. Its _Z levels count up from the tip of its sleeve, not from the mating face, which is at
# BOSCH_MATING_FACE_Z. A distance from the axis is measured towards a clip.
BOSCH_MATING_FACE_Z = 33.0

# The sleeve and its bore. The bore was measured on the original adapter. The sleeve is 0.3 mm smaller in diameter than
# that adapter's, so that it goes into the port more easily.
BOSCH_SLEEVE_TIP_DIAMETER = 44.9
BOSCH_SLEEVE_DIAMETER = 45.1  # At the mating face.
BOSCH_SLEEVE_TIP_CHAMFER_HEIGHT = 1.5  # A 45 degree chamfer round the outside of the tip.
BOSCH_BORE_DIAMETER = 40.0
BOSCH_BORE_NARROWING_Z = 24.5  # From here the bore narrows to the throat at the mating face.

# The clip and its hook.
BOSCH_CLIP_END_Z = 4.8  # The free end.
BOSCH_CLIP_ROOT_Z = 36.0  # Also the top of the channel and of the full diameter of the collar.
# The thicknesses are measured in from the sleeve diameter at the mating face, without the widening into the root. The
# inner face slopes evenly from one to the other.
BOSCH_CLIP_THICKNESS_AT_HOOK_TOP = 3.1
BOSCH_CLIP_THICKNESS_AT_ROOT_CURVE = 3.7
BOSCH_CLIP_INNER_FROM_AXIS_AT_HOOK_TOP = BOSCH_SLEEVE_DIAMETER / 2 - BOSCH_CLIP_THICKNESS_AT_HOOK_TOP
BOSCH_CLIP_INNER_FROM_AXIS_AT_ROOT_CURVE = BOSCH_SLEEVE_DIAMETER / 2 - BOSCH_CLIP_THICKNESS_AT_ROOT_CURVE
BOSCH_CLIP_END_INNER_FROM_AXIS = 20.7
# The width of the clip, the level it applies at and its slope were measured on the original adapter.
BOSCH_CLIP_WIDTH = 8.42  # At BOSCH_CLIP_WIDTH_Z.
BOSCH_CLIP_WIDTH_Z = 5.5
BOSCH_CLIP_WIDTH_SLOPE = 0.306  # Per mm of height.
# Both faces widen into the root along a quarter ellipse.
BOSCH_CLIP_ROOT_CURVE_HEIGHT = 3.0
BOSCH_CLIP_ROOT_CURVE_START_Z = BOSCH_CLIP_ROOT_Z - BOSCH_CLIP_ROOT_CURVE_HEIGHT
BOSCH_CLIP_ROOT_OUTER_GROWTH = 0.6
# A much larger widening of the inner face raises the strain in the clip when its hook is pressed in.
BOSCH_CLIP_ROOT_INNER_GROWTH = 0.75
BOSCH_CLIP_ROOT_OVERLAP = 0.5  # How far the clip reaches into the solid above its root, so that the two join.
BOSCH_CLIP_TOP_Z = BOSCH_CLIP_ROOT_Z + BOSCH_CLIP_ROOT_OVERLAP
# The inner face of the clip changes its slope at this level.
BOSCH_HOOK_TOP_Z = 13.3
BOSCH_HOOK_DIAMETER = 49.0  # At the hook top.
BOSCH_HOOK_SLOPE_Z = 6.8
BOSCH_HOOK_SLOPE_DIAMETER = 48.2
BOSCH_HOOK_END_SLOPE = 0.533  # The change of the radius per mm of height, below the slope level.
# At the free end of the clip.
BOSCH_HOOK_END_DIAMETER = BOSCH_HOOK_SLOPE_DIAMETER - 2 * BOSCH_HOOK_END_SLOPE * (BOSCH_HOOK_SLOPE_Z - BOSCH_CLIP_END_Z)
BOSCH_HOOK_NARROWING_Z = 11.3  # From here the hook narrows to its top.
BOSCH_HOOK_TOP_WIDTH = 5.0
# Rounds the inner corner between the flat top of the hook and the outer face of the clip, where a sharp corner would
# concentrate the stress in the clip. It takes up part of the play between the hook and the rim of the port.
BOSCH_HOOK_TOP_CORNER_RADIUS = 0.4

# The closed wall between the channel of a clip and the airway.
BOSCH_AIRWAY_WIDTH = 31.7  # Between the flat faces of the two walls, along the whole airway.
# The distance from the axis to the flat side of each throat lip in the Bosch adapter, from the mating face to the hose
# stop. Each side continues the face of a wall.
BOSCH_THROAT_LIP_FROM_AXIS = BOSCH_AIRWAY_WIDTH / 2
BOSCH_CLOSED_WALL_THICKNESS = 1.2  # Between the airway and the floor of the channel above its ramp.

# The channel that each clip moves in.
# The floor of the channel is straight from the top of its ramp to its rounded top.
BOSCH_CHANNEL_FLOOR_FROM_AXIS = BOSCH_AIRWAY_WIDTH / 2 + BOSCH_CLOSED_WALL_THICKNESS
# Below this level the floor slopes away from the axis. It lies just below the room of the pushed-in clip.
BOSCH_CHANNEL_RAMP_TOP_Z = 4.6
# Below this level the floor runs parallel to the axis to the tip face. The height is two 0.16 mm layers.
BOSCH_CHANNEL_RAMP_BOTTOM_Z = 0.32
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
# The collar edge that faces the saw. Its level is a design value, based on a measurement on the saw: the rim of the
# port was 24.0 mm from the tip of the reference Bosch adapter. The hook top of that adapter, not of this spigot, was at
# 12.8 mm. The level is set independently of the hook top, because a collar that follows the hook would not reduce the
# play between them.
BOSCH_COLLAR_EDGE_Z = 24.4
