"""Helper shapes shared by the parts of the adapter.

The origin is at the centre of the mating face at z = 0, and Z is the axis of the adapter, with the hose socket towards
+Z and the spigot towards -Z. X and Y lie in the mating face, with the clip pockets of the hose socket at +Y and -Y and
its key grooves at +X and -X.
"""

from build123d import Axis, Plane, Polygon, revolve
from build123d.topology import Shape


def revolved_solid(*points: tuple[float, float]) -> Shape:
    """The solid that the polygon through the (radius, z) `points` sweeps round the Z axis."""
    outline = Plane.XZ * Polygon(*points, align=None)
    return revolve(outline.faces(), Axis.Z)
