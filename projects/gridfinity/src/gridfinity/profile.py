"""Rounded slabs, and stacks of them that follow a profile, centred on the Z axis.

X is the width, Y is the length, and Z points up.
"""

from itertools import pairwise

from build123d import Plane, RectangleRounded, Sketch, extrude, loft
from build123d.topology import Shape

from .parameters import Profile


def rounded_slab(width: float, length: float, corner_radius: float, bottom_z: float, top_z: float) -> Shape:
    """A solid between `bottom_z` and `top_z` with rounded vertical edges."""
    return extrude(Plane.XY.offset(bottom_z) * RectangleRounded(width, length, corner_radius), top_z - bottom_z)


def profile_stack(width: float, length: float, corner_radius: float, profile: Profile, bottom_z: float = 0.0) -> Shape:
    """One slab or sloped layer per step of the profile. Width, length and radius are those of the outer face."""

    def outline(inset: float) -> Sketch:
        return RectangleRounded(width - 2 * inset, length - 2 * inset, corner_radius - inset)

    layers = []
    for (lower_z, lower_inset), (upper_z, upper_inset) in pairwise(profile):
        lower = Plane.XY.offset(bottom_z + lower_z) * outline(lower_inset)
        if lower_inset == upper_inset:
            layers.append(extrude(lower, upper_z - lower_z))
        else:
            layers.append(loft([lower, Plane.XY.offset(bottom_z + upper_z) * outline(upper_inset)]))
    return layers[0] + layers[1:]


def as_sketch(outline: Shape) -> Sketch:
    """The faces of an outline as a sketch, which `extrude` needs. Adding and cutting give a more general shape."""
    return Sketch(outline.faces())
