"""Draws a sliced layer from above, as it lies on the plate, into an image."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import shapely
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry.base import BaseGeometry

from workshop.check import Level
from workshop.font import FONT_PATH
from workshop.slice.check import MeasuredResult
from workshop.slice.layer import Layer, LineKind, line_strings

type Colour = tuple[int, int, int]
"""Red, green and blue, each from 0 to 255."""

LINE_COLOURS: dict[LineKind, Colour] = {
    LineKind.OUTER_WALL: (220, 40, 40),
    LineKind.INNER_WALL: (255, 160, 0),
    LineKind.OVERHANG_WALL: (145, 75, 210),
    LineKind.BRIDGE: (35, 85, 225),
    LineKind.INTERNAL_BRIDGE: (0, 185, 215),
    LineKind.INTERNAL_SOLID_INFILL: (225, 95, 165),
    LineKind.FLOATING_VERTICAL_SHELL: (150, 90, 45),
    LineKind.SPARSE_INFILL: (175, 155, 25),
    LineKind.TOP_SURFACE: (150, 200, 60),
    LineKind.BOTTOM_SURFACE: (30, 145, 60),
    LineKind.GAP_INFILL: (135, 135, 135),
    LineKind.IRONING: (240, 180, 130),
    LineKind.BRIM: (105, 115, 170),
    LineKind.SKIRT: (75, 130, 130),
    LineKind.SUPPORT: (100, 215, 160),
    LineKind.SUPPORT_INTERFACE: (30, 105, 90),
    LineKind.SUPPORT_TRANSITION: (200, 160, 205),
    LineKind.SUPPORT_IRONING: (190, 140, 120),
    LineKind.PRIME_TOWER: (60, 55, 100),
    LineKind.CUSTOM: (185, 185, 185),
}
CENTRE_LINE_SHADE = 0.6  # Of the colour of the line.
BACKGROUND_COLOUR = "white"
TEXT_COLOUR = "black"
BELOW_COLOUR = "black"
MARKER_COLOUR = (240, 0, 240)  # No kind of line has a colour close to it.
# In mm of mean width. Hides most of the hairline gaps between neighbouring lines, but not all of them.
MIN_OUTLINED_WIDTH = 0.05
SUPERSAMPLING = 2  # Pillow does not smooth polygons, so the image is drawn this much larger and scaled down.
CLOSE_UP_WIDTH = 12.0  # In mm.
CLOSE_UP_MARGIN = 1.0  # In mm.
CLOSE_UP_PIXELS = 600
LAYER_PIXELS_PER_MM = 20.0
LAYER_MARGIN = 1.0  # In mm.
MARKER_RADIUS = 14  # In pixels, as are the sizes below.
MARKER_LINE_WIDTH = 2
FONT_SIZE = 18
PADDING = 8
ROW_HEIGHT = 28
SWATCH_SIZE = 18
MIN_WIDTH = 400  # Room for the legend under a small part.


@dataclass(frozen=True)
class Frame:
    """The rectangle of the plate that an image shows."""

    left: float
    front: float
    width: float
    length: float
    pixels_per_mm: float

    @property
    def size(self) -> tuple[int, int]:
        """The width and height of the image in pixels."""
        return round(self.width * self.pixels_per_mm), round(self.length * self.pixels_per_mm)

    def pixels(self, points: NDArray[np.float64]) -> NDArray[np.float64]:
        """The points (n, 2) of the plate in the pixels of the enlarged image, whose Y points down."""
        scale = self.pixels_per_mm * SUPERSAMPLING
        return (points - (self.left, self.front + self.length)) * (scale, -scale)


@dataclass(frozen=True)
class CloseUp:
    """A square of the plate around a place that a check measured."""

    title: str
    point: NDArray[np.float64]
    half_width: float

    @property
    def frame(self) -> Frame:
        left, front = self.point - self.half_width
        width = 2 * self.half_width
        return Frame(left, front, width, width, CLOSE_UP_PIXELS / width)


def draw_findings(layer: Layer, below: Layer | None, results: Sequence[MeasuredResult]) -> Image.Image:
    """Close-ups, side by side, of the worst place that each of the results has on the layer.

    At least one of the results has a place on the layer. `below` is None for the first layer.
    """
    worst_close_ups = close_ups(layer.top_z, results)
    areas = line_areas(layer)
    font = ImageFont.truetype(str(FONT_PATH), FONT_SIZE)
    width = len(worst_close_ups) * (CLOSE_UP_PIXELS + PADDING) - PADDING
    image = Image.new("RGB", (width, ROW_HEIGHT + CLOSE_UP_PIXELS), BACKGROUND_COLOUR)
    draw = ImageDraw.Draw(image)
    kinds: set[LineKind] = set()
    for number, close_up in enumerate(worst_close_ups):
        left = number * (CLOSE_UP_PIXELS + PADDING)
        lines_image, drawn_kinds = draw_lines_in_frame(layer, below, areas, close_up.frame, close_up.point)
        kinds |= drawn_kinds
        image.paste(lines_image, (left, ROW_HEIGHT))
        draw.text((left + PADDING, ROW_HEIGHT // 2), close_up.title, fill=TEXT_COLOUR, font=font, anchor="lm")
        draw.rectangle(
            (left, ROW_HEIGHT, left + CLOSE_UP_PIXELS - 1, ROW_HEIGHT + CLOSE_UP_PIXELS - 1), outline=TEXT_COLOUR
        )
    return add_legend(image, kinds, has_below=below is not None, has_marker=True)


def draw_layer(layer: Layer, below: Layer | None) -> Image.Image:
    """The whole layer, framed to its lines without the custom lines. `below` is None for the first layer."""
    areas = line_areas(layer)
    is_framed = np.array([extrusion.kind != LineKind.CUSTOM for extrusion in layer.extrusions])
    left, front, right, back = shapely.total_bounds(areas[is_framed]) + np.array([-1, -1, 1, 1]) * LAYER_MARGIN
    frame = Frame(left, front, right - left, back - front, LAYER_PIXELS_PER_MM)
    lines_image, kinds = draw_lines_in_frame(layer, below, areas, frame)
    return add_legend(lines_image, kinds, has_below=below is not None, has_marker=False)


def close_ups(z: float, results: Sequence[MeasuredResult]) -> list[CloseUp]:
    """A close-up of the worst place at height z of each result that has a place there, those of warnings first."""
    worst_close_ups: list[CloseUp] = []
    for result in sorted(results, key=lambda result: result.level != Level.WARNING):
        places = [place for place in result.places if place.z == z]
        if not places:
            continue
        place = max(places, key=lambda place: place.severity)
        # How far from the place the close-up has to reach. The place of an information result is the middle of a
        # stretch over air. That of a warning can be one end of what was measured.
        reach = place.severity / 2 if result.level == Level.INFORMATION else place.severity
        half_width = max(CLOSE_UP_WIDTH / 2, reach + CLOSE_UP_MARGIN)
        worst_close_ups.append(CloseUp(f"{result.title}, {place.severity:.1f} mm {place}", place.point, half_width))
    return worst_close_ups


def line_areas(layer: Layer) -> NDArray[np.object_]:
    """The area that each extrusion of the layer covers at its width, as one polygon each."""
    lines, half_widths = line_strings(layer.extrusions)
    return shapely.buffer(lines, half_widths)


def draw_lines_in_frame(
    layer: Layer,
    below: Layer | None,
    areas: NDArray[np.object_],
    frame: Frame,
    marked_point: NDArray[np.float64] | None = None,
) -> tuple[Image.Image, set[LineKind]]:
    """An image of the lines of the layer within the frame, and the kinds of line that it shows.

    The lines are filled in print order, so that a later line covers an earlier one as on the plate.
    """
    width, height = frame.size
    image = Image.new("RGB", (width * SUPERSAMPLING, height * SUPERSAMPLING), BACKGROUND_COLOUR)
    draw = ImageDraw.Draw(image)
    window = shapely.box(frame.left, frame.front, frame.left + frame.width, frame.front + frame.length)
    kinds: set[LineKind] = set()
    for index in np.flatnonzero(shapely.intersects(areas, window)).tolist():
        extrusion = layer.extrusions[index]
        colour = LINE_COLOURS[extrusion.kind]
        fill_polygon(image, areas[index], frame, colour)
        red, green, blue = (round(channel * CENTRE_LINE_SHADE) for channel in colour)
        draw.line(frame.pixels(extrusion.points).ravel().tolist(), fill=(red, green, blue), width=SUPERSAMPLING)
        kinds.add(extrusion.kind)
    if below is not None:
        for ring in outline_rings(below.plastic):
            outline = frame.pixels(shapely.get_coordinates(ring))
            draw.line(outline.ravel().tolist(), fill=BELOW_COLOUR, width=SUPERSAMPLING)
    if marked_point is not None:
        centre = frame.pixels(marked_point)
        radius = MARKER_RADIUS * SUPERSAMPLING
        draw.ellipse(
            (*(centre - radius), *(centre + radius)), outline=MARKER_COLOUR, width=MARKER_LINE_WIDTH * SUPERSAMPLING
        )
    return image.reduce(SUPERSAMPLING), kinds


def outline_rings(area: BaseGeometry) -> NDArray[np.object_]:
    """The borders of the area, without those of its hairline gaps and slivers."""
    rings = shapely.get_rings(shapely.get_parts(area))
    mean_widths = 2 * shapely.area(shapely.polygons(rings)) / shapely.length(rings)
    return rings[mean_widths >= MIN_OUTLINED_WIDTH]


def fill_polygon(image: Image.Image, polygon: shapely.Polygon, frame: Frame, colour: Colour) -> None:
    """Fills the polygon into the enlarged image and leaves its holes as they are."""
    outline = frame.pixels(shapely.get_coordinates(polygon.exterior))
    # Pillow has no polygons with holes, so the colour goes through a mask of the part of the image that it covers.
    low = np.clip(np.floor(outline.min(axis=0)), 0, image.size).astype(int)
    high = np.clip(np.ceil(outline.max(axis=0)) + 1, 0, image.size).astype(int)
    if np.any(high <= low):
        return
    mask = Image.new("L", tuple((high - low).tolist()), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon((outline - low).ravel().tolist(), fill=255)
    for hole in polygon.interiors:
        draw.polygon((frame.pixels(shapely.get_coordinates(hole)) - low).ravel().tolist(), fill=0)
    image.paste(colour, (*low.tolist(), *high.tolist()), mask)


def add_legend(image: Image.Image, kinds: set[LineKind], *, has_below: bool, has_marker: bool) -> Image.Image:
    """The image with a legend under it, which wraps into rows of the width of the image."""
    entries: list[tuple[str, Colour | str]] = [(kind, LINE_COLOURS[kind]) for kind in LineKind if kind in kinds]
    if has_below:
        entries.append(("outline of the plastic below", BELOW_COLOUR))
    if has_marker:
        entries.append(("place of the finding", MARKER_COLOUR))
    font = ImageFont.truetype(str(FONT_PATH), FONT_SIZE)
    width = max(image.width, MIN_WIDTH)

    positions = []
    left, row = PADDING, 0
    for label, _ in entries:
        entry_width = SWATCH_SIZE + PADDING + round(font.getlength(label)) + 3 * PADDING
        if left + entry_width > width and left > PADDING:
            left, row = PADDING, row + 1
        positions.append((left, image.height + PADDING + row * ROW_HEIGHT))
        left += entry_width

    result = Image.new("RGB", (width, image.height + (row + 1) * ROW_HEIGHT + PADDING), BACKGROUND_COLOUR)
    result.paste(image, (0, 0))
    draw = ImageDraw.Draw(result)
    for (label, colour), (left, top) in zip(entries, positions, strict=True):
        swatch = (left, top + 4, left + SWATCH_SIZE, top + 4 + SWATCH_SIZE)
        if colour == MARKER_COLOUR:
            draw.ellipse(swatch, outline=colour, width=MARKER_LINE_WIDTH)
        elif colour == BELOW_COLOUR:
            draw.rectangle(swatch, outline=colour)
        else:
            draw.rectangle(swatch, fill=colour)
        draw.text(
            (left + SWATCH_SIZE + PADDING, top + 4 + SWATCH_SIZE // 2),
            label,
            fill=TEXT_COLOUR,
            font=font,
            anchor="lm",
        )
    return result
