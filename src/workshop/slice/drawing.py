"""Draws a sliced layer from above, as it lies on the plate, into an image on a sheet.

The image of the findings on a layer has a close-up of the worst place of each. The image of a whole layer has rulers in
plate coordinates.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import shapely
from numpy.typing import NDArray
from PIL import Image, ImageColor, ImageDraw
from shapely.geometry.base import BaseGeometry

from workshop.check import Level
from workshop.font import IMAGE_FONT_MEDIUM, IMAGE_FONT_REGULAR
from workshop.image import style
from workshop.image.flat import (
    PLOT_WIDTH,
    Frame,
    draw_rulers,
    fill_polygon,
    fit_scale,
    frame_plot,
    outline_polygon,
    plot_legend_top_y,
)
from workshop.image.sheet import (
    CONTENT_TOP_Y,
    LegendEntry,
    Swatch,
    column_left_x,
    column_width,
    draw_legend,
    draw_ring,
    draw_scale_bar,
    draw_title,
    encode_png,
    format_size,
    load_font,
    new_legend_sheet,
    paste_bordered,
)
from workshop.slice.check import MeasuredResult
from workshop.slice.image import Slicer
from workshop.slice.layer import Layer, LineKind, line_strings

# The lines of a sliced layer, by the kind that the slicer gives them.
# None is a magenta, because style.ACCENT marks the place of a finding.
LINE_KIND_COLOURS: dict[LineKind, str] = {
    LineKind.OUTER_WALL: "#a83a2a",
    LineKind.INNER_WALL: "#f0ae55",
    LineKind.OVERHANG_WALL: "#7a5cc0",
    LineKind.BRIDGE: "#2f6fb7",
    LineKind.INTERNAL_BRIDGE: "#6fc3d8",
    LineKind.INTERNAL_SOLID_INFILL: "#b79bd8",
    LineKind.FLOATING_VERTICAL_SHELL: "#8a5a3a",
    LineKind.SPARSE_INFILL: "#a59a35",
    LineKind.TOP_SURFACE: "#c5e8a8",
    LineKind.BOTTOM_SURFACE: "#3f8a57",
    LineKind.GAP_INFILL: "#8c959f",
    LineKind.IRONING: "#f2c9a8",
    LineKind.BRIM: "#7f8fc4",
    LineKind.SKIRT: "#5f9ea0",
    LineKind.SUPPORT: "#7fd6b0",
    LineKind.SUPPORT_INTERFACE: "#2f7f6f",
    LineKind.SUPPORT_TRANSITION: "#cdb4d6",
    LineKind.SUPPORT_IRONING: "#b89684",
    LineKind.PRIME_TOWER: "#4a4a78",
    LineKind.CUSTOM: "#c4c9cf",
}
CENTRE_LINE_SHADE = 0.6  # Of the colour of the line.
# In mm of mean width. Hides most of the hairline gaps between neighbouring lines, but not all of them.
MIN_OUTLINED_WIDTH = 0.05
CLOSE_UP_WIDTH = 12.0  # In mm.
CLOSE_UP_MARGIN = 1.0  # In mm.
# The smallest scale bar of a close-up, in pixels. With it, a 12 mm close-up in two columns gets a bar of 2 mm.
MIN_CLOSE_UP_SCALE_BAR_LENGTH = 120
MAX_LAYER_PIXELS_PER_MM = 40.0
# Below this scale in pixels per mm, centre lines and a wide outline of the plastic below would hide the wall colours.
MIN_DETAIL_PIXELS_PER_MM = 10.0
PANEL_HEADINGS_HEIGHT = style.HEADING_SIZE + style.NOTE_SIZE + 2 * style.PADDING  # Above the drawing of a panel.


@dataclass(frozen=True)
class SlicedLayer:
    """A layer of a part as a slicer sliced it."""

    part: str
    slicer: Slicer
    number: int
    """Counted from 1 at the plate."""
    layer: Layer
    below: Layer | None
    """None for the first layer."""

    @property
    def title(self) -> str:
        return f"{self.part} · layer {self.number} · z = {self.layer.top_z:g} mm"


@dataclass(frozen=True)
class CloseUp:
    """A square of the plate around a place that a check measured."""

    heading: str
    measured: str
    """The value that the check measured and where it did."""
    point: NDArray[np.float64]
    half_width: float


@dataclass(frozen=True)
class Panel:
    """One of the drawings that stand side by side in the image of the findings, with the lines above it."""

    heading: str
    note: str
    drawing: Image.Image
    kinds: set[LineKind]
    """The kinds of line that the drawing shows."""


def draw_findings(sliced_layer: SlicedLayer, results: Sequence[MeasuredResult]) -> bytes:
    """Close-ups of the worst place that each of the results has on the layer, as a PNG file.

    At least one of the results has a place on the layer. A single close-up has the whole layer beside it.
    """
    worst_close_ups = close_ups(sliced_layer.layer.top_z, results)
    areas = line_areas(sliced_layer.layer)
    column_count = 2 if len(worst_close_ups) <= 2 else 3
    width = column_width(column_count)
    panels = [close_up_panel(sliced_layer, areas, close_up, width) for close_up in worst_close_ups]
    if len(worst_close_ups) == 1:
        panels.append(whole_layer_panel(sliced_layer, areas, worst_close_ups[0].point, width))
    kinds = set[LineKind]().union(*(panel.kinds for panel in panels))
    entries = legend_entries(kinds, has_below=sliced_layer.below is not None, has_ring=True)

    row_pitch = PANEL_HEADINGS_HEIGHT + width + style.GAP
    legend_top_y = CONTENT_TOP_Y + math.ceil(len(panels) / column_count) * row_pitch
    image = new_legend_sheet(entries, legend_top_y)
    draw = ImageDraw.Draw(image)
    findings = f"{len(worst_close_ups)} finding{'' if len(worst_close_ups) == 1 else 's'}"
    note = f"sliced with {sliced_layer.slicer} · {findings} · each close-up is centred on the worst place"
    draw_title(draw, sliced_layer.title, note)
    heading_font = load_font(IMAGE_FONT_MEDIUM, style.HEADING_SIZE)
    note_font = load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE)
    for index, panel in enumerate(panels):
        row, column = divmod(index, column_count)
        left_x, top_y = column_left_x(column, width), CONTENT_TOP_Y + row * row_pitch
        draw.text((left_x, top_y), panel.heading, fill=style.INK, font=heading_font)
        draw.text((left_x, top_y + style.HEADING_SIZE + style.PADDING), panel.note, fill=style.MUTED, font=note_font)
        paste_bordered(image, panel.drawing, (left_x, top_y + PANEL_HEADINGS_HEIGHT))
    draw_legend(image, entries, legend_top_y)
    return encode_png(image)


def draw_layer(sliced_layer: SlicedLayer) -> bytes:
    """The whole layer, framed to its lines without the custom lines, as a PNG file."""
    areas = line_areas(sliced_layer.layer)
    lowest, highest = framed_bounds(sliced_layer.layer, areas)
    frame = frame_plot(lowest, highest, max_height=PLOT_WIDTH, max_pixels_per_mm=MAX_LAYER_PIXELS_PER_MM)
    plot, kinds = draw_plot(sliced_layer, areas, frame)
    entries = legend_entries(kinds, has_below=sliced_layer.below is not None, has_ring=False)

    legend_top_y = plot_legend_top_y(frame)
    image = new_legend_sheet(entries, legend_top_y)
    draw = ImageDraw.Draw(image)
    size = format_size(highest - lowest)
    note = f"sliced with {sliced_layer.slicer} · {size} · seen from above, in plate coordinates"
    draw_title(draw, sliced_layer.title, note)
    image.paste(plot, (frame.left, frame.top))
    draw_rulers(draw, frame, ("x", "y"))
    draw_legend(image, entries, legend_top_y)
    return encode_png(image)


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
        x, y = place.point
        measured = f"{place.severity:.1f} mm at x {x:.1f}, y {y:.1f}"
        worst_close_ups.append(CloseUp(f"{result.level}: {result.title}", measured, place.point, half_width))
    return worst_close_ups


def close_up_panel(sliced_layer: SlicedLayer, areas: NDArray[np.object_], close_up: CloseUp, width: int) -> Panel:
    """The close-up as a square panel of this width in pixels, with a ring at its place and a scale bar."""
    x, y = close_up.point
    scale = width / (2 * close_up.half_width)
    frame = Frame((float(x), float(y)), scale, left=0, top=0, width=width, height=width)
    plot, kinds = draw_plot(sliced_layer, areas, frame, close_up.point)
    scale_bar_edge = width - 2 * style.PADDING
    draw_scale_bar(
        ImageDraw.Draw(plot),
        scale,
        corner=(scale_bar_edge, scale_bar_edge),
        smallest_length=MIN_CLOSE_UP_SCALE_BAR_LENGTH,
        has_box=True,
    )
    return Panel(close_up.heading, close_up.measured, plot, kinds)


def whole_layer_panel(
    sliced_layer: SlicedLayer, areas: NDArray[np.object_], marked_point: NDArray[np.float64], width: int
) -> Panel:
    """The whole layer as a square panel of this width in pixels, with a ring at the marked point."""
    lowest, highest = framed_bounds(sliced_layer.layer, areas)
    extents = highest - lowest
    x, y = (lowest + highest) / 2
    scale = fit_scale(extents, (width, width), MAX_LAYER_PIXELS_PER_MM)
    frame = Frame((float(x), float(y)), scale, left=0, top=0, width=width, height=width)
    plot, kinds = draw_plot(sliced_layer, areas, frame, marked_point)
    return Panel("whole layer", format_size(extents), plot, kinds)


def line_areas(layer: Layer) -> NDArray[np.object_]:
    """The area that each extrusion of the layer covers at its width, as one polygon each."""
    lines, half_widths = line_strings(layer.extrusions)
    return shapely.buffer(lines, half_widths)


def framed_bounds(layer: Layer, areas: NDArray[np.object_]) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """The lowest and highest corner of the lines of the layer without the custom lines, from their areas."""
    is_framed = np.array([extrusion.kind != LineKind.CUSTOM for extrusion in layer.extrusions])
    lowest, highest = shapely.total_bounds(areas[is_framed]).reshape(2, 2)
    return lowest, highest


def draw_plot(
    sliced_layer: SlicedLayer,
    areas: NDArray[np.object_],
    frame: Frame,
    marked_point: NDArray[np.float64] | None = None,
) -> tuple[Image.Image, set[LineKind]]:
    """An image of the lines of the layer within the frame, and the kinds of line that it shows.

    The lines are filled in print order, so that a later line covers an earlier one as on the plate.
    """
    size = (frame.width * style.SUPERSAMPLING, frame.height * style.SUPERSAMPLING)
    plot = Image.new("RGB", size, style.PAPER)
    draw = ImageDraw.Draw(plot)
    window = shapely.box(*frame.lowest, *frame.highest)
    is_detailed = frame.pixels_per_mm >= MIN_DETAIL_PIXELS_PER_MM
    kinds: set[LineKind] = set()
    for index in np.flatnonzero(shapely.intersects(areas, window)).tolist():
        extrusion = sliced_layer.layer.extrusions[index]
        colour = LINE_KIND_COLOURS[extrusion.kind]
        fill_polygon(plot, areas[index], frame, colour)
        if is_detailed:
            red, green, blue = (round(channel * CENTRE_LINE_SHADE) for channel in ImageColor.getrgb(colour))
            points = frame.enlarged_pixels(extrusion.points).ravel().tolist()
            draw.line(points, fill=(red, green, blue), width=style.SUPERSAMPLING)
        kinds.add(extrusion.kind)
    if sliced_layer.below is not None:
        line_width = style.LINE_WIDTH if is_detailed else 1
        for area in outlined_areas(sliced_layer.below.plastic):
            outline_polygon(draw, area, frame, line_width)
    if marked_point is not None:
        x, y = frame.enlarged_pixels(marked_point)
        draw_ring(draw, (float(x), float(y)))
    return plot.reduce(style.SUPERSAMPLING), kinds


def outlined_areas(area: BaseGeometry) -> NDArray[np.object_]:
    """The polygon inside each border of the area, without those of its hairline gaps and slivers."""
    rings = shapely.get_rings(shapely.get_parts(area))
    polygons = np.asarray(shapely.polygons(rings))
    mean_widths = 2 * shapely.area(polygons) / shapely.length(rings)
    return polygons[mean_widths >= MIN_OUTLINED_WIDTH]


def legend_entries(kinds: set[LineKind], *, has_below: bool, has_ring: bool) -> list[LegendEntry]:
    """The entries of the legend of an image that shows these kinds of line."""
    entries: list[LegendEntry] = [(kind, LINE_KIND_COLOURS[kind]) for kind in LineKind if kind in kinds]
    if has_below:
        entries.append(("outline of the plastic below", Swatch.OUTLINE))
    if has_ring:
        entries.append(("place of the finding", Swatch.RING))
    return entries
