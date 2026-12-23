"""Fastener symbols for labels, drawn as seen from above and centred on the origin."""

import math

from build123d import Axis, Circle, Ellipse, Polygon, Pos, Rectangle, RectangleRounded
from build123d.topology import Shape

from workshop.errors import WorkshopError

from .parameters import HEAD_WIDTH, HEX_HEAD_GAP, SHANK_WIDTH

SCREW_HEADS = ("button", "socket", "countersunk", "pan", "flange", "hex")
SCREW_DRIVES = ("hex", "torx", "phillips", "pozidriv", "slot", "square")


def symbol(words: list[str], height: float) -> Shape:
    """Fastener symbol `height` tall, centred vertically on the origin."""
    name, options = (words[0], words[1:]) if words else ("", [])
    if name == "screw":
        head = options[0] if options else "button"
        drive = options[1] if len(options) > 1 else "hex"
        if len(options) > 2:
            raise WorkshopError(f"{{screw {' '.join(options)}}}: give at most a head and a drive")
        return screw_symbol(head, drive, height)
    if options:
        raise WorkshopError(f"{{{name}}} takes no options")
    if name == "nut":
        return hexagon(height, flat_on_top=True) - Circle(0.655 * height / 2)
    if name == "washer":
        return Circle(height / 2) - Circle(0.549 * height / 2)
    raise WorkshopError(f"unknown label symbol {{{name}}}, use {{screw [head] [drive]}}, {{nut}} or {{washer}}")


def screw_symbol(head: str, drive: str, height: float) -> Shape:
    """Head from the side, then the head from above with its drive."""
    profile = head_profile(head, height)
    if head == "hex":
        if drive != "hex":
            raise WorkshopError(f"{{screw hex {drive}}}: a hex head is driven by its outside, give no drive")
        top_view = hexagon(height, flat_on_top=True)
    else:
        top_view = Circle(height / 2) - drive_recess(drive, height)
    gap = 0.12 * height
    left = profile.bounding_box().max.X + gap
    return profile + at(left - top_view.bounding_box().min.X, 0, top_view)


def head_profile(name: str, height: float) -> Shape:
    width = HEAD_WIDTH * height
    top = height / 2

    def shank(head_height: float) -> Shape:
        length = height - head_height
        return at(0, -top + length / 2 + 0.05, Rectangle(SHANK_WIDTH * width, length + 0.1))

    if name == "button":  # ISO 7380 dome
        k = 0.29 * width
        dome = at(0, top - k, Ellipse(width / 2, k)) - at(0, top - 1.5 * k, Rectangle(width, k))
        return dome + shank(k)
    if name == "socket":  # ISO 4762 cylinder head
        k = 0.55 * width
        chamfer_size = 0.08 * width
        head = Polygon(
            (-width / 2, top - k),
            (width / 2, top - k),
            (width / 2, top - chamfer_size),
            (width / 2 - chamfer_size, top),
            (-width / 2 + chamfer_size, top),
            (-width / 2, top - chamfer_size),
        )
        return head + shank(k)
    if name == "countersunk":  # ISO 10642, 90 degree cone
        k = (width - SHANK_WIDTH * width) / 2
        head = Polygon(
            (-width / 2, top), (-SHANK_WIDTH * width / 2, top - k), (SHANK_WIDTH * width / 2, top - k), (width / 2, top)
        )
        return head + shank(k)
    if name == "pan":  # ISO 7045 / 14583, flat top with round edges
        k = 0.38 * width
        head = at(0, top - k / 2, RectangleRounded(width, k, 0.45 * k)) + at(0, top - 0.75 * k, Rectangle(width, k / 2))
        return head + shank(k)
    if name == "flange":  # ISO 7380-2, dome on a thin flange
        k = 0.29 * width
        flange = 0.08 * width
        dome = at(0, top - k, Ellipse(0.4 * width, k - flange)) - at(0, top - 1.5 * k, Rectangle(width, k))
        return dome + at(0, top - k + flange / 2, Rectangle(width, flange)) + shank(k)
    if name == "hex":  # ISO 4017, three faces of the hex seen across the corners
        k = 0.4 * width
        head: Shape = at(0, top - k / 2, Rectangle(width, k))
        for x in (-width / 4, width / 4):
            head = head - at(x, top - k / 2, Rectangle(HEX_HEAD_GAP, k - 2 * HEX_HEAD_GAP))
        return head + shank(k)
    raise WorkshopError(f"unknown screw head {name!r}, use {', '.join(SCREW_HEADS)}")


def drive_recess(name: str, height: float) -> Shape:
    """Recess of a drive, centred on the origin, for a head `height` across."""
    bar = 0.13 * height
    if name == "hex":
        return hexagon(0.60 * height, flat_on_top=False)
    if name == "torx":
        radius = 0.25 * height
        recess: Shape = Circle(radius)
        for k in range(6):
            angle = math.radians(30 + 60 * k)
            recess = recess - at(1.2 * radius * math.cos(angle), 1.2 * radius * math.sin(angle), Circle(0.42 * radius))
        return recess
    if name in ("phillips", "pozidriv"):
        arm = 0.62 * height
        recess = Rectangle(arm, bar) + Rectangle(bar, arm) + Circle(0.12 * height)
        if name == "pozidriv":
            # The ticks run through the centre: ticks that stop at the centre circle leave slivers beside the arms.
            for angle in (45, 135):
                recess = recess + Rectangle(0.56 * height, 0.07 * height).rotate(Axis.Z, angle)
        return recess
    if name == "slot":
        return Rectangle(0.75 * height, bar)
    if name == "square":
        return Rectangle(0.32 * height, 0.32 * height)
    raise WorkshopError(f"unknown screw drive {name!r}, use {', '.join(SCREW_DRIVES)}")


def hexagon(across_flats: float, *, flat_on_top: bool) -> Shape:
    radius = across_flats / math.sqrt(3)
    start = 0 if flat_on_top else 30
    return Polygon(
        *[
            (radius * math.cos(math.radians(start + 60 * k)), radius * math.sin(math.radians(start + 60 * k)))
            for k in range(6)
        ]
    )


def at(x: float, y: float, outline: Shape) -> Shape:
    return Pos(x, y) * outline
