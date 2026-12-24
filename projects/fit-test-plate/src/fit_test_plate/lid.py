"""The lid and its screw cuts.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The lid sits on the base, from z = BASE_THICKNESS up to LID_TOP_Z, centred on the Z axis.
"""

from collections.abc import Sequence

from build123d import Pos
from build123d.topology import Shape

from workshop.joints import Joint

from .outlines import block, engraving
from .parameters import BACK_TEXT_Y, BASE_THICKNESS, FRONT_TEXT_Y, LID_THICKNESS, LID_TOP_Z


def build_lid(joints: Sequence[Joint]) -> Shape:
    """The lid with the head cut of each joint, engraved with the joint's name and the names of its cuts."""
    lid: Shape = Pos(0, 0, BASE_THICKNESS) * block(LID_THICKNESS)
    for joint in joints:
        lid = lid - joint.head_cut() - engraving(joint.name, joint.at.position.X, BACK_TEXT_Y, LID_TOP_Z)
    return lid - engraving("screw_hole   screw_head_recess   nut_pocket", 0, FRONT_TEXT_Y, LID_TOP_Z)
