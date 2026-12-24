"""The base and its screw cuts.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The base stands on z = 0, centred on the Z axis.
"""

from collections.abc import Sequence

from build123d.topology import Shape

from workshop.joints import Joint

from .outlines import block
from .parameters import BASE_THICKNESS


def build_base(joints: Sequence[Joint]) -> Shape:
    """The base with the tip cut of each joint."""
    base: Shape = block(BASE_THICKNESS)
    for joint in joints:
        base = base - joint.tip_cut()
    return base
