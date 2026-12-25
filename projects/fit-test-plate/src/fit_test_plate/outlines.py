"""Shapes that several parts share.

The origin is the centre of the base's underside. X is the width, Y is the length with the front at negative Y, and Z
points up. Each function says where its shape sits.
"""

from build123d import Plane, Pos, RectangleRounded, Sketch, Text, extrude, loft
from build123d.topology import Shape

from workshop.fonts import CAP_HEIGHT_RATIO, FONT_PATH
from workshop.hardware import Catalogue

from .parameters import (
    BLOCK_CORNER_RADIUS,
    BLOCK_LENGTH,
    BLOCK_WIDTH,
    CUT_OVERSHOOT,
    HINGE_EAR_THICKNESS,
    HINGE_LEAF_WIDTH,
    PIN_CORNER_RADIUS,
    PIN_ROOT_FLARE,
    PIN_WIDTH,
    SLIDER_CORNER_RADIUS,
    SLIDER_WIDTH,
    TEXT_DEPTH,
    TEXT_HEIGHT,
)


def block(height: float) -> Shape:
    """A rounded block centred on the Z axis, standing on z = 0."""
    return extrude(RectangleRounded(BLOCK_WIDTH, BLOCK_LENGTH, BLOCK_CORNER_RADIUS), height)


def engraving(text: str, centre_x: float, centre_y: float, surface_z: float) -> Shape:
    """The text centred at the given point, to cut from a surface at surface_z."""
    letters = Text(text, TEXT_HEIGHT / CAP_HEIGHT_RATIO, font_path=str(FONT_PATH))
    return Pos(centre_x, centre_y, surface_z - TEXT_DEPTH) * extrude(letters, TEXT_DEPTH + CUT_OVERSHOOT)


def push_pin_shape(clearance_per_side: float, length: float, top: float) -> Shape:
    """The pin pointing down from z = 0, with its flared root. The pin and its hole both use this outline."""

    def outline(grow: float) -> Sketch:
        """The square of the pin, grown by the given distance on each side."""
        width = PIN_WIDTH + 2 * (clearance_per_side + grow)
        return RectangleRounded(width, width, PIN_CORNER_RADIUS + clearance_per_side + grow)

    straight = Pos(0, 0, -length) * extrude(outline(0), length)
    root = loft([Plane.XY.offset(-PIN_ROOT_FLARE) * outline(0), outline(PIN_ROOT_FLARE)])
    pin: Shape = straight + root
    return pin + extrude(outline(PIN_ROOT_FLARE), top) if top else pin


def slider_outline(clearance_per_side: float) -> Sketch:
    """The square of the slider, grown by the clearance on each side."""
    width = SLIDER_WIDTH + 2 * clearance_per_side
    return RectangleRounded(width, width, SLIDER_CORNER_RADIUS + clearance_per_side)


def along_x(outline: Sketch, width: float) -> Shape:
    """An outline drawn in Y and Z, extruded to both sides of x = 0."""
    return extrude(Plane.YZ * outline, width / 2, both=True)


def hinge_gap(catalogue: Catalogue) -> float:
    """The width between the ears of the gauge block, along the pin."""
    return catalogue.fitted(HINGE_LEAF_WIDTH, "hinge")


def hinge_width(catalogue: Catalogue) -> float:
    """The width of the gauge block's ears and the gap between them, along the pin."""
    return hinge_gap(catalogue) + 2 * HINGE_EAR_THICKNESS
