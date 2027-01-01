"""The layout of a sheet: an image with a title and a note above its content."""

import math
from collections.abc import Iterable, Sequence
from enum import Enum, auto
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from workshop.font import IMAGE_FONT_MEDIUM, IMAGE_FONT_REGULAR
from workshop.image import style

NOTE_TOP_Y = style.MARGIN + style.TITLE_SIZE + style.PADDING
NOTE_BOTTOM_Y = NOTE_TOP_Y + style.NOTE_SIZE
CONTENT_TOP_Y = NOTE_BOTTOM_Y + style.GAP
CONTENT_WIDTH = style.IMAGE_WIDTH - 2 * style.MARGIN
MIN_SCALE_BAR_LENGTH = 128  # In pixels.
SCALE_BAR_END_HEIGHT = 8  # In pixels.


class Swatch(Enum):
    """A swatch of a legend that is not a filled colour."""

    OUTLINE = auto()
    """An empty square with an outline in ink."""
    RING = auto()
    """The accent ring that marks a place."""


type LegendEntry = tuple[str, str | Swatch]
"""A label and its swatch. The second item is the colour that fills the swatch, or a Swatch."""


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    """The font in this size with the basic text layout."""
    # The basic layout is the same on every system, unlike the layout with Raqm.
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)


def new_sheet(content_height: int) -> Image.Image:
    """A blank sheet for content of this height, which starts at CONTENT_TOP_Y."""
    return Image.new("RGB", (style.IMAGE_WIDTH, CONTENT_TOP_Y + content_height + style.MARGIN), style.PAPER)


def new_legend_sheet(entries: Sequence[LegendEntry], legend_top_y: int) -> Image.Image:
    """A blank sheet that ends with a legend of these entries, which starts at `legend_top_y`."""
    height = legend_height([label for label, _ in entries])
    return new_sheet(legend_top_y + height - CONTENT_TOP_Y)


def format_size(extents: Iterable[float], decimals: int = 1) -> str:
    """The extents in mm along two or three axes, as the note of a sheet gives them."""
    size = " \N{MULTIPLICATION SIGN} ".join(f"{extent:.{decimals}f}" for extent in extents)
    return f"{size} mm"


def draw_title(draw: ImageDraw.ImageDraw, title: str, note: str) -> None:
    """Draws the title of a sheet and the note below it."""
    draw.text((style.MARGIN, style.MARGIN), title, fill=style.INK, font=load_font(IMAGE_FONT_MEDIUM, style.TITLE_SIZE))
    draw.text((style.MARGIN, NOTE_TOP_Y), note, fill=style.MUTED, font=load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE))


def draw_scale_bar(
    draw: ImageDraw.ImageDraw,
    pixels_per_mm: float,
    *,
    corner: tuple[float, float] = (style.IMAGE_WIDTH - style.MARGIN, NOTE_BOTTOM_Y),
    smallest_length: int = MIN_SCALE_BAR_LENGTH,
    has_box: bool = False,
) -> None:
    """Draws a bar of a round length with that length in mm.

    `corner` is the right end and the lower edge of the bar, by default at the right end of the note. The bar is at
    least `smallest_length` pixels long. With a box, the bar and its length lie on paper, so that they show on a
    drawing.
    """
    length = round_step(smallest_length / pixels_per_mm)
    right_x, bottom_y = corner
    left_x = right_x - length * pixels_per_mm
    end_top_y = bottom_y - SCALE_BAR_END_HEIGHT
    text = f"{length:g} mm"
    text_place = ((left_x + right_x) / 2, end_top_y)
    font = load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE)
    if has_box:
        text_left, text_top, text_right, _ = draw.textbbox(text_place, text, font=font, anchor="md")
        box = (
            min(left_x, text_left) - style.PADDING,
            text_top - style.PADDING,
            max(right_x, text_right) + style.PADDING,
            bottom_y + style.PADDING,
        )
        draw.rectangle(box, fill=style.PAPER)
    draw.line(
        [(left_x, end_top_y), (left_x, bottom_y), (right_x, bottom_y), (right_x, end_top_y)],
        fill=style.INK,
        width=style.LINE_WIDTH,
    )
    draw.text(text_place, text, fill=style.INK, font=font, anchor="md")


def legend_height(labels: Sequence[str]) -> int:
    """The height of a legend with these labels, which wraps into rows of the content width."""
    return legend_places(labels)[-1][1] + style.HEADING_SIZE + style.PADDING


def legend_places(labels: Sequence[str]) -> list[tuple[int, int]]:
    """The top left corner of each entry of a legend with these labels, from the top left corner of the legend."""
    font = load_font(IMAGE_FONT_REGULAR, style.HEADING_SIZE)
    places = []
    left_x, top_y = 0, 0
    for label in labels:
        width = style.SWATCH_SIZE + style.PADDING + math.ceil(font.getlength(label))
        if left_x + width > CONTENT_WIDTH and left_x > 0:
            left_x, top_y = 0, top_y + style.HEADING_SIZE + style.PADDING
        places.append((left_x, top_y))
        left_x += width + style.GAP
    return places


def draw_legend(image: Image.Image, entries: Sequence[LegendEntry], top_y: int) -> None:
    """Draws a swatch and a label for each entry from the left margin at `top_y`."""
    draw = ImageDraw.Draw(image)
    font = load_font(IMAGE_FONT_REGULAR, style.HEADING_SIZE)
    places = legend_places([label for label, _ in entries])
    for (label, swatch), (left_x, row_y) in zip(entries, places, strict=True):
        x, y = style.MARGIN + left_x, top_y + row_y
        swatch_y = y + (style.HEADING_SIZE - style.SWATCH_SIZE) // 2
        square = (x, swatch_y, x + style.SWATCH_SIZE, swatch_y + style.SWATCH_SIZE)
        if swatch == Swatch.RING:
            paste_ring(image, (x + style.SWATCH_SIZE // 2, swatch_y + style.SWATCH_SIZE // 2))
        elif swatch == Swatch.OUTLINE:
            draw.rectangle(square, outline=style.INK, width=style.LINE_WIDTH)
        else:
            draw.rectangle(square, fill=swatch, outline=style.INK)
        text_x = x + style.SWATCH_SIZE + style.PADDING
        draw.text((text_x, y + style.HEADING_SIZE // 2), label, fill=style.INK, font=font, anchor="lm")


def paste_ring(image: Image.Image, centre: tuple[int, int]) -> None:
    """Pastes the ring of draw_ring on paper into a finished image."""
    reach = style.RING_RADIUS + style.RING_PAPER_WIDTH
    size = 2 * reach * style.SUPERSAMPLING
    tile = Image.new("RGB", (size, size), style.PAPER)
    draw_ring(ImageDraw.Draw(tile), (size / 2, size / 2))
    image.paste(tile.reduce(style.SUPERSAMPLING), (centre[0] - reach, centre[1] - reach))


def draw_ring(draw: ImageDraw.ImageDraw, centre: tuple[float, float]) -> None:
    """Draws a ring in the accent colour that marks a place.

    It draws into an image that is enlarged style.SUPERSAMPLING times, and `centre` is in the pixels of that image.
    """
    x, y = centre
    paper_radius = style.RING_RADIUS + style.RING_PAPER_WIDTH
    paper_width = style.RING_WIDTH + 2 * style.RING_PAPER_WIDTH
    # The accent ring lies on a wider paper ring. Pillow draws the width of an ellipse inwards from its radius.
    for radius, width, colour in (
        (paper_radius, paper_width, style.PAPER),
        (style.RING_RADIUS, style.RING_WIDTH, style.ACCENT),
    ):
        reach = radius * style.SUPERSAMPLING
        draw.ellipse((x - reach, y - reach, x + reach, y + reach), outline=colour, width=width * style.SUPERSAMPLING)


def column_width(column_count: int) -> int:
    """The width of each of this many columns, which share the content width with a gap between neighbours."""
    return (CONTENT_WIDTH - (column_count - 1) * style.GAP) // column_count


def column_left_x(column: int, width: int) -> int:
    """The left edge of the column with this index, counted from 0, among columns of this width."""
    return style.MARGIN + column * (width + style.GAP)


def paste_bordered(image: Image.Image, drawing: Image.Image, corner: tuple[int, int]) -> None:
    """Pastes the drawing with its top left corner at `corner` and draws a border over its outermost pixels."""
    image.paste(drawing, corner)
    left_x, top_y = corner
    border = (left_x, top_y, left_x + drawing.width - 1, top_y + drawing.height - 1)
    ImageDraw.Draw(image).rectangle(border, outline=style.BORDER)


def round_step(smallest: float) -> float:
    """The smallest of 1, 2 and 5 times a power of ten that is at least `smallest`."""
    power = 10.0 ** math.floor(math.log10(smallest))
    return next(factor * power for factor in (1, 2, 5, 10) if factor * power >= smallest)


def encode_png(image: Image.Image) -> bytes:
    """The image as a PNG file."""
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
