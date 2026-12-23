"""Text and symbols of a label, where they sit in the box."""

import re

from build123d import Align, Part, Pos, Text, extrude
from build123d.topology import Shape

from workshop.errors import WorkshopError
from workshop.fonts import FONT_CAP_HEIGHT, FONT_PATH

from .box_shape import BoxShape
from .parameters import (
    LABEL_CLEARANCE_PER_SIDE,
    LABEL_TEXT_FRONT_GAP,
    LABEL_TEXT_SIDE_MARGIN,
    LIP_INNER,
    SYMBOL_GAP,
    SYMBOL_SCALE,
    TEXT_DEPTH,
    TEXT_MARGIN,
    TEXT_SIDE_MARGIN,
)
from .profiles import as_sketch
from .symbols import symbol


def label_text(shape: BoxShape, label: str) -> Part:
    """Text inlaid in the shelf top, or in the face of the label insert, seen from above."""
    if shape.is_insert:
        width, front_y, _ = label_outline(shape)
        return text_block(
            shape,
            label,
            front_y,
            shape.ledge_y - LABEL_CLEARANCE_PER_SIDE,
            width - 2 * LABEL_TEXT_SIDE_MARGIN,
            "label",
            front_gap=LABEL_TEXT_FRONT_GAP,
        )
    visible_back = shape.length / 2 - (LIP_INNER[0][1] if shape.has_lip else shape.wall)
    return text_block(
        shape, label, shape.shelf_front_y, visible_back, shape.width - 2 * shape.wall - 2 * TEXT_SIDE_MARGIN, "shelf"
    )


def label_outline(shape: BoxShape) -> tuple[float, float, float]:
    """Label insert in its place in the box: (width, front y, back y)."""
    return shape.label_width, shape.pocket_front_y + LABEL_CLEARANCE_PER_SIDE, shape.ledge_y - LABEL_CLEARANCE_PER_SIDE


def text_block(
    shape: BoxShape,
    label: str,
    visible_front: float,
    visible_back: float,
    available_width: float,
    where: str,
    front_gap: float | None = None,
) -> Part:
    """Text at its given size centred in a band, or with its letters front_gap behind the band's front.
    Stops with a message when it does not fit."""
    font_size = shape.text_height / FONT_CAP_HEIGHT
    outline, symbol_extent = label_sketch(label, shape.text_height)
    block = Text("Hg", font_size, font_path=str(FONT_PATH)).bounding_box()  # capital top to descender bottom
    block_bottom, block_top = block.min.Y, block.max.Y
    if symbol_extent:
        block_bottom, block_top = min(block_bottom, symbol_extent[0]), max(block_top, symbol_extent[1])
    available_depth = visible_back - visible_front - 2 * TEXT_MARGIN
    bounds = outline.bounding_box()
    if available_width < bounds.size.X:
        raise WorkshopError(
            f"{shape.name}: label {label!r} is {bounds.size.X:.1f} mm wide at {shape.text_height:g} mm text "
            f"height, the {where} has room for {available_width:.1f} mm. Shorten the label or use a wider box."
        )
    if block_top - block_bottom > available_depth:
        raise WorkshopError(
            f"{shape.name}: {shape.text_height:g} mm text needs {block_top - block_bottom + 2 * TEXT_MARGIN:.1f} mm, "
            f"the visible {where} is {visible_back - visible_front:.1f} mm. "
            "Use a smaller text_height or a deeper shelf_depth."
        )
    shift_x = -(bounds.min.X + bounds.max.X) / 2
    if front_gap is None:
        shift_y = (visible_front + visible_back) / 2 - (block_bottom + block_top) / 2
    else:
        shift_y = visible_front + front_gap - bounds.min.Y
        if bounds.max.Y + shift_y > visible_back - TEXT_MARGIN:
            raise WorkshopError(
                f"{shape.name}: {shape.text_height:g} mm text {front_gap:g} mm from the front of the {where} "
                f"comes within {TEXT_MARGIN:g} mm of its back. Use a smaller text_height or a deeper shelf_depth."
            )
    # Upward whatever way an outline runs: a clockwise symbol face would otherwise extrude down.
    return Pos(shift_x, shift_y, shape.shelf_top - TEXT_DEPTH) * extrude(as_sketch(outline), TEXT_DEPTH, dir=(0, 0, 1))


def label_sketch(label: str, text_height: float) -> tuple[Shape, tuple[float, float] | None]:
    """Label text with {symbol} names replaced by symbols, laid out left to right on the font's baseline.
    Returns (sketch, (symbol bottom, symbol top) or None)."""
    font_size = text_height / FONT_CAP_HEIGHT
    baseline = Text("H", font_size, font_path=str(FONT_PATH), align=(Align.MIN, Align.NONE)).bounding_box().min.Y
    symbol_height = SYMBOL_SCALE * text_height
    symbol_center = baseline + text_height / 2
    gap = SYMBOL_GAP * text_height
    pieces: list[Shape] = []
    cursor, has_symbol = 0.0, False
    for part in re.split(r"(\{[^}]*\})", label):
        if part.startswith("{") and part.endswith("}"):
            piece = symbol(part[1:-1].split(), symbol_height)
            piece = Pos(cursor - piece.bounding_box().min.X, symbol_center) * piece
            has_symbol = True
        elif part.strip():
            piece = Text(part.strip(), font_size, font_path=str(FONT_PATH), align=(Align.MIN, Align.NONE))
            piece = Pos(cursor - piece.bounding_box().min.X, 0) * piece
        else:
            continue
        pieces.append(piece)
        cursor = piece.bounding_box().max.X + gap
    sketch = pieces[0]
    for piece in pieces[1:]:
        sketch = sketch + piece
    extent = (symbol_center - symbol_height / 2, symbol_center + symbol_height / 2) if has_symbol else None
    return sketch, extent
