"""The spigot for the dust port of the DeWalt DWE7492 table saw.

The origin is at the centre of the mating face at z = 0, where the spigot joins the hose socket, and the spigot points
towards -Z. The spigot is round about the Z axis, and X and Y lie in the mating face.
"""

from build123d.topology import Shape

from .outline import revolved_solid
from .parameters import (
    DEWALT_SPIGOT_DIAMETER,
    DEWALT_SPIGOT_HEIGHT,
    DEWALT_SPIGOT_TIP_DIAMETER,
    DEWALT_SPIGOT_WALL_THICKNESS,
    DEWALT_TIP_CHAMFER_DIAMETER,
    DEWALT_TIP_CHAMFER_HEIGHT,
    DEWALT_TRANSITION_HEIGHT,
    MATING_OUTER_DIAMETER,
    THROAT_DIAMETER,
)


def build_dewalt_spigot() -> Shape:
    """The transition from the mating face and the tapered spigot with its chamfered tip."""
    transition_z = -DEWALT_TRANSITION_HEIGHT
    tip_z = transition_z - DEWALT_SPIGOT_HEIGHT
    taper = DEWALT_SPIGOT_DIAMETER - DEWALT_SPIGOT_TIP_DIAMETER
    chamfer_start_diameter = DEWALT_SPIGOT_TIP_DIAMETER + taper * DEWALT_TIP_CHAMFER_HEIGHT / DEWALT_SPIGOT_HEIGHT
    inner_diameter = DEWALT_SPIGOT_DIAMETER - 2 * DEWALT_SPIGOT_WALL_THICKNESS
    tip_inner_diameter = DEWALT_SPIGOT_TIP_DIAMETER - 2 * DEWALT_SPIGOT_WALL_THICKNESS
    # Points of (radius, z), round the wall of the spigot.
    return revolved_solid(
        (THROAT_DIAMETER / 2, 0),
        (MATING_OUTER_DIAMETER / 2, 0),
        (DEWALT_SPIGOT_DIAMETER / 2, transition_z),
        (chamfer_start_diameter / 2, tip_z + DEWALT_TIP_CHAMFER_HEIGHT),
        (DEWALT_TIP_CHAMFER_DIAMETER / 2, tip_z),
        (tip_inner_diameter / 2, tip_z),
        (inner_diameter / 2, transition_z),
    )
