"""Text and symbols of a label, where they sit in the box.

The box is centred on the origin and stands on z = 0. X is the width, Y is the length with the front at negative Y, and
Z points up.
"""

import re
from dataclasses import dataclass

from build123d import Align, Pos, Sketch, Text, extrude
from build123d.topology import Shape

# OCP is a compiled library without type information.
from OCP.Font import Font_FTFont, Font_FTFontParams  # pyright: ignore[reportAttributeAccessIssue]
from OCP.TCollection import TCollection_AsciiString  # pyright: ignore[reportAttributeAccessIssue]

from workshop.error import WorkshopError
from workshop.font import CAP_HEIGHT_RATIO, FONT_PATH

from .box_shape import BoxShape
from .parameters import (
    INSERT_TEXT_DEPTH,
    INSERT_TEXT_FRONT_MARGIN,
    INSERT_TEXT_SIDE_MARGIN,
    MAX_LABEL_WIDTH,
    MIN_TEXT_HEIGHT,
    SHELF_TEXT_DEPTH,
    SHELF_TEXT_SIDE_MARGIN,
    SYMBOL_GAP_RATIO,
    SYMBOL_HEIGHT_RATIO,
    TEXT_MARGIN,
)
from .profile import as_sketch
from .symbol import symbol

SYMBOL_NAME_PATTERN = re.compile(r"(\{[^}]*\})")


@dataclass(frozen=True)
class TextArea:
    """The visible face that the text goes on."""

    name: str
    front_y: float
    back_y: float
    text_width: float
    """What is left between the side margins."""
    text_depth: float
    front_margin: float | None = None
    """From the front to the letters. Without it, the text is centred."""

    @property
    def length(self) -> float:
        return self.back_y - self.front_y


@dataclass(frozen=True)
class TextLine:
    """Text and symbols on a line.

    `bottom_y` and `top_y` cover capitals, descenders and symbols, whether or not the text has any descenders. Inlay
    labels, whose text is in the box's shelf (`label_style` "inlay"), therefore share one baseline when they have one
    text height, the same box shape, and the same symbols or none. On insert labels the lowest point of the outline
    sits at the front margin, so their baseline depends on the characters and symbols. Accents and brackets can reach
    past `bottom_y` and `top_y`.
    """

    outline: Sketch
    bottom_y: float
    top_y: float

    @property
    def length(self) -> float:
        return self.top_y - self.bottom_y

    @property
    def centre_y(self) -> float:
        """The middle between `bottom_y` and `top_y`."""
        return (self.bottom_y + self.top_y) / 2


def label_text(shape: BoxShape, label: str) -> Shape:
    """Text inlaid in the shelf, or in the face of the label insert, seen from above."""
    check_characters(shape, label)
    area = insert_text_area(shape) if shape.holds_insert else shelf_text_area(shape)
    line = text_line(label, shape.text_height)
    check_text(shape, label, line, area)
    bounds = line.outline.bounding_box()
    centre_x = (bounds.min.X + bounds.max.X) / 2
    if area.front_margin is None:
        y = (area.front_y + area.back_y) / 2 - line.centre_y
    else:
        y = area.front_y + area.front_margin - bounds.min.Y
    # Upward whatever way an outline runs: a clockwise symbol face would otherwise extrude down.
    text = extrude(line.outline, area.text_depth, dir=(0, 0, 1))
    return Pos(-centre_x, y, shape.shelf_top_z - area.text_depth) * text


def shelf_text_area(shape: BoxShape) -> TextArea:
    """The shelf from its front to the lip's ledge, or to the back wall without a lip, with its text centred."""
    return TextArea(
        name="shelf",
        front_y=shape.shelf_front_y,
        back_y=shape.ledge_y if shape.has_lip else shape.cavity_back_y,
        text_width=shape.width - 2 * shape.wall_thickness - 2 * SHELF_TEXT_SIDE_MARGIN,
        text_depth=SHELF_TEXT_DEPTH,
    )


def insert_text_area(shape: BoxShape) -> TextArea:
    """The face of the label insert, with the text at a fixed margin from the front."""
    return TextArea(
        name="label insert",
        front_y=shape.label_front_y,
        back_y=shape.label_back_y,
        text_width=shape.label_width - 2 * INSERT_TEXT_SIDE_MARGIN,
        text_depth=INSERT_TEXT_DEPTH,
        front_margin=INSERT_TEXT_FRONT_MARGIN,
    )


def check_characters(shape: BoxShape, label: str) -> None:
    """Stops with a message when the label font cannot draw a character outside the {symbol} names."""
    font = Font_FTFont()
    font.Init(TCollection_AsciiString(str(FONT_PATH)), Font_FTFontParams())
    # The raw label, because Python's strip silently drops characters such as a no-break space.
    for character in SYMBOL_NAME_PATTERN.sub("", label):
        # The font maps some invisible format characters, and has characters that it renders as nothing. It also has
        # a character that renders but whose outline cannot be cut from the box. The outline comes last, because
        # making one of a control character crashes Python.
        if character == " " or (
            character.isprintable()
            and font.HasSymbol(character)
            and font.RenderGlyph(character)
            and text_outline(character, shape.text_height).is_valid
        ):
            continue
        code_point = f"U+{ord(character):04X}"
        named = f'"{character}" ({code_point})' if character.isprintable() else code_point
        raise WorkshopError(
            f"box {shape.number}: label has the character {named}, which the label font cannot draw. "
            "Remove the character or replace it, using an ordinary space in place of a tab or a no-break space"
        )


def check_text(shape: BoxShape, label: str, line: TextLine, area: TextArea) -> None:
    """Stops with a message when the label is too wide for the text area, or needs more depth than the area has."""
    width = line.outline.bounding_box().size.X
    if width > area.text_width:
        has_widest_insert = shape.holds_insert and shape.label_width >= MAX_LABEL_WIDTH
        advice = "Shorten the label" if has_widest_insert else "Shorten the label or use a wider box"
        raise WorkshopError(
            f'box {shape.number}: label "{label}" is {width:.1f} mm wide at {shape.text_height:g} mm text '
            f"height, but the {area.name} has room for {area.text_width:.1f} mm. {advice}"
        )
    if length_needed_on_area(line, area) > area.length:
        fits_smaller = length_needed_on_area(text_line(label, MIN_TEXT_HEIGHT), area) <= area.length
        advice = "Use a smaller text_height" if fits_smaller else "Use a deeper shelf_depth"
        raise WorkshopError(
            f'box {shape.number}: label "{label}" at {shape.text_height:g} mm text height does not fit '
            f"the visible depth of the {area.name}. {advice}"
        )


def length_needed_on_area(line: TextLine, area: TextArea) -> float:
    """The length that a text area needs for the line where `label_text` places it."""
    bounds = line.outline.bounding_box()
    length_with_margins = line.length + 2 * TEXT_MARGIN
    if area.front_margin is None:
        return max(length_with_margins, 2 * max(line.centre_y - bounds.min.Y, bounds.max.Y - line.centre_y))
    return max(length_with_margins, area.front_margin + bounds.size.Y + TEXT_MARGIN)


def text_line(label: str, text_height: float) -> TextLine:
    """The label from left to right, with each {symbol} name replaced by its symbol, centred on the capitals."""
    capitals_and_descenders = text_outline("Hg", text_height).bounding_box()
    baseline_y = text_outline("H", text_height).bounding_box().min.Y
    bottom_y, top_y = capitals_and_descenders.min.Y, capitals_and_descenders.max.Y
    symbol_height = SYMBOL_HEIGHT_RATIO * text_height
    symbol_centre_y = baseline_y + text_height / 2
    pieces: list[Sketch] = []
    left_x = 0.0
    for word in filter(None, (part.strip() for part in SYMBOL_NAME_PATTERN.split(label))):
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
    """A flat outline in the label font that starts at x = 0 and whose capitals are `text_height` tall."""
    return Text(text, text_height / CAP_HEIGHT_RATIO, font_path=str(FONT_PATH), align=(Align.MIN, Align.NONE))
