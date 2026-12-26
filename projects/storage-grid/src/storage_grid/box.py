"""A stackable box with a flat or a ribbed floor.

The origin is at the centre of the box's cells, on the underside of the feet. X is the width, Y is the length, and Z
points up.
"""

from build123d import Pos
from build123d.topology import Shape

from .box_shape import BoxShape
from .config import BoxConfig, Floor
from .outline import Profile, profile_stack
from .outside import box_outside
from .parameters import (
    CUT_OVERSHOOT,
    FLAT_FLOOR_SLOPE_WIDTH,
    FLOOR_TOP_Z,
    FOOT_BOTTOM_INSET,
    FOOT_FLOOR_THICKNESS,
    FOOT_SIDE_THICKNESS,
    RIM_INNER_INSET,
)


def build_box(config: BoxConfig) -> Shape:
    """A box as its config describes it."""
    shape = BoxShape(config)
    return box_outside(shape) - FLOOR_CAVITIES[config.floor](shape)


def flat_cavity(shape: BoxShape) -> list[Shape]:
    """The cavity above a flat floor, which slopes up to the walls."""
    slope_top_z = FLOOR_TOP_Z + FLAT_FLOOR_SLOPE_WIDTH  # The slope is at 45 degrees.
    floor_profile = [(FLOOR_TOP_Z, shape.inner_inset + FLAT_FLOOR_SLOPE_WIDTH), (slope_top_z, shape.inner_inset)]
    return [wall_cavity(shape, floor_profile)]


def ribbed_cavity(shape: BoxShape) -> list[Shape]:
    """One hollow in each foot, which leaves ribs over the grooves, and the cavity above the ribs."""
    # The sides of a hollow are at 45 degrees, parallel to those of its foot.
    hollow_profile = [
        (FOOT_FLOOR_THICKNESS, FOOT_BOTTOM_INSET - FOOT_FLOOR_THICKNESS + FOOT_SIDE_THICKNESS),
        (FLOOR_TOP_Z, FOOT_BOTTOM_INSET - FLOOR_TOP_Z + FOOT_SIDE_THICKNESS),
    ]
    wall_profile = [
        (FOOT_FLOOR_THICKNESS - CUT_OVERSHOOT, shape.inner_inset),
        (FLOOR_TOP_Z + CUT_OVERSHOOT, shape.inner_inset),
    ]
    inside_walls = profile_stack(shape.cells_width, shape.cells_length, wall_profile)
    hollows = [
        inside_walls & (Pos(foot.centre_x, foot.centre_y) * profile_stack(foot.width, foot.length, hollow_profile))
        for foot in shape.feet
    ]
    above_ribs = wall_cavity(shape, [(FLOOR_TOP_Z, shape.inner_inset)])
    return [above_ribs, *(hollow for hollow in hollows if hollow is not None)]


def wall_cavity(shape: BoxShape, floor_profile: Profile) -> Shape:
    """The cavity from the floor profile up: straight inner faces and the chamfer at the rim."""
    # The chamfer keeps its 45 degrees past the rim.
    rim_profile = [
        (shape.rim_chamfer_bottom_z, shape.inner_inset),
        (shape.rim_z + CUT_OVERSHOOT, RIM_INNER_INSET - CUT_OVERSHOOT),
    ]
    return profile_stack(shape.cells_width, shape.cells_length, [*floor_profile, *rim_profile])


FLOOR_CAVITIES = {Floor.FLAT: flat_cavity, Floor.RIBBED: ribbed_cavity}
