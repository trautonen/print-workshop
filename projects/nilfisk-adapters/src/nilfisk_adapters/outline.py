"""Helper shapes shared by the parts of the adapter.

The origin is at the centre of the mating face at z = 0, and Z is the axis of the adapter, with the hose socket towards
+Z and the spigot towards -Z. X and Y lie in the mating face, with the clip pockets of the hose socket at +Y and -Y and
its key grooves at +X and -X.
"""

from build123d import Axis, Plane, Polygon, Sketch, revolve
from build123d.topology import Shape


def revolved_solid(*points: tuple[float, float]) -> Shape:
    """The solid that the polygon through the (radius, z) `points` sweeps round the Z axis."""
    return revolved_outline(Polygon(*points, align=None))


def revolved_outline(outline: Sketch) -> Shape:
    """The solid that the (radius, z) `outline` sweeps round the Z axis."""
    return revolve((Plane.XZ * outline).faces(), Axis.Z)
