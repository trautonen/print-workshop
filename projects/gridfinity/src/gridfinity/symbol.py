"""Fastener symbols for labels, centred on the origin.

X runs along the line of text and Y up the label face, as seen from above. The symbols are flat sketches in the
plane z = 0, and Z is normal to the label face.

A screw is its head from the side, head up, next to its head from above. The proportions follow the M3 to M5 sizes of
each standard. The numbers in this module are those proportions, relative to the size that they are multiplied with.
"""

import math
from collections.abc import Callable

from build123d import Align, Circle, Ellipse, Polygon, Pos, Rectangle, RectangleRounded, RegularPolygon, Rot, Sketch

from workshop.error import WorkshopError

from .parameters import SYMBOL_HEX_FACE_GAP, SYMBOL_SHANK_OVERLAP
from .profile import as_sketch

HEAD_WIDTH_RATIO = 0.85  # Of the symbol's height.
SHANK_WIDTH_RATIO = 0.5  # Of the head's width.
BAR_WIDTH_RATIO = 0.13  # Of the head's width, for a slot or a cross.
VIEW_GAP_RATIO = 0.12  # Of the symbol's height, between the two views of a screw.

ABOVE = (Align.CENTER, Align.MIN)
BELOW = (Align.CENTER, Align.MAX)


def symbol(words: list[str], height: float) -> Sketch:
    """The symbol for the words between the braces of a label, `height` tall."""
    written = f"{{{' '.join(words)}}}"
    match words:
        case ["nut"]:
            return as_sketch(hexagon(height, flat_on_top=True) - Circle(0.655 * height / 2))
        case ["washer"]:
            return as_sketch(Circle(height / 2) - Circle(0.549 * height / 2))
        case ["screw"]:
            return screw_symbol(written, "button", "hex", height)
        case ["screw", head]:
            return screw_symbol(written, head, "hex", height)
        case ["screw", "hex", drive] if drive != "hex":
            raise WorkshopError(f'label symbol "{written}": a hex head is driven by its outside. Give no drive')
        case ["screw", head, drive]:
            return screw_symbol(written, head, drive, height)
    raise WorkshopError(
        f'label symbol "{written}": there is no such symbol. Symbols: {{screw [head] [drive]}}, {{nut}}, {{washer}}'
    )


def screw_symbol(written: str, head: str, drive: str, height: float) -> Sketch:
    """The side view of a screw with its view from above on its right. `written` is the name that messages show."""
    if head not in HEADS:
        raise WorkshopError(f'label symbol "{written}": there is no screw head "{head}". Heads: {", ".join(HEADS)}')
    if drive not in DRIVES:
        raise WorkshopError(f'label symbol "{written}": there is no screw drive "{drive}". Drives: {", ".join(DRIVES)}')
    side_view = screw_from_the_side(head, height)
    top_view = hexagon(height, flat_on_top=True) if head == "hex" else Circle(height / 2) - DRIVES[drive](height)
    left_x = side_view.bounding_box().max.X + VIEW_GAP_RATIO * height
    return as_sketch(side_view + Pos(left_x - top_view.bounding_box().min.X) * top_view)


def screw_from_the_side(head: str, height: float) -> Sketch:
    """The head on top of the shank, `height` tall in total and centred on the origin."""
    head_width = HEAD_WIDTH_RATIO * height
    head_height_ratio, build_head = HEADS[head]
    head_height = head_height_ratio * head_width
    shank_width, shank_height = SHANK_WIDTH_RATIO * head_width, height - head_height
    shank = Rectangle(shank_width, shank_height + SYMBOL_SHANK_OVERLAP, align=ABOVE)
    return as_sketch(Pos(0, -height / 2) * (Pos(0, shank_height) * build_head(head_width, head_height) + shank))


# Heads from the side, standing on y = 0.


def button_head(width: float, height: float) -> Sketch:
    """A plain dome."""
    return dome(width, height)


def flange_head(width: float, height: float) -> Sketch:
    """A dome on a thin flange."""
    flange_height = 0.08 * width
    return as_sketch(dome(0.8 * width, height - flange_height) + Rectangle(width, flange_height, align=ABOVE))


def dome(width: float, height: float) -> Sketch:
    """The upper half of an ellipse."""
    return as_sketch(Ellipse(width / 2, height) - Rectangle(width, height, align=BELOW))


def socket_head(width: float, height: float) -> Sketch:
    """A cylinder with a chamfered top."""
    side_x, chamfer = width / 2, 0.08 * width
    return Polygon(
        (-side_x, 0),
        (side_x, 0),
        (side_x, height - chamfer),
        (side_x - chamfer, height),
        (-side_x + chamfer, height),
        (-side_x, height - chamfer),
    )


def countersunk_head(width: float, height: float) -> Sketch:
    """A head that narrows from the full width at the top to the width of the shank."""
    top_x, bottom_x = width / 2, SHANK_WIDTH_RATIO * width / 2
    return Polygon((-top_x, height), (-bottom_x, 0), (bottom_x, 0), (top_x, height))


def pan_head(width: float, height: float) -> Sketch:
    """A flat top with round edges."""
    return as_sketch(
        RectangleRounded(width, height, 0.45 * height, align=ABOVE) + Rectangle(width, height / 2, align=ABOVE)
    )


def hex_head(width: float, height: float) -> Sketch:
    """Three faces of the hexagon, seen across its corners."""
    line = Pos(0, SYMBOL_HEX_FACE_GAP) * Rectangle(SYMBOL_HEX_FACE_GAP, height - 2 * SYMBOL_HEX_FACE_GAP, align=ABOVE)
    return as_sketch(Rectangle(width, height, align=ABOVE) - [Pos(x) * line for x in (-width / 4, width / 4)])


# The recess of each drive from above, for a head `size` across.


def hex_recess(size: float) -> Sketch:
    """A hexagon with a corner on top."""
    return hexagon(0.6 * size, flat_on_top=False)


def torx_recess(size: float) -> Sketch:
    """A circle with six round notches."""
    radius = 0.25 * size
    notch = Pos(1.2 * radius) * Circle(0.42 * radius)
    return as_sketch(Circle(radius) - [Rot(0, 0, angle) * notch for angle in range(30, 390, 60)])


def phillips_recess(size: float) -> Sketch:
    """A cross with a round centre."""
    length, width = 0.62 * size, BAR_WIDTH_RATIO * size
    return as_sketch(Rectangle(length, width) + Rectangle(width, length) + Circle(0.12 * size))


def pozidriv_recess(size: float) -> Sketch:
    """A cross with a round centre and thin diagonal ticks."""
    # The ticks run through the centre: ticks that stop at the centre circle leave slivers beside the arms.
    tick = Rectangle(0.56 * size, 0.07 * size)
    return as_sketch(phillips_recess(size) + [Rot(0, 0, angle) * tick for angle in (45, 135)])


def slot_recess(size: float) -> Sketch:
    """One bar along X."""
    return Rectangle(0.75 * size, BAR_WIDTH_RATIO * size)


def square_recess(size: float) -> Sketch:
    """A square with its sides along X and Y."""
    return Rectangle(0.32 * size, 0.32 * size)


def hexagon(across_flats: float, *, flat_on_top: bool) -> Sketch:
    """A hexagon measured between opposite faces, with a face on top when `flat_on_top` and a corner otherwise."""
    radius = across_flats / math.sqrt(3)
    return RegularPolygon(radius, 6, rotation=0 if flat_on_top else 30)


# The height of each head, to its width, and the function that draws it.
HEADS: dict[str, tuple[float, Callable[[float, float], Sketch]]] = {
    "button": (0.29, button_head),  # ISO 7380.
    "socket": (0.55, socket_head),  # ISO 4762.
    "countersunk": ((1 - SHANK_WIDTH_RATIO) / 2, countersunk_head),  # ISO 10642, a 90 degree cone.
    "pan": (0.38, pan_head),  # ISO 7045 and 14583.
    "flange": (0.29, flange_head),  # ISO 7380-2.
    "hex": (0.4, hex_head),  # ISO 4017.
}
DRIVES: dict[str, Callable[[float], Sketch]] = {
    "hex": hex_recess,
    "torx": torx_recess,
    "phillips": phillips_recess,
    "pozidriv": pozidriv_recess,
    "slot": slot_recess,
    "square": square_recess,
}
