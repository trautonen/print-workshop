"""The hinge leaf and the hinge pin, which only work together.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. Both parts sit on the hinge axis, which runs along X at y = GAUGE_CENTRE_Y + FEATURE_Y and z = HINGE_AXIS_Z
above the base's underside. The hinge is centred along the axis at HINGE_CENTRE_X. The leaf stands between the ears of
the gauge block, and the pin passes through the ears and the leaf.
"""

from build123d import Axis, Circle, Cylinder, Polygon, Pos, chamfer
from build123d.topology import Shape

from workshop.hardware import Catalogue

from .outlines import along_x, hinge_width
from .parameters import (
    CUT_OVERSHOOT,
    FEATURE_Y,
    FIRST_LAYER_CHAMFER,
    GAUGE_CENTRE_Y,
    HINGE_AXIS_Z,
    HINGE_CENTRE_X,
    HINGE_KNUCKLE_DIAMETER,
    HINGE_LEAF_LENGTH,
    HINGE_LEAF_WIDTH,
    HINGE_PIN_DIAMETER,
    HINGE_PIN_END,
    HINGE_PIN_HEAD_DIAMETER,
    HINGE_PIN_HEAD_THICKNESS,
)


def build_hinge_leaf(catalogue: Catalogue) -> Shape:
    """The hinge leaf with a hole for the pin, pointing up from the axis."""
    radius = HINGE_KNUCKLE_DIAMETER / 2
    flag = Polygon((-radius, 0), (radius, 0), (radius, HINGE_LEAF_LENGTH), (-radius, HINGE_LEAF_LENGTH), align=None)
    leaf = along_x(Circle(radius), HINGE_LEAF_WIDTH) + along_x(flag, HINGE_LEAF_WIDTH)
    leaf = leaf - along_x(
        Circle(catalogue.fitted(HINGE_PIN_DIAMETER, "hinge") / 2), HINGE_LEAF_WIDTH + 2 * CUT_OVERSHOOT
    )
    return on_hinge_axis(leaf)


def build_hinge_pin(catalogue: Catalogue) -> Shape:
    """The hinge pin along the axis, with its head at the left, where it touches the ear."""
    length = hinge_width(catalogue) + HINGE_PIN_END
    pin = Pos(0, 0, length / 2) * Cylinder(HINGE_PIN_DIAMETER / 2, length)
    pin = chamfer(pin.faces().sort_by(Axis.Z)[-1].edges(), FIRST_LAYER_CHAMFER)
    head = Pos(0, 0, -HINGE_PIN_HEAD_THICKNESS / 2) * Cylinder(HINGE_PIN_HEAD_DIAMETER / 2, HINGE_PIN_HEAD_THICKNESS)
    return on_hinge_axis(Pos(-hinge_width(catalogue) / 2, 0, 0) * (pin + head).rotate(Axis.Y, 90))


def on_hinge_axis(shape: Shape) -> Shape:
    """The shape moved from the hinge axis at the origin to its place on the gauge block."""
    return Pos(HINGE_CENTRE_X, GAUGE_CENTRE_Y + FEATURE_Y, HINGE_AXIS_Z) * shape
