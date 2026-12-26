"""Compares scenes with the base and draws the comparison images.

Two STEP files of the same bodies can still render to slightly different pixels. Scenes are therefore compared by their
bodies first, and by their renders only when the bodies differ.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from workshop.font import FONT_PATH
from workshop.render.drawing import (
    BACKGROUND_COLOUR,
    IMAGE_SIZE,
    RenderedScene,
    decode_png,
    encode_png,
    render_scene,
)
from workshop.render.match import ShapePredicate, have_equal_bodies
from workshop.render.scene import Scene, enclosing_bounds

COMPARISON_SCALE = 0.5  # Of the renders in a comparison image.
COMPARISON_FONT_SIZE = 28  # In pixels.
COMPARISON_VIEW_NAME_WIDTH = 170  # In pixels.
COMPARISON_HEADER_HEIGHT = 50  # In pixels.
COMPARISON_COLUMNS = ("base", "head", "changed")
COMPARISON_FADE = 0.35  # How much of the head's colour stays in the third column.
COMPARISON_THRESHOLD = 8  # Per colour channel, out of 255, for a pixel to count as changed.
COMPARISON_MARK_COLOUR = (255, 0, 255)


class Status(StrEnum):
    """How a part or the assembly differs from the base."""

    UNCHANGED = "unchanged"
    CHANGED = "changed"
    ADDED = "added"
    REMOVED = "removed"


@dataclass(frozen=True)
class Comparison:
    """The result of comparing a part or the assembly with the base."""

    part: str
    status: Status
    image: str | None
    """The file name of the comparison image, for a part or the assembly that changed or was added."""


def compare_scene(
    name: str,
    base: Scene | None,
    head: RenderedScene | None,
    views: Sequence[str],
    cached_fill_same_space: ShapePredicate,
) -> tuple[Comparison, tuple[str, bytes] | None]:
    """The comparison of one scene, with the file name and content of its image when there is a difference to show."""
    if head is None:
        return Comparison(name, Status.REMOVED, None), None
    file_name = f"{name}.compare.png"
    if base is None:
        rows = [(view, None, head.renders[view]) for view in views]
        return Comparison(name, Status.ADDED, file_name), (file_name, draw_comparison_image(rows))
    # Different triangles of the same face change a few pixels, so equal bodies are not left to the renders.
    if have_equal_bodies(base.bodies, head.scene.bodies, cached_fill_same_space):
        return Comparison(name, Status.UNCHANGED, None), None
    # Both sides get the same frame, so that a part that only got shorter shows the change.
    bounds = enclosing_bounds([base.bounds, head.scene.bounds])
    base_renders = render_scene(base, views, bounds)
    is_framed = np.array_equal(bounds, head.scene.bounds)
    framed_head = head.renders if is_framed else render_scene(head.scene, views, bounds)
    if all(base_renders[view] == framed_head[view] for view in views):
        return Comparison(name, Status.UNCHANGED, None), None
    rows = [(view, base_renders[view], framed_head[view]) for view in views]
    return Comparison(name, Status.CHANGED, file_name), (file_name, draw_comparison_image(rows))


def draw_comparison_image(rows: Sequence[tuple[str, bytes | None, bytes]]) -> bytes:
    """The comparison image as a PNG file, with one row per view: the base, the head, and the changed pixels."""
    cell_width = round(IMAGE_SIZE[0] * COMPARISON_SCALE)
    cell_height = round(IMAGE_SIZE[1] * COMPARISON_SCALE)
    width = COMPARISON_VIEW_NAME_WIDTH + len(COMPARISON_COLUMNS) * cell_width
    comparison_image = Image.new("RGB", (width, COMPARISON_HEADER_HEIGHT + len(rows) * cell_height), BACKGROUND_COLOUR)
    draw = ImageDraw.Draw(comparison_image)
    font = ImageFont.truetype(str(FONT_PATH), COMPARISON_FONT_SIZE)
    for column, title in enumerate(COMPARISON_COLUMNS):
        draw.text((COMPARISON_VIEW_NAME_WIDTH + column * cell_width + 10, 8), title, fill="black", font=font)
    for row, (view, base_content, head_content) in enumerate(rows):
        head_pixels = decode_png(head_content)
        base_pixels = np.full_like(head_pixels, 255) if base_content is None else decode_png(base_content)
        top = COMPARISON_HEADER_HEIGHT + row * cell_height
        draw.text((10, top + 8), view, fill="black", font=font)
        for column, pixels in enumerate((base_pixels, head_pixels, changed_pixels(base_pixels, head_pixels))):
            cell = Image.fromarray(pixels).resize((cell_width, cell_height), Image.Resampling.LANCZOS)
            comparison_image.paste(cell, (COMPARISON_VIEW_NAME_WIDTH + column * cell_width, top))
    return encode_png(np.asarray(comparison_image, dtype=np.uint8))


def changed_pixels(base: NDArray[np.uint8], head: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """The head faded towards white, with the pixels that differ from the base in magenta."""
    changed = (np.abs(base.astype(int) - head.astype(int)) > COMPARISON_THRESHOLD).any(axis=2)
    faded = (255 - (255 - head.astype(float)) * COMPARISON_FADE).astype(np.uint8)
    faded[changed] = COMPARISON_MARK_COLOUR
    return faded


def markdown_table(comparisons: Sequence[Comparison], views: Sequence[str]) -> str:
    """The Markdown table of the comparisons. It names the views that the statuses cover."""
    lines = [f"| Part | Status in {', '.join(views)} | Comparison |", "| --- | --- | --- |"]
    lines += [f"| {item.part} | {item.status} | {item.image or '-'} |" for item in comparisons]
    return "\n".join(lines)
