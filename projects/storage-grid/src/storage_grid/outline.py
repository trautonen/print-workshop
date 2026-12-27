"""Rounded outlines inset from the lines of an area, and stacks of them that follow a profile, centred on the Z axis.

The lines of a `width` by `length` area are cell lines for the outer edge and walls of a box and for the frame, and the
lines of a Footprint for a foot or a hollow.

X is the width, Y is the length, and Z points up.
"""

from itertools import pairwise

from build123d import Plane, RectangleRounded, Sketch, extrude, loft
from build123d.topology import Shape

from .parameters import CELL_CORNER_RADIUS, MIN_OUTLINE_CORNER_RADIUS

type Profile = list[tuple[float, float]]
"""Each point is (z, inset from the lines of the `width` by `length` area), from the bottom up."""


def profile_stack(width: float, length: float, profile: Profile) -> Shape:
    """One layer per step of the profile: straight where the inset stays, sloped where it changes."""
    layers = []
    for (lower_z, lower_inset), (upper_z, upper_inset) in pairwise(profile):
        lower = Plane.XY.offset(lower_z) * area_outline(width, length, lower_inset)
        if lower_inset == upper_inset:
            layers.append(extrude(lower, upper_z - lower_z))
        else:
            layers.append(loft([lower, Plane.XY.offset(upper_z) * area_outline(width, length, upper_inset)]))
    return layers[0] + layers[1:]


def area_outline(width: float, length: float, inset: float) -> Sketch:
    """A rounded rectangle `inset` inside the lines of a `width` by `length` area.

    Its corner radius is never below MIN_OUTLINE_CORNER_RADIUS. The outlines of an area are concentric at every inset
    that does not need this minimum.
    """
    corner_radius = max(CELL_CORNER_RADIUS - inset, MIN_OUTLINE_CORNER_RADIUS)
    return RectangleRounded(width - 2 * inset, length - 2 * inset, corner_radius)
