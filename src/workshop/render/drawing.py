"""Draws scenes from fixed views into PNG files."""

import ctypes
import itertools
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from io import BytesIO
from typing import TYPE_CHECKING

import numpy as np
import trimesh
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from workshop.error import WorkshopError
from workshop.font import FONT_PATH
from workshop.render.match import Body
from workshop.render.scene import Bounds, Scene

if TYPE_CHECKING:
    from workshop.render.section import Gap

try:
    # The render extra is optional, so a plain `uv sync` has no pyvista to resolve. The handler below reports it.
    import pyvista as pv  # pyright: ignore[reportMissingImports]
except ModuleNotFoundError as error:
    raise WorkshopError(
        "packages pyvista and vtk: they are missing. Run uv sync --extra render to install them"
    ) from error

IMAGE_SIZE = (1200, 900)  # Width and height in pixels.
BACKGROUND_COLOUR = "#ffffff"
MARGIN = 0.08  # Of the image, on each side along the limiting dimension.
EDGE_COLOUR = "#2b2b2b"
EDGE_FEATURE_ANGLE = 30.0  # In degrees. Edges between faces that turn by more than this are drawn.
EDGE_LINE_WIDTH = 1.5  # In pixels.
AMBIENT_LIGHT = 0.35
# Each light is (position, intensity) in camera coordinates, aimed at the focal point, so that every view is lit alike.
LIGHTS = (((-1.0, 1.0, 1.0), 0.75), ((1.0, 0.3, 1.0), 0.3))
# The layout of the drawing of a cut, in pixels. The rulers stay inside the margin.
DRAWING_FONT_SIZE = 20
DRAWING_TITLE_Y = 16
RULER_LEFT_X = 70
RULER_BOTTOM_HEIGHT = 50
RULER_TOP_Y = 48
RULER_END_GAP = 16
TICK_LENGTH = 6
MIN_TICK_SPACING = 80
MARK_RADIUS = 14
MARK_LEADER_LENGTH = 24
LABEL_PADDING = 4
LABEL_INSET = 24  # From the side rulers, which clears the names of the axes.
DEPTH_STEP = 0.01  # In mm towards the camera, so that faces of one plane do not flicker against each other.


@dataclass(frozen=True)
class View:
    """Where the camera of a render is, and which way is up in the image."""

    direction: tuple[float, float, float]
    """From the centre of the model to the camera."""
    up: tuple[float, float, float]


VIEWS = {
    "iso": View((-1, -1, 1), (0, 0, 1)),
    "iso_under": View((1, 1, -1), (0, 0, 1)),
    "front": View((0, -1, 0), (0, 0, 1)),
    "top": View((0, 0, 1), (0, 1, 0)),
    "right": View((1, 0, 0), (0, 0, 1)),
    "bottom": View((0, 0, -1), (0, -1, 0)),
}
DEFAULT_VIEWS = ("iso", "iso_under", "front", "top")
AXES = "xyz"
EXTENT_NAMES = ("width", "length", "height")  # Of the extents along x, y and z.

EGL_MESSAGE = (
    "system library EGL: it is missing, and rendering needs it. "
    "Install the system packages libegl1 and libegl-mesa0 "
    "(on Debian and Ubuntu: sudo apt-get install libegl1 libegl-mesa0)"
)


@dataclass(frozen=True)
class RenderedScene:
    """A scene together with its renders."""

    scene: Scene
    renders: dict[str, bytes]
    """PNG files by view, framed to the scene's own bounds."""


@dataclass(frozen=True)
class CutDrawing:
    """What the drawing of a cut shows."""

    scene: Scene
    """The faces of the cut."""
    view_name: str
    """The view that looks along the normal of the plane."""
    bounds: Bounds
    """The box that the drawing is framed to."""
    drawing_axes: tuple[int, int]
    """The indices of the axes that run to the right and up in the drawing."""
    title: str
    shared: Sequence[Body] = ()
    """The areas where parts overlap, which lie on top."""
    gap: "Gap | None" = None


@dataclass(frozen=True)
class Framing:
    """How a view in parallel projection maps millimetres to the image."""

    centre: NDArray[np.float64]
    """The point of the model in the middle of the image."""
    forward: NDArray[np.float64]
    """The unit vectors into the image, to its right and to its top."""
    right: NDArray[np.float64]
    up: NDArray[np.float64]
    half_height: float
    """Half of the height of the image, in mm."""

    @property
    def pixels_per_mm(self) -> float:
        return IMAGE_SIZE[1] / (2 * self.half_height)

    def pixel(self, point: NDArray[np.float64]) -> tuple[float, float]:
        """The place of a point of the model in the image, from the top left corner."""
        offset = (point - self.centre) * self.pixels_per_mm
        return float(IMAGE_SIZE[0] / 2 + offset @ self.right), float(IMAGE_SIZE[1] / 2 - offset @ self.up)


def egl_problem() -> str | None:
    """Why VTK cannot render offscreen on this system, or None."""
    if sys.platform != "linux":
        return None
    try:
        egl = ctypes.CDLL("libEGL.so.1")
    except OSError:
        return EGL_MESSAGE
    egl.eglGetDisplay.restype = ctypes.c_void_p
    egl.eglGetDisplay.argtypes = [ctypes.c_void_p]
    # Without the vendor library, VTK crashes instead of raising. eglInitialize is no use here, because it fails in
    # containers where VTK renders.
    return None if egl.eglGetDisplay(None) else EGL_MESSAGE


def prepare_renderer() -> None:
    """Checks the system before the first window exists, because VTK segfaults when EGL is missing."""
    problem = egl_problem()
    if problem:
        raise WorkshopError(problem)
    if sys.platform == "linux":
        os.environ.setdefault("VTK_DEFAULT_OPENGL_WINDOW", "vtkEGLRenderWindow")


def parse_views(text: str | None) -> list[str]:
    """The names of the views that the text of --views lists, or of the default views without a text."""
    if text is None:
        return list(DEFAULT_VIEWS)
    names = [name.strip() for name in text.split(",") if name.strip()]
    for name in names:
        if name not in VIEWS:
            raise WorkshopError(
                f'view "{name}": there is no such view. Change it in --views. Views: {", ".join(VIEWS)}'
            )
    if not names:
        raise WorkshopError(f"option --views: it names no view. Give at least one. Views: {', '.join(VIEWS)}")
    return list(dict.fromkeys(names))


def frame_view(view: View, bounds: Bounds) -> Framing:
    """The framing that looks at the centre of the box, so that the box fills the image up to the margin."""
    centre = bounds.mean(axis=0)
    forward = -np.array(view.direction, dtype=float)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, view.up)
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    corners = trimesh.bounds.corners(bounds) - centre
    half_width = np.abs(corners @ right).max()
    half_height = np.abs(corners @ up).max()
    aspect = IMAGE_SIZE[0] / IMAGE_SIZE[1]
    return Framing(centre, forward, right, up, max(half_height, half_width / aspect) / (1 - 2 * MARGIN))


def frame_camera(camera: pv.Camera, view: View, bounds: Bounds) -> None:
    """Looks at the centre of the box in parallel projection, so that the box fills the image up to the margin."""
    framing = frame_view(view, bounds)
    camera.parallel_projection = True
    camera.focal_point = tuple(framing.centre)
    camera.position = tuple(framing.centre - framing.forward * 4 * max(np.linalg.norm(bounds[1] - bounds[0]), 1.0))
    camera.up = tuple(framing.up)
    camera.parallel_scale = framing.half_height


def render_scene(scene: Scene, views: Sequence[str], bounds: Bounds) -> dict[str, bytes]:
    """PNG files by view, framed to `bounds`."""
    prepare_renderer()
    plotter = pv.Plotter(off_screen=True, window_size=list(IMAGE_SIZE), lighting="none")
    try:
        plotter.background_color = pv.Color(BACKGROUND_COLOUR)
        for position, intensity in LIGHTS:
            plotter.add_light(
                pv.Light(position=position, focal_point=(0, 0, 0), intensity=intensity, light_type="camera light")
            )
        for body in scene.bodies:
            surface = pv.from_trimesh(body.mesh, pass_data=False)
            plotter.add_mesh(
                surface, color=body.colour, smooth_shading=False, ambient=AMBIENT_LIGHT, diffuse=1.0, specular=0.0
            )
            edges = surface.extract_feature_edges(
                feature_angle=EDGE_FEATURE_ANGLE,
                boundary_edges=True,
                non_manifold_edges=False,
                feature_edges=True,
                manifold_edges=False,
            )
            # A rounded body has no such edges, and pyvista raises an error for an empty mesh.
            if edges.n_points:
                plotter.add_mesh(edges, color=EDGE_COLOUR, line_width=EDGE_LINE_WIDTH, lighting=False)
        images = {}
        for name in views:
            frame_camera(plotter.camera, VIEWS[name], bounds)
            plotter.reset_camera_clipping_range()
            # Without this, screenshot returns the previous view again.
            plotter.render()
            images[name] = encode_png(np.asarray(plotter.screenshot(return_img=True), dtype=np.uint8))
        return images
    finally:
        plotter.close()


def render_cut(cut: CutDrawing) -> bytes:
    """A flat drawing to scale of a cut as a PNG file.

    It has rulers in the coordinates of the model and a mark at the gap. The title gives the overall extents of the
    faces in the two axes of the drawing: width for x, length for y and height for z.
    """
    framing = frame_view(VIEWS[cut.view_name], cut.bounds)
    bodies = []
    for layer, body in enumerate([*cut.scene.bodies, *cut.shared]):
        mesh = body.mesh.copy()
        mesh.apply_translation(-framing.forward * DEPTH_STEP * layer)
        bodies.append(replace(body, mesh=mesh))
    pixels = decode_png(render_scene(Scene(bodies), [cut.view_name], cut.bounds)[cut.view_name])

    image = Image.fromarray(pixels)
    draw = ImageDraw.Draw(image)
    # The basic layout is the same on every system, unlike the layout with Raqm.
    font = ImageFont.truetype(str(FONT_PATH), DRAWING_FONT_SIZE, layout_engine=ImageFont.Layout.BASIC)
    draw_rulers(draw, framing, font, cut.drawing_axes)
    extents = cut.scene.bounds[1] - cut.scene.bounds[0]
    sizes = ", ".join(f"{EXTENT_NAMES[axis]} {extents[axis]:.2f} mm" for axis in cut.drawing_axes)
    draw.text(
        (RULER_LEFT_X, DRAWING_TITLE_Y),
        f"{cut.title}: {sizes}",
        fill=EDGE_COLOUR,
        font=font,
    )
    if cut.gap is not None:
        draw_gap_mark(draw, framing, font, cut.gap)
    return encode_png(np.asarray(image, dtype=np.uint8))


def draw_rulers(
    draw: ImageDraw.ImageDraw, framing: Framing, font: ImageFont.FreeTypeFont, drawing_axes: tuple[int, int]
) -> None:
    """Draws rulers in mm along the left and bottom edges of the image."""
    image_width, image_height = IMAGE_SIZE
    ruler_y = image_height - RULER_BOTTOM_HEIGHT
    draw.line([(RULER_LEFT_X, ruler_y), (image_width - RULER_END_GAP, ruler_y)], fill=EDGE_COLOUR)
    draw.line([(RULER_LEFT_X, RULER_TOP_Y), (RULER_LEFT_X, ruler_y)], fill=EDGE_COLOUR)
    step = tick_step(MIN_TICK_SPACING / framing.pixels_per_mm)
    decimals = max(0, -math.floor(math.log10(step)))

    centre = float(framing.centre @ framing.right)
    for value in tick_values(
        centre + (RULER_LEFT_X - image_width / 2) / framing.pixels_per_mm,
        centre + (image_width / 2 - RULER_END_GAP) / framing.pixels_per_mm,
        step,
    ):
        x, _ = framing.pixel(framing.right * value)
        draw.line([(x, ruler_y), (x, ruler_y + TICK_LENGTH)], fill=EDGE_COLOUR)
        draw.text((x, ruler_y + TICK_LENGTH + 2), f"{value:.{decimals}f}", fill=EDGE_COLOUR, font=font, anchor="ma")

    centre = float(framing.centre @ framing.up)
    for value in tick_values(
        centre + (image_height / 2 - ruler_y) / framing.pixels_per_mm,
        centre + (image_height / 2 - RULER_TOP_Y) / framing.pixels_per_mm,
        step,
    ):
        _, y = framing.pixel(framing.up * value)
        draw.line([(RULER_LEFT_X - TICK_LENGTH, y), (RULER_LEFT_X, y)], fill=EDGE_COLOUR)
        draw.text(
            (RULER_LEFT_X - TICK_LENGTH - 2, y), f"{value:.{decimals}f}", fill=EDGE_COLOUR, font=font, anchor="rm"
        )

    right_name, up_name = (AXES[axis] for axis in drawing_axes)
    draw.text((image_width - RULER_END_GAP, ruler_y - 4), right_name, fill=EDGE_COLOUR, font=font, anchor="rd")
    draw.text((RULER_LEFT_X + 6, RULER_TOP_Y), up_name, fill=EDGE_COLOUR, font=font, anchor="la")


def tick_step(smallest: float) -> float:
    """The smallest of 1, 2 and 5 times a power of ten that is at least `smallest`."""
    power = 10.0 ** math.floor(math.log10(smallest))
    return next(factor * power for factor in (1, 2, 5, 10) if factor * power >= smallest)


def tick_values(lowest: float, highest: float, step: float) -> list[float]:
    """The multiples of the step from `lowest` to `highest`."""
    return [index * step for index in range(math.ceil(lowest / step), math.floor(highest / step) + 1)]


def draw_gap_mark(draw: ImageDraw.ImageDraw, framing: Framing, font: ImageFont.FreeTypeFont, gap: "Gap") -> None:
    """Draws the line between the two points of the gap, a ring around it, and the distance."""
    ends = [framing.pixel(np.array(point)) for point in (gap.first_point, gap.second_point)]
    x, y = (ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2
    draw.line(ends, fill=EDGE_COLOUR, width=2)
    radius = max(MARK_RADIUS, math.dist(*ends) / 2 + 4)
    draw.ellipse([x - radius, y - radius, x + radius, y + radius], outline=EDGE_COLOUR, width=2)

    text = f"{gap.distance:.2f} mm"
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    size = (right - left + 2 * LABEL_PADDING, bottom - top + 2 * LABEL_PADDING)
    label_x, label_y = place_label(size, (x, y), ends, radius)
    # The leader starts at the ring, or in the middle of the gap when the label lies inside the ring.
    nearest_x = min(max(x, label_x), label_x + size[0])
    nearest_y = min(max(y, label_y), label_y + size[1])
    length = math.dist((x, y), (nearest_x, nearest_y))
    start = radius / length if radius < length else 0.0
    draw.line(
        [(x + (nearest_x - x) * start, y + (nearest_y - y) * start), (nearest_x, nearest_y)], fill=EDGE_COLOUR, width=1
    )
    draw.rectangle(
        [label_x, label_y, label_x + size[0], label_y + size[1]], fill=BACKGROUND_COLOUR, outline=EDGE_COLOUR
    )
    draw.text((label_x + LABEL_PADDING - left, label_y + LABEL_PADDING - top), text, fill=EDGE_COLOUR, font=font)


def place_label(
    size: tuple[float, float], middle: tuple[float, float], ends: Sequence[tuple[float, float]], radius: float
) -> tuple[float, float]:
    """The top left corner of the label of a gap.

    The label lies between the rulers and below the title, and clear of the line between the ends of the gap. It goes
    next to the ring around `middle` where there is room, and into a corner of that area otherwise.
    """
    width, height = size
    lowest_x = RULER_LEFT_X + LABEL_INSET
    highest_x = IMAGE_SIZE[0] - RULER_END_GAP - LABEL_INSET - width
    lowest_y = RULER_TOP_Y
    highest_y = IMAGE_SIZE[1] - RULER_BOTTOM_HEIGHT - LABEL_PADDING - height
    x, y = middle
    reach = radius + MARK_LEADER_LENGTH
    # First up and to the side that has more room.
    side = 1 if x < IMAGE_SIZE[0] / 2 else -1
    next_to_ring = [
        (x + reach if towards > 0 else x - reach - width, y + reach if down > 0 else y - reach - height)
        for down in (-1, 1)
        for towards in (side, -side)
    ]
    # A straight line cannot cross all four corners, so one of them is always free.
    corners = list(itertools.product((lowest_x, highest_x), (lowest_y, highest_y)))
    places = (
        (min(max(left, lowest_x), highest_x), min(max(top, lowest_y), highest_y))
        for left, top in [*next_to_ring, *corners]
    )
    points = np.linspace(ends[0], ends[1], math.ceil(math.dist(*ends)) + 1)
    return next(
        place
        for place in places
        if not np.any(
            np.all((points > np.subtract(place, MARK_RADIUS)) & (points < np.add(place, size) + MARK_RADIUS), axis=1)
        )
    )


def encode_png(pixels: NDArray[np.uint8]) -> bytes:
    """The pixels as a PNG file."""
    buffer = BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return buffer.getvalue()


def decode_png(content: bytes) -> NDArray[np.uint8]:
    """The RGB pixels of a PNG file."""
    with Image.open(BytesIO(content)) as image:
        return np.asarray(image.convert("RGB"))
