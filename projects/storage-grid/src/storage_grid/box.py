"""A stackable box with a flat or a ribbed floor.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_shape import BoxShape
from .cell import Frame
from .config import BoxConfig, Floor
from .outline import Profile, profile_stack
from .outside import box_outside
from .parameters import CUT_OVERSHOOT, FLOOR_CHAMFER, FLOOR_TOP_Z, FOOT_FLOOR_THICKNESS, RIM_INNER_INSET


def build_box(config: BoxConfig, frame: Frame) -> Shape:
    """A box as its config describes it, where a widened box covers the leftover space of `frame`."""
    shape = BoxShape(config, frame)
    return box_outside(shape) - FLOOR_CAVITIES[config.floor](shape)


def flat_cavity(shape: BoxShape) -> list[Shape]:
    """The cavity above a flat floor, with its chamfer up to the walls."""
    return [wall_cavity(shape, floor_chamfer_profile(shape, FLOOR_TOP_Z))]


def ribbed_cavity(shape: BoxShape) -> list[Shape]:
    """One hollow in each foot, which leaves ribs over the grooves, and the cavity above the ribs."""
    hollow_profile = [*floor_chamfer_profile(shape, FOOT_FLOOR_THICKNESS), (FLOOR_TOP_Z, shape.wall_inner_inset)]
    hollows = [
        Pos(hollow.centre_x, hollow.centre_y) * profile_stack(hollow.width, hollow.length, hollow_profile)
        for hollow in shape.hollows
    ]
    above_ribs = wall_cavity(shape, [(FLOOR_TOP_Z, shape.wall_inner_inset)])
    return [above_ribs, *hollows]


def floor_chamfer_profile(shape: BoxShape, floor_z: float) -> Profile:
    """The profile of the 45 degree chamfer round a floor at `floor_z`.

    It ends at the inner face of the wall, which on the groove sides of a hollow is the face of a rib.
    """
    return [(floor_z, shape.wall_inner_inset + FLOOR_CHAMFER), (floor_z + FLOOR_CHAMFER, shape.wall_inner_inset)]


def wall_cavity(shape: BoxShape, floor_profile: Profile) -> Shape:
    """The cavity from the floor profile up: straight inner faces and the chamfer at the rim."""
    # The chamfer keeps its 45 degrees past the rim.
    rim_profile = [
        (shape.rim_chamfer_bottom_z, shape.wall_inner_inset),
        (shape.rim_z + CUT_OVERSHOOT, RIM_INNER_INSET - CUT_OVERSHOOT),
    ]
    return profile_stack(shape.cells_width, shape.cells_length, [*floor_profile, *rim_profile])


FLOOR_CAVITIES = {Floor.FLAT: flat_cavity, Floor.RIBBED: ribbed_cavity}
