"""Draws scenes from fixed views."""

import ctypes
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
import trimesh
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from workshop.error import WorkshopError
from workshop.image import style
from workshop.image.sheet import (
    CONTENT_TOP_Y,
    CONTENT_WIDTH,
    draw_scale_bar,
    draw_title,
    encode_png,
    new_sheet,
)
from workshop.render.scene import Bounds, Scene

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


def frame_view(view: View, bounds: Bounds, size: tuple[int, int]) -> Framing:
    """The framing that looks at the centre of the box, so that the box fills the image up to the inset.

    `size` is the width and height of the image in pixels. The inset is style.PANEL_INSET on every side.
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
    mm_per_pixel = max(
        2 * half_width / (size[0] - 2 * style.PANEL_INSET), 2 * half_height / (size[1] - 2 * style.PANEL_INSET)
    )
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
    framing = frame_view(view, bounds, (width, max_height))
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
