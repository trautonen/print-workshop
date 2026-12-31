"""The fonts, all Roboto version 2.138 under the Apache License 2.0.

Roboto Condensed Bold is the font for text on parts, and it also draws the text of images of sliced layers. Roboto
Regular and Medium draw the text of the renders of views, of section drawings, of comparison images and of the images of
added parts or assemblies.
Letters in version 3 have outlines that cross themselves, which build123d cannot turn into solids.
"""

from pathlib import Path

FONT_PATH = Path(__file__).parent / "RobotoCondensed-Bold.ttf"
CAP_HEIGHT_RATIO = 1456 / 2048  # Of the font size, from the font's OS/2 table.
IMAGE_FONT_REGULAR = Path(__file__).parent / "Roboto-Regular.ttf"
IMAGE_FONT_MEDIUM = Path(__file__).parent / "Roboto-Medium.ttf"
