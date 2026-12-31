"""Compares scenes with the base and draws the comparison images.

Two STEP files of the same bodies can still render to slightly different pixels. Scenes are therefore compared by their
bodies first, and by their renders only when the bodies differ.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from workshop.font import IMAGE_FONT_MEDIUM, IMAGE_FONT_REGULAR
from workshop.image import style
from workshop.image.sheet import CONTENT_TOP_Y, CONTENT_WIDTH, draw_title, encode_png, load_font, new_sheet
from workshop.render.drawing import VIEWS, RenderedScene, format_size, frame_panel, render_framings, render_scene
from workshop.render.match import ShapePredicate, have_equal_bodies
from workshop.render.scene import Bounds, Scene, enclosing_bounds

COLUMNS = ("before", "after", "changed")
# The sizes of the comparison images, in pixels.
COLUMN_WIDTH = (CONTENT_WIDTH - (len(COLUMNS) - 1) * style.GAP) // len(COLUMNS)
MAX_CELL_HEIGHT = 460
COLUMN_HEADING_HEIGHT = 44  # From the top of the column headings to the first view name.
VIEW_NAME_HEIGHT = 36  # From the top of a view name to its cells.
CHANGE_WIDTH = 3  # About how wide a single changed pixel is in a cell.

CHANGE_FADE = 0.3  # How much of the working tree's colour stays in the third column.
CHANGE_THRESHOLD = 8  # Per colour channel, out of 255, for a pixel to count as changed.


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
    """The file name of the comparison image, for a part or the assembly that changed."""


@dataclass(frozen=True)
class ComparisonSettings:
    """What the comparisons of all scenes of one run share."""

    views: Sequence[str]
    base_ref: str
    """The git ref that a comparison image names as its before side."""
    cached_fill_same_space: ShapePredicate


def compare_scene(
    name: str, base: Scene | None, head: RenderedScene | None, settings: ComparisonSettings
) -> tuple[Comparison, tuple[str, bytes] | None]:
    """The comparison of one scene, with the file name and content of its image when the scene changed.

    A scene that only one side has gets no image.
    """
    if head is None:
        return Comparison(name, Status.REMOVED, None), None
    if base is None:
        return Comparison(name, Status.ADDED, None), None
    # Different triangles of the same face change a few pixels, so equal bodies are not left to the renders.
    if have_equal_bodies(base.bodies, head.scene.bodies, settings.cached_fill_same_space):
        return Comparison(name, Status.UNCHANGED, None), None
    # Both sides get the same frame, so that a part that only got shorter shows the change.
    bounds = enclosing_bounds([base.bounds, head.scene.bounds])
    base_panels = render_scene(base, settings.views, bounds)
    is_framed = np.array_equal(bounds, head.scene.bounds)
    framed_head = head.panels if is_framed else render_scene(head.scene, settings.views, bounds)
    if all(base_panels[view] == framed_head[view] for view in settings.views):
        return Comparison(name, Status.UNCHANGED, None), None
    file_name = f"{name}.compare.png"
    size = format_size(head.scene.bounds)
    image = draw_comparison_image(
        f"{name} · changed",
        f"before: {settings.base_ref} · after: working tree · {size}",
        (base, head.scene),
        {view: changed_pixels(base_panels[view], framed_head[view]) for view in settings.views},
        bounds,
    )
    return Comparison(name, Status.CHANGED, file_name), (file_name, image)


def changed_pixels(base: Image.Image, head: Image.Image) -> Image.Image:
    """A mask of the pixels that differ between two panels of the same size."""
    differences = np.abs(np.asarray(base, dtype=int) - np.asarray(head, dtype=int))
    return Image.fromarray(((differences > CHANGE_THRESHOLD).any(axis=2) * 255).astype(np.uint8))


def draw_comparison_image(
    title: str, note: str, scenes: tuple[Scene, Scene], changes: Mapping[str, Image.Image], bounds: Bounds
) -> bytes:
    """The comparison image as a PNG file, with one row per view: before, after, and the changed pixels.

    `scenes` are the scene of the base and of the working tree. `changes` holds, by view, the mask of the changed
    pixels of the full-width panels in `bounds`.
    """
    framings = [frame_panel(VIEWS[view], bounds, COLUMN_WIDTH, MAX_CELL_HEIGHT) for view in changes]
    # Rendered at the size of the cells, the lines keep their width. Reduced panels would have thinner ones.
    before_cells, after_cells = (render_framings(scene, framings, bounds) for scene in scenes)
    rows_height = sum(VIEW_NAME_HEIGHT + framing.size[1] for framing in framings)
    image = new_sheet(COLUMN_HEADING_HEIGHT + rows_height + (len(framings) - 1) * style.GAP)
    draw = ImageDraw.Draw(image)
    draw_title(draw, title, note)
    column_left_xs = [style.MARGIN + column * (COLUMN_WIDTH + style.GAP) for column in range(len(COLUMNS))]
    heading_font = load_font(IMAGE_FONT_MEDIUM, style.LABEL_SIZE)
    for left_x, column_heading in zip(column_left_xs, COLUMNS, strict=True):
        draw.text((left_x, CONTENT_TOP_Y), column_heading, fill=style.INK, font=heading_font)
    view_font = load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE)
    top_y = CONTENT_TOP_Y + COLUMN_HEADING_HEIGHT
    for (view, change), framing, before, after in zip(
        changes.items(), framings, before_cells, after_cells, strict=True
    ):
        draw.text((style.MARGIN, top_y), view, fill=style.MUTED, font=view_font)
        top_y += VIEW_NAME_HEIGHT
        # Both framings look at the same centre, so their scales give the whole map from a cell to a panel.
        panel_pixels_per_cell_pixel = frame_panel(VIEWS[view], bounds).pixels_per_mm / framing.pixels_per_mm
        marked = mark_changes(after, change, panel_pixels_per_cell_pixel)
        for left_x, cell in zip(column_left_xs, (before, after, marked), strict=True):
            image.paste(cell, (left_x, top_y))
            draw.rectangle((left_x, top_y, left_x + cell.width - 1, top_y + cell.height - 1), outline=style.BORDER)
        top_y += framing.size[1] + style.GAP
    return encode_png(image)


def mark_changes(cell: Image.Image, change: Image.Image, scale: float) -> Image.Image:
    """The cell faded towards the paper colour, with the changes in the accent colour.

    `change` is the mask of the changed pixels of a panel that looks at the same centre as the cell. `scale` is the
    number of its pixels that one pixel of the cell covers along each axis.
    """
    # The size of the filter is odd. It grows each changed pixel, so that none is lost between the pixels of the cell.
    grown = change.filter(ImageFilter.MaxFilter(2 * round((CHANGE_WIDTH * scale - 1) / 2) + 1))
    left_x = change.width / 2 - scale * cell.width / 2
    top_y = change.height / 2 - scale * cell.height / 2
    mask = grown.transform(
        cell.size, Image.Transform.AFFINE, (scale, 0, left_x, 0, scale, top_y), Image.Resampling.NEAREST
    )
    marked = Image.blend(Image.new("RGB", cell.size, style.PAPER), cell, CHANGE_FADE)
    marked.paste(style.ACCENT, (0, 0), mask)
    return marked


def markdown_table(comparisons: Sequence[Comparison], views: Sequence[str]) -> str:
    """The Markdown table of the comparisons. It names the views that the statuses cover."""
    lines = [f"| Part | Status in {', '.join(views)} | Comparison |", "| --- | --- | --- |"]
    lines += [f"| {item.part} | {item.status} | {item.image or '-'} |" for item in comparisons]
    return "\n".join(lines)
