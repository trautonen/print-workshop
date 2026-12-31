"""A stackable box with a flat or a ribbed floor.

The origin is at the centre of the area that the box covers, on the underside of the feet. The area is the box's cells,
plus the leftover space of the frame in the directions in which the box is widened. X is the width, Y is the length, and
Z points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_profile import floor_bevel_profile, hollow_side_profiles, inside_wall_profile
from .box_shape import BoxShape
from .config import Floor
from .outline import CornerRadii, Profile, ProfilePoint, all_sides, profile_stack
from .outside import box_outside
from .parameters import CUT_OVERSHOOT, FLAT_FLOOR_TOP_Z, INSIDE_CORNER_RADIUS, RIB_TOP_Z


def build_box(shape: BoxShape) -> Shape:
    """A box with the measures of `shape` and the floor design of its config."""
    return box_outside(shape) - FLOOR_CAVITIES[shape.config.floor](shape)


def flat_cavity(shape: BoxShape) -> list[Shape]:
    """The cavity above a flat floor, with its bevel up to the walls."""
    return [wall_cavity(shape, floor_bevel_profile(shape, FLAT_FLOOR_TOP_Z))]


def ribbed_cavity(shape: BoxShape) -> list[Shape]:
    """One hollow in each foot, which leaves ribs over the grooves, and the cavity above the ribs."""
    radii = CornerRadii.all_round(INSIDE_CORNER_RADIUS)
    hollows = [
        Pos(hollow.centre_x, hollow.centre_y)
        * profile_stack(hollow.width, hollow.length, hollow_side_profiles(shape, hollow), radii)
        for hollow in shape.footprints
    ]
    above_ribs = wall_cavity(shape, [ProfilePoint(RIB_TOP_Z, shape.wall_inner_inset)])
    return [above_ribs, *hollows]


def wall_cavity(shape: BoxShape, floor_profile: Profile) -> Shape:
    """The cavity from the floor profile up: straight inner faces and the chamfer at the rim."""
    profiles = all_sides(inside_wall_profile(shape, floor_profile, overshoot=CUT_OVERSHOOT))
    radii = CornerRadii.all_round(INSIDE_CORNER_RADIUS)
    return profile_stack(shape.cells_width, shape.cells_length, profiles, radii)


FLOOR_CAVITIES = {Floor.FLAT: flat_cavity, Floor.RIBBED: ribbed_cavity}
