"""The push pin that fits the hole in the gauge block.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The pin stands in its hole at PIN_CENTRE_X, with the underside of its handle on top of the gauge block.
"""

from build123d import Axis, Pos, RectangleRounded, chamfer, extrude
from build123d.topology import Shape

from .outlines import push_pin_shape
from .parameters import (
    FEATURE_Y,
    FIRST_LAYER_CHAMFER,
    GAUGE_CENTRE_Y,
    GAUGE_HEIGHT,
    PIN_CENTRE_X,
    PIN_HANDLE_CORNER_RADIUS,
    PIN_HANDLE_HEIGHT,
    PIN_HANDLE_WIDTH,
    PIN_LENGTH,
)


def build_push_pin() -> Shape:
    """The push pin with its handle and its chamfered tip, pointing down from the top of the gauge block."""
    pin = push_pin_shape(0, PIN_LENGTH, 0)
    pin = chamfer(pin.faces().sort_by(Axis.Z)[0].edges(), FIRST_LAYER_CHAMFER)
    handle = extrude(RectangleRounded(PIN_HANDLE_WIDTH, PIN_HANDLE_WIDTH, PIN_HANDLE_CORNER_RADIUS), PIN_HANDLE_HEIGHT)
    return Pos(PIN_CENTRE_X, GAUGE_CENTRE_Y + FEATURE_Y, GAUGE_HEIGHT) * (handle + pin)
