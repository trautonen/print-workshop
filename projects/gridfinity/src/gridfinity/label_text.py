"""Text and symbols of a label, where they sit in the box.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

import re
from dataclasses import dataclass

from build123d import Align, Pos, Sketch, Text, extrude
from build123d.topology import Shape

from workshop.errors import WorkshopError
from workshop.fonts import CAP_HEIGHT_RATIO, FONT_PATH

from .box_shape import BoxShape
from .parameters import (
    INSERT_TEXT_FRONT_MARGIN,
    INSERT_TEXT_SIDE_MARGIN,
    LEDGE_INSET,
    SHELF_TEXT_SIDE_MARGIN,
    SYMBOL_GAP_RATIO,
    SYMBOL_HEIGHT_RATIO,
    TEXT_DEPTH,
    TEXT_MARGIN,
)
from .profiles import as_sketch
from .symbols import symbol


@dataclass(frozen=True)
class TextArea:
    """The visible face that the text goes on."""

    name: str
    front_y: float
    back_y: float
    text_width: float
    """What is left between the side margins."""
    front_margin: float | None = None
    """From the front to the letters. Without it, the text is centred."""

    @property
    def length(self) -> float:
        return self.back_y - self.front_y


@dataclass(frozen=True)
class TextLine:
    """Text and symbols on a line.

    `bottom_y` and `top_y` cover capitals, descenders and symbols, whether or not the text has any descenders. Labels
    with the same symbols or without any therefore share one baseline.
    """

    outline: Sketch
    bottom_y: float
    top_y: float

    @property
    def length(self) -> float:
        return self.top_y - self.bottom_y


def label_text(shape: BoxShape, label: str) -> Shape:
    """Text inlaid in the shelf, or in the face of the label insert, seen from above."""
    area = insert_text_area(shape) if shape.holds_insert else shelf_text_area(shape)
    line = text_line(label, shape.text_height)
    check_text(shape, label, line, area)
    bounds = line.outline.bounding_box()
    centre_x = (bounds.min.X + bounds.max.X) / 2
    if area.front_margin is None:
        y = (area.front_y + area.back_y) / 2 - (line.bottom_y + line.top_y) / 2
    else:
        y = area.front_y + area.front_margin - bounds.min.Y
    # Upward whatever way an outline runs: a clockwise symbol face would otherwise extrude down.
    text = extrude(line.outline, TEXT_DEPTH, dir=(0, 0, 1))
    return Pos(-centre_x, y, shape.shelf_top_z - TEXT_DEPTH) * text


def shelf_text_area(shape: BoxShape) -> TextArea:
    covered_by_back = LEDGE_INSET if shape.has_lip else shape.wall_thickness
    return TextArea(
        name="shelf",
        front_y=shape.shelf_front_y,
        back_y=shape.length / 2 - covered_by_back,
        text_width=shape.width - 2 * shape.wall_thickness - 2 * SHELF_TEXT_SIDE_MARGIN,
    )


def insert_text_area(shape: BoxShape) -> TextArea:
    return TextArea(
        name="label",
        front_y=shape.label_front_y,
        back_y=shape.label_back_y,
        text_width=shape.label_width - 2 * INSERT_TEXT_SIDE_MARGIN,
        front_margin=INSERT_TEXT_FRONT_MARGIN,
    )


def check_text(shape: BoxShape, label: str, line: TextLine, area: TextArea) -> None:
    size = line.outline.bounding_box().size
    width, length = size.X, size.Y
    if width > area.text_width:
        raise WorkshopError(
            f'box {shape.number}: label "{label}" is {width:.1f} mm wide at {shape.text_height:g} mm text '
            f"height, but the {area.name} has room for {area.text_width:.1f} mm. "
            "Shorten the label or use a wider box"
        )
    needed_length = line.length + 2 * TEXT_MARGIN
    if needed_length > area.length:
        raise WorkshopError(
            f"box {shape.number}: {shape.text_height:g} mm text needs {needed_length:.1f} mm, "
            f"but the visible {area.name} is {area.length:.1f} mm. "
            "Use a smaller text_height or a deeper shelf_depth"
        )
    if area.front_margin is not None and area.front_margin + length + TEXT_MARGIN > area.length:
        raise WorkshopError(
            f"box {shape.number}: {shape.text_height:g} mm text {area.front_margin:g} mm from the front of the "
            f"{area.name} comes within {TEXT_MARGIN:g} mm of its back. "
            "Use a smaller text_height or a deeper shelf_depth"
        )


def text_line(label: str, text_height: float) -> TextLine:
    """The label from left to right, with each {symbol} name replaced by its symbol, centred on the capitals."""
    capitals_and_descenders = text_outline("Hg", text_height).bounding_box()
    baseline_y = text_outline("H", text_height).bounding_box().min.Y
    bottom_y, top_y = capitals_and_descenders.min.Y, capitals_and_descenders.max.Y
    symbol_height = SYMBOL_HEIGHT_RATIO * text_height
    symbol_centre_y = baseline_y + text_height / 2
    pieces: list[Sketch] = []
    left_x = 0.0
    for word in filter(None, (part.strip() for part in re.split(r"(\{[^}]*\})", label))):
        if word.startswith("{") and word.endswith("}"):
            piece = Pos(0, symbol_centre_y) * symbol(word[1:-1].split(), symbol_height)
            bottom_y = min(bottom_y, symbol_centre_y - symbol_height / 2)
            top_y = max(top_y, symbol_centre_y + symbol_height / 2)
        else:
            piece = text_outline(word, text_height)
        piece = Pos(left_x - piece.bounding_box().min.X) * piece
        pieces.append(piece)
        left_x = piece.bounding_box().max.X + SYMBOL_GAP_RATIO * text_height
    return TextLine(as_sketch(pieces[0] + pieces[1:]), bottom_y, top_y)


def text_outline(text: str, text_height: float) -> Sketch:
    return Text(text, text_height / CAP_HEIGHT_RATIO, font_path=str(FONT_PATH), align=(Align.MIN, Align.NONE))
