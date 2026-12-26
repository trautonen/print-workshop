"""Draws scenes from fixed views into PNG files."""

import ctypes
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import trimesh
from numpy.typing import NDArray
from PIL import Image

from workshop.error import WorkshopError
from workshop.render.scene import Bounds, Scene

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


def frame_camera(camera: pv.Camera, view: View, bounds: Bounds) -> None:
    """Looks at the centre of the box in parallel projection, so that the box fills the image up to the margin."""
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
    camera.parallel_projection = True
    camera.focal_point = tuple(centre)
    camera.position = tuple(centre - forward * 4 * max(np.linalg.norm(bounds[1] - bounds[0]), 1.0))
    camera.up = tuple(up)
    camera.parallel_scale = max(half_height, half_width / aspect) / (1 - 2 * MARGIN)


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


def encode_png(pixels: NDArray[np.uint8]) -> bytes:
    """The pixels as a PNG file."""
    buffer = BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return buffer.getvalue()


def decode_png(content: bytes) -> NDArray[np.uint8]:
    """The RGB pixels of a PNG file."""
    with Image.open(BytesIO(content)) as image:
        return np.asarray(image.convert("RGB"))
