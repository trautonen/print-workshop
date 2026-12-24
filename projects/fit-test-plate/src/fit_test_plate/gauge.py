"""The gauge block, with the places for the loose test pieces.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. The gauge block stands on z = 0 behind the base, centred at GAUGE_CENTRE_Y. Its cuts are modelled around
the centre of the block and moved to their place at the end.
"""

from build123d import Box, Circle, Plane, Polygon, Pos, extrude, loft
from build123d.topology import Shape

from workshop.hardware import Catalogue

from .outlines import along_x, block, engraving, hinge_gap, hinge_width, push_pin_shape, slider_outline
from .parameters import (
    CUT_OVERSHOOT,
    FEATURE_Y,
    FIRST_LAYER_CHAMFER,
    FRONT_TEXT_Y,
    GAUGE_CENTRE_Y,
    GAUGE_HEIGHT,
    HINGE_AXIS_Z,
    HINGE_CENTRE_X,
    HINGE_KNUCKLE_DIAMETER,
    HINGE_PIN_DIAMETER,
    PIN_CENTRE_X,
    PIN_HOLE_EXTRA_DEPTH,
    PIN_LENGTH,
    SD_CARD_THICKNESS,
    SD_CARD_WIDTH,
    SD_CENTRE_X,
    SD_SLOT_DEPTH,
    SLIDER_CENTRE_X,
)


def build_gauge(catalogue: Catalogue) -> Shape:
    """The gauge block with a hole for the push pin, a slot for the SD card, a channel for the slider and hinge ears."""
    gauge: Shape = block(GAUGE_HEIGHT)
    gauge = gauge - Pos(PIN_CENTRE_X, FEATURE_Y, GAUGE_HEIGHT) * push_hole(catalogue)
    gauge = gauge - Pos(SD_CENTRE_X, FEATURE_Y, GAUGE_HEIGHT) * sd_slot(catalogue)
    gauge = gauge - Pos(SLIDER_CENTRE_X, FEATURE_Y, 0) * slider_channel(catalogue)
    gauge = gauge + Pos(HINGE_CENTRE_X, FEATURE_Y, HINGE_AXIS_Z) * hinge_ears(catalogue)
    for text, x in {
        "push_together": PIN_CENTRE_X,
        "drop_in": SD_CENTRE_X,
        "sliding": SLIDER_CENTRE_X,
        "hinge": HINGE_CENTRE_X,
    }.items():
        gauge = gauge - engraving(text, x, FRONT_TEXT_Y, GAUGE_HEIGHT)
    return Pos(0, GAUGE_CENTRE_Y, 0) * gauge


def push_hole(catalogue: Catalogue) -> Shape:
    """The hole for the push pin, with its top CUT_OVERSHOOT above z = 0 and the pin pointing down."""
    return push_pin_shape(catalogue.clearance("push_together"), PIN_LENGTH + PIN_HOLE_EXTRA_DEPTH, CUT_OVERSHOOT)


def sd_slot(catalogue: Catalogue) -> Shape:
    """The slot for the SD card, centred on the Z axis, with its top above z = 0."""
    width, thickness = (catalogue.fitted(size, "drop_in") for size in (SD_CARD_WIDTH, SD_CARD_THICKNESS))
    return Pos(0, 0, (CUT_OVERSHOOT - SD_SLOT_DEPTH) / 2) * Box(width, thickness, SD_SLOT_DEPTH + CUT_OVERSHOOT)


def slider_channel(catalogue: Catalogue) -> Shape:
    """The channel for the slider through the whole gauge block, with a chamfer at the bottom."""
    outline = slider_outline(catalogue.clearance("sliding"))
    wide = slider_outline(catalogue.clearance("sliding") + FIRST_LAYER_CHAMFER)
    channel = Pos(0, 0, -CUT_OVERSHOOT) * extrude(outline, GAUGE_HEIGHT + 2 * CUT_OVERSHOOT)
    return channel + loft([wide, Plane.XY.offset(FIRST_LAYER_CHAMFER) * outline])


def hinge_ears(catalogue: Catalogue) -> Shape:
    """The ears around the axis at the origin, with feet that reach into the gauge block."""
    radius, foot_z = HINGE_KNUCKLE_DIAMETER / 2, GAUGE_HEIGHT - HINGE_AXIS_Z - CUT_OVERSHOOT
    foot = Polygon((-radius, foot_z), (radius, foot_z), (radius, 0), (-radius, 0), align=None)
    ears = along_x(Circle(radius), hinge_width(catalogue)) + along_x(foot, hinge_width(catalogue))
    gap_bottom_z = GAUGE_HEIGHT - HINGE_AXIS_Z
    gap = Pos(0, 0, gap_bottom_z + HINGE_KNUCKLE_DIAMETER) * Box(
        hinge_gap(catalogue), 4 * radius, 2 * HINGE_KNUCKLE_DIAMETER
    )
    return (
        ears
        - gap
        - along_x(Circle(catalogue.fitted(HINGE_PIN_DIAMETER, "hinge") / 2), hinge_width(catalogue) + 2 * CUT_OVERSHOOT)
    )
