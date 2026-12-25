"""The font for text on parts: Roboto Condensed Bold, version 2.138, Apache License 2.0.

Letters in version 3 have outlines that cross themselves, which build123d cannot turn into solids.
"""

from pathlib import Path

FONT_PATH = Path(__file__).parent / "RobotoCondensed-Bold.ttf"
CAP_HEIGHT_RATIO = 1456 / 2048  # Of the font size, from the font's OS/2 table.
