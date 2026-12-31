"""The layout of a sheet: an image with a title and a note above its content."""

import math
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


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    """The font in this size with the basic text layout."""
    # The basic layout is the same on every system, unlike the layout with Raqm.
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)


def new_sheet(content_height: int) -> Image.Image:
    """A blank sheet for content of this height, which starts at CONTENT_TOP_Y."""
    return Image.new("RGB", (style.IMAGE_WIDTH, CONTENT_TOP_Y + content_height + style.MARGIN), style.PAPER)


def draw_title(draw: ImageDraw.ImageDraw, title: str, note: str) -> None:
    """Draws the title of a sheet and the note below it."""
    draw.text((style.MARGIN, style.MARGIN), title, fill=style.INK, font=load_font(IMAGE_FONT_MEDIUM, style.TITLE_SIZE))
    draw.text((style.MARGIN, NOTE_TOP_Y), note, fill=style.MUTED, font=load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE))


def draw_scale_bar(draw: ImageDraw.ImageDraw, pixels_per_mm: float) -> None:
    """Draws a bar of a round length with that length in mm, at the right end of the note."""
    length = round_step(MIN_SCALE_BAR_LENGTH / pixels_per_mm)
    right_x = style.IMAGE_WIDTH - style.MARGIN
    left_x = right_x - length * pixels_per_mm
    end_top_y = NOTE_BOTTOM_Y - SCALE_BAR_END_HEIGHT
    draw.line(
        [(left_x, end_top_y), (left_x, NOTE_BOTTOM_Y), (right_x, NOTE_BOTTOM_Y), (right_x, end_top_y)],
        fill=style.INK,
        width=style.LINE_WIDTH,
    )
    draw.text(
        ((left_x + right_x) / 2, end_top_y),
        f"{length:g} mm",
        fill=style.INK,
        font=load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE),
        anchor="md",
    )


def round_step(smallest: float) -> float:
    """The smallest of 1, 2 and 5 times a power of ten that is at least `smallest`."""
    power = 10.0 ** math.floor(math.log10(smallest))
    return next(factor * power for factor in (1, 2, 5, 10) if factor * power >= smallest)


def encode_png(image: Image.Image) -> bytes:
    """The image as a PNG file."""
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
