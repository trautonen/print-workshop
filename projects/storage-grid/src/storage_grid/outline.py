"""Rounded outlines inset from the lines of an area, and stacks of them that follow a profile, centred on the Z axis.

The lines of a `width` by `length` area are cell lines for the outer edge and walls of a box and for the frame, and the
lines of a Footprint for a foot or a hollow.

X is the width, Y is the length, and Z points up.
"""

from dataclasses import dataclass
from itertools import pairwise

from build123d import Plane, RectangleRounded, Sketch, extrude, loft
from build123d.topology import Shape

from .parameters import CELL_CORNER_RADIUS, MIN_OUTLINE_CORNER_RADIUS


@dataclass(frozen=True)
class ProfilePoint:
    """One point of a profile."""

    z: float
    inset: float
    """From the lines of the `width` by `length` area."""
    extra_corner_radius: float = 0.0
    """Added to the corner radius of the outline at this point."""


type Profile = list[ProfilePoint]
"""The points run from the bottom up."""


def profile_stack(width: float, length: float, profile: Profile) -> Shape:
    """One layer per step of the profile: straight where the outline stays, sloped where it changes."""
    layers = []
    for lower_point, upper_point in pairwise(profile):
        lower_outline = area_outline(width, length, lower_point.inset, lower_point.extra_corner_radius)
        lower = Plane.XY.offset(lower_point.z) * lower_outline
        outline_stays = (
            lower_point.inset == upper_point.inset
            and lower_point.extra_corner_radius == upper_point.extra_corner_radius
        )
        if outline_stays:
            layers.append(extrude(lower, upper_point.z - lower_point.z))
        else:
            upper_outline = area_outline(width, length, upper_point.inset, upper_point.extra_corner_radius)
            layers.append(loft([lower, Plane.XY.offset(upper_point.z) * upper_outline]))
    return layers[0] + layers[1:]


def area_outline(width: float, length: float, inset: float, extra_corner_radius: float) -> Sketch:
    """A rounded rectangle `inset` inside the lines of a `width` by `length` area.

    Its corner radius is CELL_CORNER_RADIUS minus `inset`, but at least MIN_OUTLINE_CORNER_RADIUS, plus
    `extra_corner_radius`. The outlines of an area with the same extra radius are concentric at every inset that does
    not need this minimum.
    """
    corner_radius = max(CELL_CORNER_RADIUS - inset, MIN_OUTLINE_CORNER_RADIUS) + extra_corner_radius
    return RectangleRounded(width - 2 * inset, length - 2 * inset, corner_radius)
