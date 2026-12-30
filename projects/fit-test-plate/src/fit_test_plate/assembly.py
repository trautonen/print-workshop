"""The fit test plate: a lid screwed onto a base, and a gauge block with its loose test pieces.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The gauge block stands behind the base.
"""

from workshop.hardware import catalogue_for
from workshop.model import Model, Part

from .base import build_base
from .config import FitTestPlateConfig
from .gauge import build_gauge
from .hinge import build_hinge_leaf, build_hinge_pin
from .joint import screw_joints
from .lid import build_lid
from .push_pin import build_push_pin
from .slider import build_slider


def build(config: FitTestPlateConfig) -> Model:
    """The lid and base with their screw joints, the gauge block and the loose test pieces."""
    catalogue = catalogue_for(__file__, config.filament)
    joints = screw_joints(catalogue)
    return Model(
        parts=[
            Part("lid", build_lid(joints), filament=config.filament),
            Part("base", build_base(joints), print_rotation=(180, 0, 0), filament=config.filament),
            Part("gauge", build_gauge(catalogue), filament=config.filament),
            Part("push_pin", build_push_pin(), print_rotation=(180, 0, 0), filament=config.filament),
            Part("slider", build_slider(), filament=config.filament),
            Part("hinge_leaf", build_hinge_leaf(catalogue), print_rotation=(0, 90, 0), filament=config.filament),
            Part("hinge_pin", build_hinge_pin(catalogue), print_rotation=(0, -90, 0), filament=config.filament),
        ],
        joints=joints,
    )
