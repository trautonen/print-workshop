"""Draws a cut flat and to scale on a sheet, with rulers, a legend and a mark at the smallest gap."""

import itertools
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
import shapely
from numpy.typing import NDArray
from PIL import Image, ImageDraw
from shapely.geometry.base import BaseGeometry

from workshop.font import IMAGE_FONT_REGULAR
from workshop.image import style
from workshop.image.flat import (
    RULER_BOTTOM_HEIGHT,
    RULER_LEFT_WIDTH,
    RULER_TOP_HEIGHT,
    Frame,
    draw_rulers,
    fill_polygon,
    outline_polygon,
)
from workshop.image.sheet import (
    CONTENT_TOP_Y,
    CONTENT_WIDTH,
    draw_legend,
    draw_ring,
    draw_title,
    encode_png,
    legend_height,
    load_font,
    new_sheet,
)
from workshop.model import ASSEMBLY_NAME
from workshop.render.drawing import AXES
from workshop.render.section import Contact, Cut, CutBody, CutPlane, Gap, Window, format_number

MIN_PLOT_HEIGHT = 240
# The dimension of a gap, in pixels. Its two points are at least MIN_DIMENSION_LENGTH apart, or it is a ring.
MIN_DIMENSION_LENGTH = 16
MIN_INNER_ARROWS_LENGTH = 56  # Between closer points, the arrows stand outside and point inwards.
ARROW_LENGTH = 14
ARROW_HALF_WIDTH = 5
OUTER_ARROW_LENGTH = 22  # With its tail, within style.PANEL_INSET, so that the plot does not cut it.
# The place of the number of a gap, in pixels.
NUMBER_PADDING = 6
NUMBER_CLEARANCE = 3  # Between the box of the number and the outlines and the mark.
NUMBER_DISTANCES = (24, 40, 64, 96, 144, 208, 304)  # From the mark.
MIN_LEADER_ANGLE = 30  # In degrees from the dimension line. A flatter line to the number looks like a doubled line.
# Where a number can lie from the mark, as (across, down) in the image: the diagonals first, up before down.
NUMBER_DIRECTIONS = ((1, -1), (-1, -1), (1, 1), (-1, 1), (0, -1), (0, 1), (1, 0), (-1, 0))

type Pixel = tuple[float, float]
type Box = tuple[float, float, float, float]
"""The left, top, right and bottom edges of a rectangle in pixels."""
type GapEnds = tuple[Pixel, Pixel]
"""The two ends of a gap, in pixels from the top left corner of the plot at its final size."""


@dataclass(frozen=True)
class Dimension:
    """The shape of the dimension line between the ends of a gap."""

    along: NDArray[np.float64]
    """The unit vector from the first end to the second."""
    has_inner_arrows: bool
    """Whether the arrows stand between the ends and point outwards. Otherwise they stand outside and point inwards."""
    reach: float
    """How far the mark runs past each end, in pixels."""

    @property
    def across(self) -> NDArray[np.float64]:
        """The unit vector square to `along`."""
        return np.array([-self.along[1], self.along[0]])


def draw_section(cut: Cut, plane: CutPlane, window: Window | None, part: str | None) -> bytes:
    """The drawing of a cut of one part, or of the assembly when `part` is None, as a PNG file.

    The drawing of the assembly has the hardware and the overlaps, and marks the smallest gap. With a window, the
    drawing is framed to the window.
    """
    parts = cut.parts if part is None else {part: cut.parts[part]}
    hardware = cut.hardware if part is None else []
    shared = cut.shared if part is None else []
    bodies = [*itertools.chain.from_iterable(parts.values()), *hardware]
    total_bounds = shapely.total_bounds([polygon for body in bodies for polygon in body.polygons])
    lowest, highest = total_bounds.reshape(2, 2)
    size = highest - lowest
    if window is not None:
        half_size = np.array([window.width, window.height]) / 2
        lowest, highest = window.centre - half_size, window.centre + half_size
    frame = frame_cut(lowest, highest)

    title = f"{part or ASSEMBLY_NAME} · section {plane.axis} = {format_number(plane.position)}"
    note = f"{size[0]:.2f} \N{MULTIPLICATION SIGN} {size[1]:.2f} mm"
    apart = [gap for gap in cut.gaps if gap.contact == Contact.APART] if part is None else []
    gap = min(apart, key=lambda gap: gap.distance, default=None)
    if gap is not None:
        note += f" · smallest gap {gap.distance:.2f} mm between {gap.first} and {gap.second}"
    entries = [(name, part_bodies[0].colour) for name, part_bodies in parts.items()]
    if hardware:
        entries.append(("hardware", style.HARDWARE))
    if shared:
        entries.append(("overlap", style.ACCENT))

    legend_top_y = frame.top + frame.height + RULER_BOTTOM_HEIGHT + style.GAP
    image = new_sheet(legend_top_y + legend_height([label for label, _ in entries]) - CONTENT_TOP_Y)
    draw = ImageDraw.Draw(image)
    draw_title(draw, title, note)
    ends = None if gap is None else gap_ends(gap, plane, frame)
    areas = [*bodies, *shared]
    image.paste(draw_plot(frame, areas, ends), (frame.left, frame.top))
    right_axis, up_axis = (AXES[index] for index in plane.drawing_axes)
    draw_rulers(draw, frame, (right_axis, up_axis))
    if gap is not None and ends is not None:
        draw_number(draw, f"{gap.distance:.2f} mm", frame, ends, areas)
    draw_legend(draw, entries, legend_top_y)
    return encode_png(image)


def frame_cut(lowest: NDArray[np.float64], highest: NDArray[np.float64]) -> Frame:
    """The plot of the rectangle in mm from `lowest` to `highest`, below the title and beside the rulers.

    The plot takes the width of the content, and the rectangle fills it up to the inset. The height of the plot stays
    within MIN_PLOT_HEIGHT and MAX_PANEL_HEIGHT. A rectangle that would be taller is scaled down to fit.
    """
    width = CONTENT_WIDTH - RULER_LEFT_WIDTH
    extents = highest - lowest
    pixels_per_mm = min(
        (width - 2 * style.PANEL_INSET) / extents[0], (style.MAX_PANEL_HEIGHT - 2 * style.PANEL_INSET) / extents[1]
    )
    height = max(MIN_PLOT_HEIGHT, round(extents[1] * pixels_per_mm) + 2 * style.PANEL_INSET)
    centre = (lowest + highest) / 2
    return Frame(
        (float(centre[0]), float(centre[1])),
        float(pixels_per_mm),
        left=style.MARGIN + RULER_LEFT_WIDTH,
        top=CONTENT_TOP_Y + RULER_TOP_HEIGHT,
        width=width,
        height=height,
    )


def gap_ends(gap: Gap, plane: CutPlane, frame: Frame) -> GapEnds:
    """The places of the two points of the gap in the plot."""
    points = np.array([gap.first_point, gap.second_point])[:, list(plane.drawing_axes)]
    first, second = frame.pixels_from_corner(points).tolist()
    return (first[0], first[1]), (second[0], second[1])


def draw_plot(frame: Frame, bodies: Sequence[CutBody], ends: GapEnds | None) -> Image.Image:
    """The areas of a cut with the mark of a gap between `ends`, as an image of the frame.

    A later body lies on top of an earlier one.
    """
    size = (frame.width * style.SUPERSAMPLING, frame.height * style.SUPERSAMPLING)
    plot = Image.new("RGB", size, style.PAPER)
    # All fills come first, so that none covers the outline between two areas.
    for body in bodies:
        for polygon in body.polygons:
            fill_polygon(plot, polygon, frame, body.colour)
    draw = ImageDraw.Draw(plot)
    for body in bodies:
        for polygon in body.polygons:
            outline_polygon(draw, polygon, frame)
    if ends is not None:
        draw_gap_mark(draw, ends)
    return plot.reduce(style.SUPERSAMPLING)


def gap_middle(ends: GapEnds) -> NDArray[np.float64]:
    """The point halfway between the ends of a gap, in the pixels of the plot."""
    return np.mean(ends, axis=0)


def gap_dimension(ends: GapEnds) -> Dimension | None:
    """The dimension between `ends`, or None when they are too close for it and the mark of the gap is a ring."""
    first, second = np.array(ends)
    length = math.dist(first, second)
    if length < MIN_DIMENSION_LENGTH:
        return None
    has_inner_arrows = length >= MIN_INNER_ARROWS_LENGTH
    return Dimension((second - first) / length, has_inner_arrows, 0 if has_inner_arrows else OUTER_ARROW_LENGTH)


def draw_gap_mark(draw: ImageDraw.ImageDraw, ends: GapEnds) -> None:
    """Draws the dimension line between the ends of a gap, or a ring around ends that are too close for it.

    It draws into the enlarged image of the plot.
    """
    first, second = np.array(ends)
    dimension = gap_dimension(ends)
    if dimension is None:
        middle = gap_middle(ends) * style.SUPERSAMPLING
        draw_ring(draw, (float(middle[0]), float(middle[1])))
        return
    along, across = dimension.along, dimension.across
    for tip, inwards in ((first, along), (second, -along)):
        # From the tip to the base of the arrow head.
        back = (inwards if dimension.has_inner_arrows else -inwards) * ARROW_LENGTH
        corners = np.array([tip, tip + back + across * ARROW_HALF_WIDTH, tip + back - across * ARROW_HALF_WIDTH])
        draw.polygon((corners * style.SUPERSAMPLING).ravel().tolist(), fill=style.INK)
    # The line ends at the bases of inner arrows, so that it does not blunt their tips.
    reach = -ARROW_LENGTH if dimension.has_inner_arrows else dimension.reach
    line = np.array([first - along * reach, second + along * reach])
    draw.line(
        (line * style.SUPERSAMPLING).ravel().tolist(), fill=style.INK, width=style.LINE_WIDTH * style.SUPERSAMPLING
    )


def draw_number(
    draw: ImageDraw.ImageDraw,
    text: str,
    frame: Frame,
    ends: GapEnds,
    bodies: Sequence[CutBody],
) -> None:
    """Draws the number of a gap in a box, with a line from the mark to it."""
    font = load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE)
    size = (math.ceil(font.getlength(text)) + 2 * NUMBER_PADDING, style.NOTE_SIZE + NUMBER_PADDING)
    rings = shapely.get_rings([polygon for body in bodies for polygon in body.polygons])
    outlines = [shapely.LineString(frame.pixels_from_corner(shapely.get_coordinates(ring))) for ring in rings]
    left, top, right, bottom = place_number(size, ends, outlines, (frame.width, frame.height))
    left, right = left + frame.left, right + frame.left
    top, bottom = top + frame.top, bottom + frame.top

    middle = np.add(gap_middle(ends), (frame.left, frame.top))
    nearest = leader_end((left, top, right, bottom), middle)
    start = middle
    if gap_dimension(ends) is None:
        # The line starts at the ring, so that it does not cross the place that the ring marks.
        start = middle + (nearest - middle) * min(1.0, style.RING_RADIUS / math.dist(middle, nearest))
    draw.line([*start.tolist(), *nearest.tolist()], fill=style.INK)
    draw.rectangle((left, top, right, bottom), fill=style.PAPER, outline=style.INK)
    draw.text(((left + right) / 2, (top + bottom) / 2), text, fill=style.INK, font=font, anchor="mm")


def place_number(
    size: tuple[int, int],
    ends: GapEnds,
    outlines: Sequence[shapely.LineString],
    plot_size: tuple[int, int],
) -> Box:
    """The box of the number of a gap between `ends`, inside a plot of `plot_size` with these outlines.

    All are in the pixels of the plot. The box is the nearest place around the mark of the gap that is clear of the mark
    and covers no outline. When every place covers some outline, it is the one that covers the shortest length of them.
    It never touches the mark or the two measured edges, which are those that the ends lie on, unless every place does.
    A place is not clear of a dimension line when the line to the box would run almost along it.
    """
    mark = mark_area(ends)
    drawn = shapely.union_all(outlines)
    measured = measured_edges(outlines, ends)

    def cost(box: Box) -> tuple[bool, bool, int]:
        left, top, right, bottom = box
        area = shapely.box(
            left - NUMBER_CLEARANCE, top - NUMBER_CLEARANCE, right + NUMBER_CLEARANCE, bottom + NUMBER_CLEARANCE
        )
        is_in_the_way = area.intersects(mark) or lies_along_dimension(box, ends)
        return is_in_the_way, area.intersects(measured), round(drawn.intersection(area).length)

    boxes = [
        (left, top, right, bottom)
        for left, top, right, bottom in number_places(size, mark.bounds, plot_size)
        if left >= 0 and top >= 0 and right <= plot_size[0] and bottom <= plot_size[1]
    ]
    # Of equally good places, the first one is taken, which is the nearest one.
    return min(boxes, key=cost)


def leader_end(box: Box, middle: NDArray[np.float64]) -> NDArray[np.float64]:
    """The point of the box that the line from the middle of a gap goes to, which is the closest one."""
    return np.clip(middle, box[:2], box[2:])


def lies_along_dimension(box: Box, ends: GapEnds) -> bool:
    """Whether the line from a dimension between `ends` to the box runs closer to it than MIN_LEADER_ANGLE."""
    dimension = gap_dimension(ends)
    if dimension is None:
        return False
    middle = gap_middle(ends)
    leader = leader_end(box, middle) - middle
    return bool(abs(leader @ dimension.across) < math.sin(math.radians(MIN_LEADER_ANGLE)) * np.linalg.norm(leader))


def number_places(size: tuple[int, int], mark_bounds: Sequence[float], plot_size: tuple[int, int]) -> Iterator[Box]:
    """The places for a box of `size`: around the mark at growing distances, then the corners of the plot."""
    width, height = size
    left_x, top_y, right_x, bottom_y = mark_bounds
    for distance, (across, down) in itertools.product(NUMBER_DISTANCES, NUMBER_DIRECTIONS):
        x = {1: right_x + distance, -1: left_x - distance - width, 0: (left_x + right_x - width) / 2}[across]
        y = {1: bottom_y + distance, -1: top_y - distance - height, 0: (top_y + bottom_y - height) / 2}[down]
        yield x, y, x + width, y + height
    corner_xs = (NUMBER_PADDING, plot_size[0] - width - NUMBER_PADDING)
    corner_ys = (NUMBER_PADDING, plot_size[1] - height - NUMBER_PADDING)
    for x, y in itertools.product(corner_xs, corner_ys):
        yield x, y, x + width, y + height


def mark_area(ends: GapEnds) -> BaseGeometry:
    """The area that the mark of a gap between `ends` covers, in the pixels of the plot."""
    first, second = np.array(ends)
    dimension = gap_dimension(ends)
    if dimension is None:
        return shapely.Point(gap_middle(ends)).buffer(style.RING_RADIUS + style.RING_PAPER_WIDTH)
    past_end = dimension.along * dimension.reach
    line = shapely.LineString([first - past_end, second + past_end])
    return line.buffer(ARROW_HALF_WIDTH, cap_style="flat")


def measured_edges(outlines: Sequence[shapely.LineString], ends: GapEnds) -> BaseGeometry:
    """The straight stretches of the outlines that the ends of a gap lie on."""
    # Without the points in the middle of a straight stretch, each stretch is one segment.
    corners = [shapely.get_coordinates(line) for line in shapely.simplify(outlines, 0.01)]
    pairs = np.concatenate([np.stack([line[:-1], line[1:]], axis=1) for line in corners])
    segments = np.asarray(shapely.linestrings(pairs))
    is_measured = np.any([shapely.dwithin(segments, shapely.Point(end), 1.0) for end in ends], axis=0)
    return shapely.union_all(segments[is_measured])
