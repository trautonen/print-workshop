"""The colours and sizes that images share. Sizes are in pixels of the finished image."""

PAPER = "#f6f8fa"  # The background.
INK = "#1f2328"  # Text and edges.
MUTED = "#59636e"  # Text that is secondary to the title.
ACCENT = "#c9007f"  # Changed pixels.
BORDER = "#d1d9e0"  # Around the renders that stand side by side.
BODY = "#c9ccd1"  # A part in a render.
HARDWARE = "#7d8590"
INLAYS = ("#2f6fb7", "#a8321f", "#3d9a62")  # The first, second and third inlay.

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
