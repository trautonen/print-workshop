"""The slider that fits the channel in the gauge block.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The slider stands in its channel at SLIDER_CENTRE_X, centred in the height of the gauge block.
"""

from build123d import Axis, Pos, chamfer, extrude
from build123d.topology import Shape

from .outlines import slider_outline
from .parameters import (
    FEATURE_Y,
    FIRST_LAYER_CHAMFER,
    GAUGE_CENTRE_Y,
    GAUGE_HEIGHT,
    SLIDER_CENTRE_X,
    SLIDER_HEIGHT,
)


def build_slider() -> Shape:
    """The slider with a chamfer at its bottom, centred in the height of the gauge block."""
    slider = extrude(slider_outline(0), SLIDER_HEIGHT)
    slider = chamfer(slider.faces().sort_by(Axis.Z)[0].edges(), FIRST_LAYER_CHAMFER)
    return Pos(SLIDER_CENTRE_X, GAUGE_CENTRE_Y + FEATURE_Y, (GAUGE_HEIGHT - SLIDER_HEIGHT) / 2) * slider
