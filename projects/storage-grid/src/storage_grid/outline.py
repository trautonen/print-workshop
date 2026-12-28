"""Rounded outlines inset from the lines of an area, and stacks of them that follow a profile, centred on the Z axis.

The lines of a `width` by `length` area are cell lines for the outer edge and walls of a box and for the frame, and the
cell lines and half cell lines of a Footprint for a foot or a hollow. Each side of an outline has its own inset from its
line, and each corner has its own radius, which is the same at every height.

X is the width, Y is the length, and Z points up.
"""

from collections.abc import Mapping
from dataclasses import astuple, dataclass
from enum import Enum
from itertools import pairwise
from typing import Self

from build123d import Edge, Plane, Sketch, extrude, loft, make_face
from build123d.topology import Shape


class Side(Enum):
    """A side of an outline, as the direction in X and Y from its centre."""

    FRONT = (0, -1)
    BACK = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)


@dataclass(frozen=True)
class CornerRadii:
    """The radius of each corner of an outline."""

    front_right: float
    back_right: float
    back_left: float
    front_left: float

    @classmethod
    def all_round(cls, radius: float) -> Self:
        """The same radius at every corner."""
        return cls(radius, radius, radius, radius)


@dataclass(frozen=True)
class ProfilePoint:
    """One point of a profile."""

    z: float
    inset: float
    """From the line of the area on the side that the profile is on."""


type Profile = list[ProfilePoint]
"""The points run from the bottom up."""

type SideProfiles = Mapping[Side, Profile]
"""The profile of each side, all with the same heights."""


def all_sides(profile: Profile) -> SideProfiles:
    """`profile` on every side."""
    return dict.fromkeys(Side, profile)


def profile_stack(width: float, length: float, side_profiles: SideProfiles, radii: CornerRadii) -> Shape:
    """One layer per step of the profiles: straight where the outline stays, sloped where it changes."""
    insets_at_heights = [
        (points[0].z, {side: point.inset for side, point in zip(side_profiles, points, strict=True)})
        for points in zip(*side_profiles.values(), strict=True)
    ]
    layers = []
    for (lower_z, lower_insets), (upper_z, upper_insets) in pairwise(insets_at_heights):
        lower = Plane.XY.offset(lower_z) * area_outline(width, length, lower_insets, radii)
        if lower_insets == upper_insets:
            layers.append(extrude(lower, upper_z - lower_z))
        else:
            upper = Plane.XY.offset(upper_z) * area_outline(width, length, upper_insets, radii)
            layers.append(loft([lower, upper]))
    return layers[0] + layers[1:]


def area_outline(width: float, length: float, insets: Mapping[Side, float], radii: CornerRadii) -> Sketch:
    """A rounded rectangle with each side inset from its line of a `width` by `length` area.

    It always has the same eight edges in the same order, so that a loft between two outlines closes.
    """
    left_x = insets[Side.LEFT] - width / 2
    right_x = width / 2 - insets[Side.RIGHT]
    front_y = insets[Side.FRONT] - length / 2
    back_y = length / 2 - insets[Side.BACK]
    front_right, back_right, back_left, front_left = astuple(radii)
    # Counterclockwise: the radius of each corner, the centre of its arc and the angle where the arc starts.
    corners = [
        (front_right, right_x - front_right, front_y + front_right, 270),
        (back_right, right_x - back_right, back_y - back_right, 0),
        (back_left, left_x + back_left, back_y - back_left, 90),
        (front_left, left_x + front_left, front_y + front_left, 180),
    ]
    arcs = [Edge.make_circle(radius, Plane((x, y, 0)), start, start + 90) for radius, x, y, start in corners]
    straights = [
        Edge.make_line(arc @ 1, following @ 0) for arc, following in zip(arcs, arcs[1:] + arcs[:1], strict=True)
    ]
    return make_face([edge for pair in zip(arcs, straights, strict=True) for edge in pair])
