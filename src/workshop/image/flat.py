"""Draws flat things to scale: polygons in mm, and the rulers along them.

Polygons are drawn into an image of a frame alone, enlarged style.SUPERSAMPLING times, which is then reduced. Rulers are
drawn at the final size.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import shapely
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from workshop.font import IMAGE_FONT_REGULAR
from workshop.image import style
from workshop.image.sheet import CONTENT_TOP_Y, CONTENT_WIDTH, load_font, round_step

MIN_PLOT_HEIGHT = 240
NUMBER_GAP = 4  # Between a tick and its number.
# The room that the rulers take around a frame.
RULER_LEFT_WIDTH = 96
RULER_BOTTOM_HEIGHT = style.TICK_LENGTH + NUMBER_GAP + style.NOTE_SIZE
RULER_TOP_HEIGHT = style.NOTE_SIZE + style.NOTE_SIZE // 2 + style.PADDING  # For the name of the upright axis.

PLOT_WIDTH = CONTENT_WIDTH - RULER_LEFT_WIDTH


@dataclass(frozen=True)
class Frame:
    """A rectangle in mm and the rectangle of an image that shows it. Y points up in mm and down in the image."""

    centre: tuple[float, float]
    """The point in mm in the middle of the frame."""
    pixels_per_mm: float
    left: int
    """The left edge of the frame in the image, in pixels, as are the fields below."""
    top: int
    width: int
    height: int

    @property
    def lowest(self) -> tuple[float, float]:
        x, y = self.centre
        return x - self.width / 2 / self.pixels_per_mm, y - self.height / 2 / self.pixels_per_mm

    @property
    def highest(self) -> tuple[float, float]:
        x, y = self.centre
        return x + self.width / 2 / self.pixels_per_mm, y + self.height / 2 / self.pixels_per_mm

    def pixels(self, points: NDArray[np.float64] | Sequence[float]) -> NDArray[np.float64]:
        """The places in the image of points (2,) or (n, 2) in mm."""
        offsets = (np.asarray(points, dtype=float) - self.centre) * self.pixels_per_mm
        return offsets * (1, -1) + (self.left + self.width / 2, self.top + self.height / 2)

    def pixels_from_corner(self, points: NDArray[np.float64] | Sequence[float]) -> NDArray[np.float64]:
        """The places of points in mm from the top left corner of the frame, in pixels at the final size."""
        return self.pixels(points) - (self.left, self.top)

    def enlarged_pixels(self, points: NDArray[np.float64] | Sequence[float]) -> NDArray[np.float64]:
        """The places of points in mm in the enlarged image of the frame alone."""
        return self.pixels_from_corner(points) * style.SUPERSAMPLING


def fit_scale(extents: NDArray[np.float64], size: tuple[int, int], max_pixels_per_mm: float = math.inf) -> float:
    """The scale in pixels per mm at which `extents` in mm fill `size` in pixels up to style.PANEL_INSET on each side.

    The scale is at most `max_pixels_per_mm`.
    """
    width, height = size
    return float(
        min(
            (width - 2 * style.PANEL_INSET) / extents[0],
            (height - 2 * style.PANEL_INSET) / extents[1],
            max_pixels_per_mm,
        )
    )


def frame_plot(
    lowest: NDArray[np.float64],
    highest: NDArray[np.float64],
    max_height: int = style.MAX_PANEL_HEIGHT,
    max_pixels_per_mm: float = math.inf,
) -> Frame:
    """The plot of the rectangle in mm from `lowest` to `highest`, below the title and beside the rulers.

    The plot takes the width of the content, and the rectangle fills it up to the inset, at no more than
    `max_pixels_per_mm`. The height of the plot stays within MIN_PLOT_HEIGHT and `max_height`. A rectangle that would be
    taller is scaled down to fit.
    """
    extents = highest - lowest
    pixels_per_mm = fit_scale(extents, (PLOT_WIDTH, max_height), max_pixels_per_mm)
    height = max(MIN_PLOT_HEIGHT, round(extents[1] * pixels_per_mm) + 2 * style.PANEL_INSET)
    centre = (lowest + highest) / 2
    return Frame(
        (float(centre[0]), float(centre[1])),
        pixels_per_mm,
        left=style.MARGIN + RULER_LEFT_WIDTH,
        top=CONTENT_TOP_Y + RULER_TOP_HEIGHT,
        width=PLOT_WIDTH,
        height=height,
    )


def plot_legend_top_y(frame: Frame) -> int:
    """The top of a legend below the plot of the frame, its bottom ruler and a gap."""
    return frame.top + frame.height + RULER_BOTTOM_HEIGHT + style.GAP


def fill_polygon(image: Image.Image, polygon: shapely.Polygon, frame: Frame, colour: str) -> None:
    """Fills the polygon into the enlarged image of the frame and leaves its holes as they are."""
    outline = frame.enlarged_pixels(shapely.get_coordinates(polygon.exterior))
    # Pillow has no polygons with holes, so the colour goes through a mask of the part of the image that it covers.
    low = np.clip(np.floor(outline.min(axis=0)), 0, image.size).astype(int)
    high = np.clip(np.ceil(outline.max(axis=0)) + 1, 0, image.size).astype(int)
    if np.any(high <= low):
        return
    mask = Image.new("L", tuple((high - low).tolist()), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon((outline - low).ravel().tolist(), fill=255)
    for hole in polygon.interiors:
        draw.polygon((frame.enlarged_pixels(shapely.get_coordinates(hole)) - low).ravel().tolist(), fill=0)
    image.paste(colour, (*low.tolist(), *high.tolist()), mask)


def outline_polygon(
    draw: ImageDraw.ImageDraw, polygon: shapely.Polygon, frame: Frame, line_width: int = style.LINE_WIDTH
) -> None:
    """Draws the outline of the polygon and of its holes into the enlarged image of the frame.

    `line_width` is in the pixels of the finished image.
    """
    for ring in shapely.get_rings(polygon):
        points = frame.enlarged_pixels(shapely.get_coordinates(ring))
        # A ring ends where it starts. Going on to the second point rounds the joint there too.
        points = np.vstack([points, points[1]])
        width = line_width * style.SUPERSAMPLING
        draw.line(points.ravel().tolist(), fill=style.INK, width=width, joint="curve")


def draw_rulers(draw: ImageDraw.ImageDraw, frame: Frame, axis_names: tuple[str, str]) -> None:
    """Draws rulers in mm along the left and bottom edges of the frame, outside it.

    `axis_names` are the names of the axes that run to the right and up.
    """
    font = load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE)
    right_x, bottom_y = frame.left + frame.width, frame.top + frame.height
    draw.line([(frame.left, frame.top), (frame.left, bottom_y), (right_x, bottom_y)], fill=style.MUTED)
    right_name, up_name = (f"{name} (mm)" for name in axis_names)

    number_y = bottom_y + style.TICK_LENGTH + NUMBER_GAP
    draw.text((right_x, number_y), right_name, fill=style.MUTED, font=font, anchor="ra")
    name_left_x = draw.textbbox((right_x, number_y), right_name, font=font, anchor="ra")[0]
    smallest_step = style.MIN_HORIZONTAL_TICK_SPACING / frame.pixels_per_mm
    for value, text in ruler_ticks(frame.lowest[0], frame.highest[0], smallest_step):
        x = float(frame.pixels((value, frame.centre[1]))[0])
        draw.line([(x, bottom_y), (x, bottom_y + style.TICK_LENGTH)], fill=style.MUTED)
        if draw.textbbox((x, number_y), text, font=font, anchor="ma")[2] + style.PADDING <= name_left_x:
            draw.text((x, number_y), text, fill=style.MUTED, font=font, anchor="ma")

    # Half a number above the frame, the name is clear of a number at the top of the ruler.
    name_y = frame.top - style.NOTE_SIZE // 2 - style.PADDING
    draw.text((frame.left, name_y), up_name, fill=style.MUTED, font=font, anchor="rd")
    smallest_step = style.MIN_UPRIGHT_TICK_SPACING / frame.pixels_per_mm
    for value, text in ruler_ticks(frame.lowest[1], frame.highest[1], smallest_step):
        y = float(frame.pixels((frame.centre[0], value))[1])
        draw.line([(frame.left - style.TICK_LENGTH, y), (frame.left, y)], fill=style.MUTED)
        number_x = frame.left - style.TICK_LENGTH - NUMBER_GAP
        draw.text((number_x, y), text, fill=style.MUTED, font=font, anchor="rm")


def ruler_ticks(lowest: float, highest: float, smallest_step: float) -> list[tuple[float, str]]:
    """The values of the ticks from `lowest` to `highest` with their numbers, at a round step."""
    step = round_step(smallest_step)
    decimals = max(0, -math.floor(math.log10(step)))
    indices = range(math.ceil(lowest / step), math.floor(highest / step) + 1)
    return [(index * step, f"{index * step:z.{decimals}f}") for index in indices]
