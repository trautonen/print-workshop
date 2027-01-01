"""The colours and sizes that images share. Sizes are in pixels of the finished image."""

PAPER = "#f6f8fa"  # The background.
INK = "#1f2328"  # Text and edges.
MUTED = "#59636e"  # Text that is secondary to the title, and the lines of the rulers.
ACCENT = "#c9007f"  # What an image points out, such as changed pixels.
BORDER = "#d1d9e0"  # Around the drawings that stand side by side in an image.
BODY = "#c9ccd1"  # A part in a render.
HARDWARE = "#7d8590"
INLAYS = ("#2f6fb7", "#a8321f", "#3d9a62")  # The first, second and third inlay.
# The parts in a flat drawing, light enough for an ink outline to show.
PART_FILLS = ("#e8b484", "#84b4dc", "#4f9a84", "#f0d878", "#9c84cc", "#a8704c", "#b4e0a0", "#e090a8")

IMAGE_WIDTH = 1600  # Twice the width of a pull request, so that images stay sharp on dense screens.
SUPERSAMPLING = 2  # Smooth edges that do not depend on the graphics driver.
MARGIN = 32
GAP = 24
PADDING = 8
PANEL_INSET = 24  # From the edges of a panel to the model in it.
LINE_WIDTH = 2
MAX_PANEL_HEIGHT = 1000
MIN_PANEL_HEIGHT = 120
TITLE_SIZE = 36
HEADING_SIZE = 28
NOTE_SIZE = 24
SWATCH_SIZE = 24
TICK_LENGTH = 8
MIN_HORIZONTAL_TICK_SPACING = 120
MIN_UPRIGHT_TICK_SPACING = 48  # Closer than across, so that a low drawing still has two numbers.
RING_RADIUS = 14  # To the outer edge of the accent colour.
RING_WIDTH = 4
RING_PAPER_WIDTH = 2  # On each side of the ring, so that it shows on every fill.
