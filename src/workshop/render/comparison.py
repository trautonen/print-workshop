"""Compares scenes with the base and draws the images of the changed and added ones.

Two STEP files of the same bodies can still render to slightly different pixels. Scenes are therefore compared by their
bodies first, and by their renders only when the bodies differ.
"""

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from workshop.font import IMAGE_FONT_MEDIUM, IMAGE_FONT_REGULAR
from workshop.image import style
from workshop.image.sheet import CONTENT_TOP_Y, CONTENT_WIDTH, draw_title, encode_png, load_font, new_sheet
from workshop.render.drawing import (
    VIEWS,
    RenderedScene,
    format_size,
    frame_panel,
    panel_height,
    render_framings,
    render_scene,
)
from workshop.render.match import ShapePredicate, have_equal_bodies
from workshop.render.scene import Bounds, Scene, enclosing_bounds

COLUMNS = ("before", "after", "changed")
# The sizes of the comparison images and of the images of added parts or assemblies, in pixels.
VIEW_NAME_HEIGHT = 36  # From the top of a view name to its cells.
# The sizes of the comparison images, in pixels.
MAX_CELL_HEIGHT = 460
COLUMN_HEADING_HEIGHT = 44  # From the top of the column headings to the first view name.
CHANGE_WIDTH = 3  # About how wide a single changed pixel is in a cell.
# The grid of the image of an added part or assembly.
VIEW_COLUMN_COUNT = 2
MAX_VIEW_CELL_HEIGHT = 700  # The proportions of the cells of a comparison, at the width of two columns.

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
    """The file name of the image of a part or the assembly that changed or is added."""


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
    """The comparison of one scene, with the file name and content of its image when the scene changed or is added.

    A removed scene gets no image.
    """
    if head is None:
        return Comparison(name, Status.REMOVED, None), None
    if base is None:
        file_name = f"{name}.added.png"
        image = draw_views_image(f"{name} · added", format_size(head.scene.bounds), head.scene, settings.views)
        return Comparison(name, Status.ADDED, file_name), (file_name, image)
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
    width = column_width(len(COLUMNS))
    framings = [frame_panel(VIEWS[view], bounds, width, MAX_CELL_HEIGHT) for view in changes]
    # Rendered at the size of the cells, the lines keep their width. Reduced panels would have thinner ones.
    before_cells, after_cells = (render_framings(scene, framings, bounds) for scene in scenes)
    image = new_sheet(COLUMN_HEADING_HEIGHT + rows_height([framing.size[1] for framing in framings]))
    draw = ImageDraw.Draw(image)
    draw_title(draw, title, note)
    column_left_xs = [column_left_x(column, width) for column in range(len(COLUMNS))]
    heading_font = load_font(IMAGE_FONT_MEDIUM, style.HEADING_SIZE)
    for left_x, column_heading in zip(column_left_xs, COLUMNS, strict=True):
        draw.text((left_x, CONTENT_TOP_Y), column_heading, fill=style.INK, font=heading_font)
    top_y = CONTENT_TOP_Y + COLUMN_HEADING_HEIGHT
    for (view, change), framing, before, after in zip(
        changes.items(), framings, before_cells, after_cells, strict=True
    ):
        # Both framings look at the same centre, so their scales give the whole map from a cell to a panel.
        panel_pixels_per_cell_pixel = frame_panel(VIEWS[view], bounds).pixels_per_mm / framing.pixels_per_mm
        marked = mark_changes(after, change, panel_pixels_per_cell_pixel)
        for left_x, cell, view_name in zip(column_left_xs, (before, after, marked), (view, None, None), strict=True):
            draw_cell(image, cell, (left_x, top_y), view_name)
        top_y += row_pitch(framing.size[1])
    return encode_png(image)


def draw_views_image(title: str, note: str, scene: Scene, views: Sequence[str]) -> bytes:
    """The views of a scene as a PNG file, all at the same scale.

    The views fill a grid of two columns row by row, in their order. A single view takes the whole width.
    """
    column_count = min(len(views), VIEW_COLUMN_COUNT)
    width = column_width(column_count)
    fitted = [frame_panel(VIEWS[view], scene.bounds, width, MAX_VIEW_CELL_HEIGHT) for view in views]
    scale = min(framing.pixels_per_mm for framing in fitted)
    scaled = [replace(framing, pixels_per_mm=scale) for framing in fitted]
    row_heights = [
        max(panel_height(framing, scene.bounds) for framing in row)
        for row in itertools.batched(scaled, column_count, strict=False)
    ]
    framings = [
        replace(framing, size=(width, row_heights[index // column_count])) for index, framing in enumerate(scaled)
    ]
    cells = render_framings(scene, framings, scene.bounds)
    image = new_sheet(rows_height(row_heights))
    draw_title(ImageDraw.Draw(image), title, note)
    top_y = CONTENT_TOP_Y
    rows = itertools.batched(zip(views, cells, strict=True), column_count, strict=False)
    for row, height in zip(rows, row_heights, strict=True):
        for column, (view, cell) in enumerate(row):
            draw_cell(image, cell, (column_left_x(column, width), top_y), view)
        top_y += row_pitch(height)
    return encode_png(image)


def column_width(column_count: int) -> int:
    """The width of each of this many columns, which share the content width with a gap between neighbours."""
    return (CONTENT_WIDTH - (column_count - 1) * style.GAP) // column_count


def column_left_x(column: int, width: int) -> int:
    """The left edge of the column with this index, counted from 0, among columns of this width."""
    return style.MARGIN + column * (width + style.GAP)


def row_pitch(cell_height: int) -> int:
    """The distance from the top of a row with cells of this height to the top of the next row."""
    return VIEW_NAME_HEIGHT + cell_height + style.GAP


def rows_height(cell_heights: Sequence[int]) -> int:
    """The height of rows of cells of these heights, each with a view name above it and a gap between rows."""
    return sum(row_pitch(height) for height in cell_heights) - style.GAP


def draw_cell(image: Image.Image, cell: Image.Image, corner: tuple[int, int], view_name: str | None) -> None:
    """Draws a cell with its border, and the name of its view above it when given.

    `corner` is the top left corner of the place of the name. The cell starts VIEW_NAME_HEIGHT below it, also
    without a name.
    """
    draw = ImageDraw.Draw(image)
    left_x, top_y = corner
    if view_name is not None:
        draw.text(corner, view_name, fill=style.MUTED, font=load_font(IMAGE_FONT_REGULAR, style.NOTE_SIZE))
    top_y += VIEW_NAME_HEIGHT
    image.paste(cell, (left_x, top_y))
    draw.rectangle((left_x, top_y, left_x + cell.width - 1, top_y + cell.height - 1), outline=style.BORDER)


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
