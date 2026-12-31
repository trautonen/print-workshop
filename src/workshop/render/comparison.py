"""Compares scenes with the base and draws the comparison images.

Two STEP files of the same bodies can still render to slightly different pixels. Scenes are therefore compared by their
bodies first, and by their renders only when the bodies differ.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from workshop.font import FONT_PATH
from workshop.image import style
from workshop.image.sheet import encode_png, load_font
from workshop.render.drawing import RenderedScene, render_scene
from workshop.render.match import ShapePredicate, have_equal_bodies
from workshop.render.scene import Scene, enclosing_bounds

COMPARISON_CELL_WIDTH = 600  # In pixels.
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
        rows = [(view, None, head.panels[view]) for view in views]
        return Comparison(name, Status.ADDED, file_name), (file_name, draw_comparison_image(rows))
    # Different triangles of the same face change a few pixels, so equal bodies are not left to the renders.
    if have_equal_bodies(base.bodies, head.scene.bodies, cached_fill_same_space):
        return Comparison(name, Status.UNCHANGED, None), None
    # Both sides get the same frame, so that a part that only got shorter shows the change.
    bounds = enclosing_bounds([base.bounds, head.scene.bounds])
    base_panels = render_scene(base, views, bounds)
    is_framed = np.array_equal(bounds, head.scene.bounds)
    framed_head = head.panels if is_framed else render_scene(head.scene, views, bounds)
    if all(base_panels[view] == framed_head[view] for view in views):
        return Comparison(name, Status.UNCHANGED, None), None
    rows = [(view, base_panels[view], framed_head[view]) for view in views]
    return Comparison(name, Status.CHANGED, file_name), (file_name, draw_comparison_image(rows))


def draw_comparison_image(rows: Sequence[tuple[str, Image.Image | None, Image.Image]]) -> bytes:
    """The comparison image as a PNG file, with one row per view: the base, the head, and the changed pixels.

    Without a base panel, the base of the row is blank.
    """
    cell_heights = [round(head.height * COMPARISON_CELL_WIDTH / head.width) for _, _, head in rows]
    width = COMPARISON_VIEW_NAME_WIDTH + len(COMPARISON_COLUMNS) * COMPARISON_CELL_WIDTH
    comparison_image = Image.new("RGB", (width, COMPARISON_HEADER_HEIGHT + sum(cell_heights)), style.PAPER)
    draw = ImageDraw.Draw(comparison_image)
    font = load_font(FONT_PATH, COMPARISON_FONT_SIZE)
    for column, title in enumerate(COMPARISON_COLUMNS):
        draw.text((COMPARISON_VIEW_NAME_WIDTH + column * COMPARISON_CELL_WIDTH + 10, 8), title, fill="black", font=font)
    row_top_y = COMPARISON_HEADER_HEIGHT
    for (view, base, head), cell_height in zip(rows, cell_heights, strict=True):
        base_panel = base or Image.new("RGB", head.size, style.PAPER)
        draw.text((10, row_top_y + 8), view, fill="black", font=font)
        for column, panel in enumerate((base_panel, head, changed_pixels(base_panel, head))):
            cell = panel.resize((COMPARISON_CELL_WIDTH, cell_height), Image.Resampling.LANCZOS)
            comparison_image.paste(cell, (COMPARISON_VIEW_NAME_WIDTH + column * COMPARISON_CELL_WIDTH, row_top_y))
        row_top_y += cell_height
    return encode_png(comparison_image)


def changed_pixels(base: Image.Image, head: Image.Image) -> Image.Image:
    """The head faded towards the paper colour, with the pixels that differ from the base in magenta."""
    head_pixels = np.asarray(head, dtype=np.uint8)
    changed = (np.abs(np.asarray(base, dtype=int) - head_pixels.astype(int)) > COMPARISON_THRESHOLD).any(axis=2)
    paper = np.array(ImageColor.getrgb(style.PAPER), dtype=float)
    faded = (paper + (head_pixels - paper) * COMPARISON_FADE).astype(np.uint8)
    faded[changed] = COMPARISON_MARK_COLOUR
    return Image.fromarray(faded)


def markdown_table(comparisons: Sequence[Comparison], views: Sequence[str]) -> str:
    """The Markdown table of the comparisons. It names the views that the statuses cover."""
    lines = [f"| Part | Status in {', '.join(views)} | Comparison |", "| --- | --- | --- |"]
    lines += [f"| {item.part} | {item.status} | {item.image or '-'} |" for item in comparisons]
    return "\n".join(lines)
