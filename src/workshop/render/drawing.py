"""Draws scenes from fixed views."""

import ctypes
import itertools
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np
import trimesh
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from workshop.error import WorkshopError
from workshop.font import FONT_PATH
from workshop.image import style
from workshop.image.sheet import (
    CONTENT_TOP_Y,
    CONTENT_WIDTH,
    draw_scale_bar,
    draw_title,
    encode_png,
    load_font,
    new_sheet,
    round_step,
)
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

EDGE_FEATURE_ANGLE = 30.0  # In degrees. Edges between faces that turn by more than this are drawn.
AMBIENT_LIGHT = 0.62
# Each light is (position, intensity) in camera coordinates, aimed at the focal point, so that every view is lit alike.
LIGHTS = (((-1.0, 1.0, 1.0), 0.42), ((1.0, 0.3, 1.0), 0.10))
# In diagonals of the framed box. VTK finds the silhouette as seen in perspective from the camera, so a near camera
# draws stray lines at rounded corners.
CAMERA_DISTANCE = 20
# The layout of the drawing of a cut, in pixels. The rulers stay inside the inset.
CUT_IMAGE_SIZE = (1200, 900)  # Width and height.
CUT_INSET = 0.08  # Of the image, on each side along the limiting dimension.
CUT_FONT_SIZE = 20
CUT_TITLE_Y = 16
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

    @property
    def is_flat(self) -> bool:
        return np.count_nonzero(self.direction) == 1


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
    panels: dict[str, Image.Image]
    """The renders of the model without title or note, by view, framed to the scene's own bounds."""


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
    """How a view in parallel projection maps millimetres to an image."""

    centre: NDArray[np.float64]
    """The point of the model in the middle of the image."""
    forward: NDArray[np.float64]
    """The unit vectors into the image, to its right and to its top."""
    right: NDArray[np.float64]
    up: NDArray[np.float64]
    size: tuple[int, int]
    """The width and height of the image in pixels."""
    pixels_per_mm: float

    def pixel(self, point: NDArray[np.float64]) -> tuple[float, float]:
        """The place of a point of the model in the image, from the top left corner."""
        offset = (point - self.centre) * self.pixels_per_mm
        return float(self.size[0] / 2 + offset @ self.right), float(self.size[1] / 2 - offset @ self.up)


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


def frame_view(view: View, bounds: Bounds, size: tuple[int, int], inset: tuple[float, float]) -> Framing:
    """The framing that looks at the centre of the box, so that the box fills the image up to the inset.

    `size` is the width and height of the image. `inset` is what stays free on the left and right, and at the top and
    bottom. Both are in pixels.
    """
    centre = bounds.mean(axis=0)
    forward = -np.array(view.direction, dtype=float)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, view.up)
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    corners = trimesh.bounds.corners(bounds) - centre
    half_width = np.abs(corners @ right).max()
    half_height = np.abs(corners @ up).max()
    mm_per_pixel = max(2 * half_width / (size[0] - 2 * inset[0]), 2 * half_height / (size[1] - 2 * inset[1]))
    return Framing(centre, forward, right, up, size, float(1 / mm_per_pixel))


def frame_panel(
    view: View,
    bounds: Bounds,
    width: int = CONTENT_WIDTH,
    max_height: int = style.MAX_PANEL_HEIGHT,
) -> Framing:
    """The framing of a panel, which has this width and is as tall as the box needs.

    The width is that of the content of a sheet unless given. The height stays within MIN_PANEL_HEIGHT and
    `max_height`. A box that would be taller is scaled down to fit.
    """
    inset = (style.PANEL_INSET, style.PANEL_INSET)
    framing = frame_view(view, bounds, (width, max_height), inset)
    return replace(framing, size=(width, panel_height(framing, bounds)))


def panel_height(framing: Framing, bounds: Bounds) -> int:
    """The height of a panel that holds the box at the scale of the framing, at least MIN_PANEL_HEIGHT."""
    rows = [framing.pixel(corner)[1] for corner in trimesh.bounds.corners(bounds)]
    return max(style.MIN_PANEL_HEIGHT, round(max(rows) - min(rows)) + 2 * style.PANEL_INSET)


def frame_camera(camera: pv.Camera, framing: Framing, bounds: Bounds) -> None:
    """Looks at the box in parallel projection, as the framing gives it."""
    camera.parallel_projection = True
    camera.focal_point = tuple(framing.centre)
    distance = CAMERA_DISTANCE * max(np.linalg.norm(bounds[1] - bounds[0]), 1.0)
    camera.position = tuple(framing.centre - framing.forward * distance)
    camera.up = tuple(framing.up)
    camera.parallel_scale = framing.size[1] / (2 * framing.pixels_per_mm)


def render_framings(scene: Scene, framings: Sequence[Framing], bounds: Bounds) -> list[Image.Image]:
    """The scene as each framing of the box shows it, in the order of the framings."""
    prepare_renderer()
    line_width = style.LINE_WIDTH * style.SUPERSAMPLING
    plotter = pv.Plotter(off_screen=True, lighting="none")
    try:
        # The image is reduced from a larger window, which smooths the edges.
        plotter.disable_anti_aliasing()
        plotter.background_color = pv.Color(style.PAPER)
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
                plotter.add_mesh(edges, color=style.INK, line_width=line_width, lighting=False)
            plotter.add_silhouette(surface, color=style.INK, line_width=line_width, feature_angle=None)
        images = []
        for framing in framings:
            plotter.window_size = [length * style.SUPERSAMPLING for length in framing.size]
            frame_camera(plotter.camera, framing, bounds)
            plotter.reset_camera_clipping_range()
            # Without this render, the screenshot of every framing after the first comes out wrong.
            plotter.render()
            pixels = np.asarray(plotter.screenshot(return_img=True), dtype=np.uint8)
            images.append(Image.fromarray(pixels).reduce(style.SUPERSAMPLING))
        return images
    finally:
        plotter.close()


def render_scene(scene: Scene, views: Sequence[str], bounds: Bounds) -> dict[str, Image.Image]:
    """The panels by view, framed to `bounds`."""
    framings = [frame_panel(VIEWS[name], bounds) for name in views]
    return dict(zip(views, render_framings(scene, framings, bounds), strict=True))


def format_size(bounds: Bounds) -> str:
    """The width, length and height of the box in mm, as the note of a sheet gives them."""
    size = " \N{MULTIPLICATION SIGN} ".join(f"{extent:.1f}" for extent in bounds[1] - bounds[0])
    return f"{size} mm"


def draw_view_sheet(part: str, view_name: str, rendered: RenderedScene, *, is_added: bool) -> bytes:
    """The render of one view of a part or the assembly as a PNG file.

    The title names the part and the view, and says when the part is added. The note gives the bounding size. A flat
    view has a scale bar.
    """
    panel = rendered.panels[view_name]
    bounds = rendered.scene.bounds
    image = new_sheet(panel.height)
    image.paste(panel, (style.MARGIN, CONTENT_TOP_Y))
    draw = ImageDraw.Draw(image)
    title = f"{part} · {view_name}"
    if is_added:
        title += " · added"
    draw_title(draw, title, format_size(bounds))
    view = VIEWS[view_name]
    if view.is_flat:
        draw_scale_bar(draw, frame_panel(view, bounds).pixels_per_mm)
    return encode_png(image)


def render_cut(cut: CutDrawing) -> bytes:
    """A flat drawing to scale of a cut as a PNG file.

    It has rulers in the coordinates of the model and a mark at the gap. The title gives the overall extents of the
    faces in the two axes of the drawing: width for x, length for y and height for z.
    """
    inset = (CUT_IMAGE_SIZE[0] * CUT_INSET, CUT_IMAGE_SIZE[1] * CUT_INSET)
    framing = frame_view(VIEWS[cut.view_name], cut.bounds, CUT_IMAGE_SIZE, inset)
    bodies = []
    for layer, body in enumerate([*cut.scene.bodies, *cut.shared]):
        mesh = body.mesh.copy()
        mesh.apply_translation(-framing.forward * DEPTH_STEP * layer)
        bodies.append(replace(body, mesh=mesh))

    [image] = render_framings(Scene(bodies), [framing], cut.bounds)
    draw = ImageDraw.Draw(image)
    font = load_font(FONT_PATH, CUT_FONT_SIZE)
    draw_rulers(draw, framing, font, cut.drawing_axes)
    extents = cut.scene.bounds[1] - cut.scene.bounds[0]
    sizes = ", ".join(f"{EXTENT_NAMES[axis]} {extents[axis]:.2f} mm" for axis in cut.drawing_axes)
    draw.text(
        (RULER_LEFT_X, CUT_TITLE_Y),
        f"{cut.title}: {sizes}",
        fill=style.INK,
        font=font,
    )
    if cut.gap is not None:
        draw_gap_mark(draw, framing, font, cut.gap)
    return encode_png(image)


def draw_rulers(
    draw: ImageDraw.ImageDraw, framing: Framing, font: ImageFont.FreeTypeFont, drawing_axes: tuple[int, int]
) -> None:
    """Draws rulers in mm along the left and bottom edges of the image."""
    image_width, image_height = CUT_IMAGE_SIZE
    ruler_y = image_height - RULER_BOTTOM_HEIGHT
    draw.line([(RULER_LEFT_X, ruler_y), (image_width - RULER_END_GAP, ruler_y)], fill=style.INK)
    draw.line([(RULER_LEFT_X, RULER_TOP_Y), (RULER_LEFT_X, ruler_y)], fill=style.INK)
    step = round_step(MIN_TICK_SPACING / framing.pixels_per_mm)
    decimals = max(0, -math.floor(math.log10(step)))

    centre = float(framing.centre @ framing.right)
    for value in tick_values(
        centre + (RULER_LEFT_X - image_width / 2) / framing.pixels_per_mm,
        centre + (image_width / 2 - RULER_END_GAP) / framing.pixels_per_mm,
        step,
    ):
        x, _ = framing.pixel(framing.right * value)
        draw.line([(x, ruler_y), (x, ruler_y + TICK_LENGTH)], fill=style.INK)
        draw.text((x, ruler_y + TICK_LENGTH + 2), f"{value:.{decimals}f}", fill=style.INK, font=font, anchor="ma")

    centre = float(framing.centre @ framing.up)
    for value in tick_values(
        centre + (image_height / 2 - ruler_y) / framing.pixels_per_mm,
        centre + (image_height / 2 - RULER_TOP_Y) / framing.pixels_per_mm,
        step,
    ):
        _, y = framing.pixel(framing.up * value)
        draw.line([(RULER_LEFT_X - TICK_LENGTH, y), (RULER_LEFT_X, y)], fill=style.INK)
        draw.text((RULER_LEFT_X - TICK_LENGTH - 2, y), f"{value:.{decimals}f}", fill=style.INK, font=font, anchor="rm")

    right_name, up_name = (AXES[axis] for axis in drawing_axes)
    draw.text((image_width - RULER_END_GAP, ruler_y - 4), right_name, fill=style.INK, font=font, anchor="rd")
    draw.text((RULER_LEFT_X + 6, RULER_TOP_Y), up_name, fill=style.INK, font=font, anchor="la")


def tick_values(lowest: float, highest: float, step: float) -> list[float]:
    """The multiples of the step from `lowest` to `highest`."""
    return [index * step for index in range(math.ceil(lowest / step), math.floor(highest / step) + 1)]


def draw_gap_mark(draw: ImageDraw.ImageDraw, framing: Framing, font: ImageFont.FreeTypeFont, gap: "Gap") -> None:
    """Draws the line between the two points of the gap, a ring around it, and the distance."""
    ends = [framing.pixel(np.array(point)) for point in (gap.first_point, gap.second_point)]
    x, y = (ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2
    draw.line(ends, fill=style.INK, width=2)
    radius = max(MARK_RADIUS, math.dist(*ends) / 2 + 4)
    draw.ellipse([x - radius, y - radius, x + radius, y + radius], outline=style.INK, width=2)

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
        [(x + (nearest_x - x) * start, y + (nearest_y - y) * start), (nearest_x, nearest_y)], fill=style.INK, width=1
    )
    draw.rectangle([label_x, label_y, label_x + size[0], label_y + size[1]], fill=style.PAPER, outline=style.INK)
    draw.text((label_x + LABEL_PADDING - left, label_y + LABEL_PADDING - top), text, fill=style.INK, font=font)


def place_label(
    size: tuple[float, float], middle: tuple[float, float], ends: Sequence[tuple[float, float]], radius: float
) -> tuple[float, float]:
    """The top left corner of the label of a gap.

    The label lies between the rulers and below the title, and clear of the line between the ends of the gap. It goes
    next to the ring around `middle` where there is room, and into a corner of that area otherwise.
    """
    width, height = size
    lowest_x = RULER_LEFT_X + LABEL_INSET
    highest_x = CUT_IMAGE_SIZE[0] - RULER_END_GAP - LABEL_INSET - width
    lowest_y = RULER_TOP_Y
    highest_y = CUT_IMAGE_SIZE[1] - RULER_BOTTOM_HEIGHT - LABEL_PADDING - height
    x, y = middle
    reach = radius + MARK_LEADER_LENGTH
    # First up and to the side that has more room.
    side = 1 if x < CUT_IMAGE_SIZE[0] / 2 else -1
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
