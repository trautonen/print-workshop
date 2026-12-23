"""Rounded slabs, and stacks of them that follow a profile, centred on the Z axis."""

from itertools import pairwise

from build123d import Part, Plane, Pos, RectangleRounded, Sketch, extrude, loft
from build123d.topology import Shape

from .parameters import Profile


def rounded_slab(width: float, length: float, inset: float, z0: float, z1: float, radius: float) -> Part:
    return Pos(0, 0, z0) * extrude(RectangleRounded(width - 2 * inset, length - 2 * inset, radius - inset), z1 - z0)


def rounded_frustum(
    width: float, length: float, inset0: float, z0: float, inset1: float, z1: float, radius: float
) -> Part:
    if inset0 == inset1:
        return rounded_slab(width, length, inset0, z0, z1, radius)
    faces = [
        Plane.XY.offset(z) * RectangleRounded(width - 2 * d, length - 2 * d, radius - d)
        for d, z in ((inset0, z0), (inset1, z1))
    ]
    return loft(faces)


def profile_stack(width: float, length: float, profile: Profile, radius: float, z_base: float = 0.0) -> Shape:
    parts = [
        rounded_frustum(width, length, d0, z_base + z0, d1, z_base + z1, radius)
        for (z0, d0), (z1, d1) in pairwise(profile)
    ]
    stack: Shape = parts[0]
    for part in parts[1:]:
        stack = stack + part
    return stack


def as_sketch(outline: Shape) -> Sketch:
    """The faces of an outline as a sketch, which `extrude` needs. Adding and cutting give a more general shape."""
    return Sketch(outline.faces())
