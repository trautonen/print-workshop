"""Renders parts and assemblies from fixed views, so that renders of every project look alike.

Every scene comes from STEP files, also for the working tree, because a round trip through STEP changes the order of the
vertices. Two STEP files of the same bodies can still render to slightly different pixels. Scenes are therefore compared
by their bodies first, and by their renders only when the bodies differ.
"""

import ctypes
import functools
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from io import BytesIO
from pathlib import Path

import numpy as np
import trimesh
from build123d import import_step
from build123d.topology import Shape
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from workshop.build import build_model, output_folder
from workshop.errors import FIX_CAUSE_ADVICE, WorkshopError
from workshop.export import part_shapes, write_assembly, write_step
from workshop.fonts import FONT_PATH
from workshop.joint_checks import MAX_SHARED_VOLUME, shared_volume
from workshop.meshes import mesh_shape
from workshop.model import ASSEMBLY_NAME, Model
from workshop.printers import LOCAL_SETTINGS_FILE, PRINTERS_FOLDER, printer_for, printer_names
from workshop.projects import SETTINGS_FILE, Project

try:
    # The render extra is optional, so a plain `uv sync` has no pyvista to resolve. The handler below reports it.
    import pyvista as pv  # pyright: ignore[reportMissingImports]
except ModuleNotFoundError as error:
    raise WorkshopError(
        "packages pyvista and vtk: they are missing. Run uv sync --extra render to install them"
    ) from error

RENDERS_FOLDER = "renders"
INDEX_FILE = "renders.json"
IMAGE_SIZE = (1200, 900)  # Width and height in pixels.
BACKGROUND_COLOUR = "#ffffff"
MARGIN = 0.08  # Of the image, on each side along the limiting dimension.
BODY_COLOUR = "#d4d4d0"
INLAY_COLOURS = ("#1f5fa8", "#c0392b", "#2e8b57")
HARDWARE_COLOUR = "#7d8590"
EDGE_COLOUR = "#2b2b2b"
EDGE_FEATURE_ANGLE = 30.0  # In degrees. Edges between faces that turn by more than this are drawn.
EDGE_LINE_WIDTH = 1.5  # In pixels.
AMBIENT_LIGHT = 0.35
# Each light is (position, intensity) in camera coordinates, aimed at the focal point, so that every view is lit alike.
LIGHTS = (((-1.0, 1.0, 1.0), 0.75), ((1.0, 0.3, 1.0), 0.3))


@dataclass(frozen=True)
class View:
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

COMPARISON_SCALE = 0.5  # Of the renders in a comparison image.
COMPARISON_FONT_SIZE = 28  # In pixels.
COMPARISON_VIEW_NAME_WIDTH = 170  # In pixels.
COMPARISON_HEADER_HEIGHT = 50  # In pixels.
COMPARISON_COLUMNS = ("base", "head", "changed")
COMPARISON_FADE = 0.35  # How much of the head's colour stays in the third column.
COMPARISON_THRESHOLD = 8  # Per colour channel, out of 255, for a pixel to count as changed.
COMPARISON_MARK_COLOUR = (255, 0, 255)

MATCH_TOLERANCE = 0.0001  # In mm. Covers the rounding of one body in two STEP files and their meshes.
MAX_UNSHARED_VOLUME = 0.01  # In mm3. Covers rounding in the CAD kernel.

EGL_MESSAGE = (
    "system library EGL: it is missing, and rendering needs it. "
    "Install the system packages libegl1 and libegl-mesa0 "
    "(on Debian and Ubuntu: sudo apt-get install libegl1 libegl-mesa0)"
)

type Bounds = NDArray[np.float64]
"""Two rows, the lowest and the highest corner of a box."""
type PartPair = tuple[str, str]
"""The names of two parts that share volume."""
type Run = tuple[Project, Path | None]
"""A project with its config file, or with None when it runs without one."""
type ShapePredicate = Callable[[Shape, Shape], bool]
"""A function that tells whether a claim about two shapes holds, such as `fill_same_space`."""


@dataclass(frozen=True)
class Body:
    shape: Shape
    """The CAD shape. In the assembly, a body of a part has the shape from the part's own file, so that a comparison
    recognises a pair of bodies that it has already checked. The mesh is from the assembly file."""
    mesh: trimesh.Trimesh
    colour: str


@dataclass(frozen=True)
class Scene:
    """What one image group shows: a part with its inlays, or the assembly."""

    bodies: list[Body]

    @property
    def bounds(self) -> Bounds:
        return enclosing_bounds([body.mesh.bounds for body in self.bodies])


@dataclass(frozen=True)
class Scenes:
    parts: dict[str, Scene]
    assembly: Scene | None

    def overlaps(self) -> list[PartPair]:
        """The pairs of different parts that share volume."""
        pairs = []
        for (first, scene), (second, other) in itertools.combinations(self.parts.items(), 2):
            if (
                boxes_overlap(scene.bounds, other.bounds)
                and sum(
                    shared_volume(body.shape, other_body.shape)
                    for body in scene.bodies
                    for other_body in other.bodies
                    if boxes_overlap(body.mesh.bounds, other_body.mesh.bounds)
                )
                > MAX_SHARED_VOLUME
            ):
                pairs.append((first, second))
        return pairs

    def shown(self, *, is_assembly_shown: bool) -> dict[str, Scene]:
        scenes = dict(self.parts)
        if is_assembly_shown and self.assembly is not None:
            scenes[ASSEMBLY_NAME] = self.assembly
        return scenes


class Status(StrEnum):
    UNCHANGED = "unchanged"
    CHANGED = "changed"
    ADDED = "added"
    REMOVED = "removed"


@dataclass(frozen=True)
class Comparison:
    part: str
    status: Status
    image: str | None
    """The file name of the comparison image, for a part or the assembly that changed or was added."""


@dataclass(frozen=True)
class RunRenders:
    images: dict[str, bytes]
    """PNG files by name."""
    comparisons: list[Comparison]
    overlaps: list[PartPair]
    """The pairs of parts that share volume. The assembly is not rendered then."""
    base_overlaps: list[PartPair]
    """The pairs of parts of the base that share volume. The assembly of the base is not compared then."""


@dataclass(frozen=True)
class RunReport:
    project: Project
    config_file: Path | None
    files: list[Path]
    renders: RunRenders
    empty_base_reason: str | None
    """Why the comparison treats the base as empty and what to change, or None when it does not."""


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


def boxes_overlap(first: Bounds, second: Bounds) -> bool:
    return bool(np.all(first[0] < second[1]) and np.all(second[0] < first[1]))


def enclosing_bounds(boxes: Sequence[Bounds]) -> Bounds:
    """The smallest box that encloses all the boxes."""
    corners = np.array(boxes, dtype=np.float64)
    return np.vstack([corners[:, 0].min(axis=0), corners[:, 1].max(axis=0)])


def load_scenes(folder: Path) -> Scenes:
    """The scenes in the STEP files in the folder. Parts are shown as modelled, not as printed."""
    parts: dict[str, Scene] = {}
    for file in sorted(folder.glob("*.step")):
        if file.stem != ASSEMBLY_NAME:
            parts[file.stem] = Scene(part_bodies(import_children(file)))
    assembly_file = folder / f"{ASSEMBLY_NAME}.step"
    if not assembly_file.is_file():
        return Scenes(parts, None)
    # The assembly lists each part followed by its inlays, then the hardware. Parts are recognised by their geometry,
    # because the labels are unreliable in files where bodies share one shape: all of them have the same label there.
    unmatched = dict(parts)
    remaining = [Body(shape, mesh_shape(shape), HARDWARE_COLOUR) for shape in import_children(assembly_file)]
    bodies: list[Body] = []
    while remaining:
        name = leading_part(remaining, unmatched)
        if name is None:
            bodies.append(remaining.pop(0))
        else:
            for part_body in unmatched.pop(name).bodies:
                bodies.append(replace(remaining.pop(0), shape=part_body.shape, colour=part_body.colour))
    return Scenes(parts, Scene(bodies))


def leading_part(bodies: Sequence[Body], parts: dict[str, Scene]) -> str | None:
    """The name of the part whose bodies come first, or None when they are not the bodies of any part."""
    names = [name for name, part in parts.items() if leading_bodies_have_equal_measures(bodies, part)]
    if len(names) > 1:
        # Interlocking parts can agree in every measure. The shared volume of one detailed body can take seconds, so a
        # single match is taken without it.
        return next((name for name in names if leading_bodies_fill_same_space(bodies, parts[name])), None)
    return names[0] if names else None


def leading_bodies_have_equal_measures(bodies: Sequence[Body], part: Scene) -> bool:
    """Whether the first bodies have the same measures as the bodies of the part, one by one."""
    return len(bodies) >= len(part.bodies) and all(
        have_equal_measures(body.mesh, part_body.mesh) for body, part_body in zip(bodies, part.bodies, strict=False)
    )


def leading_bodies_fill_same_space(bodies: Sequence[Body], part: Scene) -> bool:
    """Whether the first bodies fill the same space as the bodies of the part, one by one."""
    return all(
        fill_same_space(body.shape, part_body.shape) for body, part_body in zip(bodies, part.bodies, strict=False)
    )


def have_equal_measures(first: trimesh.Trimesh, second: trimesh.Trimesh) -> bool:
    """Whether the bounds, the volume and the centre of mass of two meshes agree within the tolerance."""
    return bool(
        np.allclose(first.bounds, second.bounds, rtol=0, atol=MATCH_TOLERANCE)
        and np.allclose(first.center_mass, second.center_mass, rtol=0, atol=MATCH_TOLERANCE)
        # A surface that moves by the tolerance changes the volume by the tolerance times its area.
        and abs(first.volume - second.volume) <= MATCH_TOLERANCE * first.area
    )


def have_equal_vertices(first: trimesh.Trimesh, second: trimesh.Trimesh) -> bool:
    """Whether every vertex of each mesh has a counterpart in the other within the tolerance."""
    return all(
        bool(np.all(mesh.kdtree.query(other.vertices)[0] <= MATCH_TOLERANCE))
        for mesh, other in ((first, second), (second, first))
    )


def fill_same_space(first: Shape, second: Shape) -> bool:
    """Whether two shapes fill the same space, so that neither has volume outside the other."""
    volume = max(sum(solid.volume for solid in shape.solids()) for shape in (first, second))
    return volume - shared_volume(first, second) <= MAX_UNSHARED_VOLUME


def have_equal_bodies(first: Scene, second: Scene, cached_fill_same_space: ShapePredicate) -> bool:
    """Whether two scenes have the same bodies with the same colours.

    Two bodies are the same when their measures and vertices agree and they fill the same space. Each body of one scene
    needs its own counterpart in the other. Triangles are not compared, because two STEP files can split the same face
    into different ones.
    """
    if len(first.bodies) != len(second.bodies):
        return False
    candidates: list[list[int]] = []
    for body in first.bodies:
        matching = [
            index
            for index, other in enumerate(second.bodies)
            if body.colour == other.colour
            and have_equal_measures(body.mesh, other.mesh)
            and have_equal_vertices(body.mesh, other.mesh)
        ]
        if not matching:
            return False
        candidates.append(matching)
    # The shared volume of one detailed body can take seconds, so it is left until every other check has passed.
    unpaired = set(range(len(second.bodies)))
    for body, matching in zip(first.bodies, candidates, strict=True):
        counterpart = next(
            (
                index
                for index in matching
                if index in unpaired and cached_fill_same_space(body.shape, second.bodies[index].shape)
            ),
            None,
        )
        if counterpart is None:
            return False
        unpaired.remove(counterpart)
    return True


def import_children(file: Path) -> list[Shape]:
    children = list(import_step(file).children)
    if not children:
        raise WorkshopError(
            f"STEP file {file.name}: it holds no shapes. Check the shapes that the project's build function returns"
        )
    return children


def part_bodies(shapes: Sequence[Shape]) -> list[Body]:
    """The body of a part, then its inlays in order."""
    colours = [BODY_COLOUR, *(INLAY_COLOURS[index % len(INLAY_COLOURS)] for index in range(len(shapes) - 1))]
    return [Body(shape, mesh_shape(shape), colour) for shape, colour in zip(shapes, colours, strict=True)]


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
    buffer = BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return buffer.getvalue()


def decode_png(content: bytes) -> NDArray[np.uint8]:
    with Image.open(BytesIO(content)) as image:
        return np.asarray(image.convert("RGB"))


def write_renders(folder: Path, images: dict[str, bytes]) -> list[Path]:
    """Writes the files by name and an index with their hashes. Touches no other file in the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for name, content in sorted(images.items()):
        path = folder / name
        path.write_bytes(content)
        files.append(path)
    index = folder / INDEX_FILE
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in sorted(images.items())}
    index.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    return [*files, index]


def render_run(head_folder: Path, views: Sequence[str], base_folder: Path | None = None) -> RunRenders:
    """The renders of the STEP files in `head_folder`, and with `base_folder` their comparison with the files there."""
    head = load_scenes(head_folder)
    base = None if base_folder is None else load_scenes(base_folder)
    overlaps = head.overlaps()
    base_overlaps = [] if base is None else base.overlaps()
    head_scenes = head.shown(is_assembly_shown=not overlaps)
    head_renders = {name: render_scene(scene, views, scene.bounds) for name, scene in head_scenes.items()}
    images = {
        f"{name}.{view}.png": content for name, renders in head_renders.items() for view, content in renders.items()
    }
    comparisons = []
    if base is not None:
        base_scenes = base.shown(is_assembly_shown=not overlaps and not base_overlaps)
        # The assembly repeats the bodies of the parts. A cache on the function itself would keep the shapes of every
        # run in memory.
        cached_fill_same_space = functools.cache(fill_same_space)
        for name in sorted(head_scenes.keys() | base_scenes.keys()):
            comparison, image = compare_scene(
                name,
                base_scenes.get(name),
                head_scenes.get(name),
                views,
                head_renders.get(name),
                cached_fill_same_space,
            )
            comparisons.append(comparison)
            if image is not None:
                images[image[0]] = image[1]
    return RunRenders(images, comparisons, overlaps, base_overlaps)


def compare_scene(
    name: str,
    base: Scene | None,
    head: Scene | None,
    views: Sequence[str],
    head_renders: dict[str, bytes] | None,
    cached_fill_same_space: ShapePredicate,
) -> tuple[Comparison, tuple[str, bytes] | None]:
    """The comparison of one scene, with the file name and content of its image when there is a difference to show."""
    if head is None or head_renders is None:
        return Comparison(name, Status.REMOVED, None), None
    file_name = f"{name}.compare.png"
    if base is None:
        rows = [(view, None, head_renders[view]) for view in views]
        return Comparison(name, Status.ADDED, file_name), (file_name, draw_comparison_image(rows))
    # Different triangles of the same face change a few pixels, so equal bodies are not left to the renders.
    if have_equal_bodies(base, head, cached_fill_same_space):
        return Comparison(name, Status.UNCHANGED, None), None
    # Both sides get the same frame, so that a part that only got shorter shows the change.
    bounds = enclosing_bounds([base.bounds, head.bounds])
    base_renders = render_scene(base, views, bounds)
    framed_head = head_renders if np.array_equal(bounds, head.bounds) else render_scene(head, views, bounds)
    if all(base_renders[view] == framed_head[view] for view in views):
        return Comparison(name, Status.UNCHANGED, None), None
    rows = [(view, base_renders[view], framed_head[view]) for view in views]
    return Comparison(name, Status.CHANGED, file_name), (file_name, draw_comparison_image(rows))


def draw_comparison_image(rows: Sequence[tuple[str, bytes | None, bytes]]) -> bytes:
    """The comparison image as a PNG file, with one row per view: the base, the head, and the changed pixels."""
    cell_width = round(IMAGE_SIZE[0] * COMPARISON_SCALE)
    cell_height = round(IMAGE_SIZE[1] * COMPARISON_SCALE)
    width = COMPARISON_VIEW_NAME_WIDTH + len(COMPARISON_COLUMNS) * cell_width
    comparison_image = Image.new("RGB", (width, COMPARISON_HEADER_HEIGHT + len(rows) * cell_height), BACKGROUND_COLOUR)
    draw = ImageDraw.Draw(comparison_image)
    font = ImageFont.truetype(str(FONT_PATH), COMPARISON_FONT_SIZE)
    for column, title in enumerate(COMPARISON_COLUMNS):
        draw.text((COMPARISON_VIEW_NAME_WIDTH + column * cell_width + 10, 8), title, fill="black", font=font)
    for row, (view, base_content, head_content) in enumerate(rows):
        head_pixels = decode_png(head_content)
        base_pixels = np.full_like(head_pixels, 255) if base_content is None else decode_png(base_content)
        top = COMPARISON_HEADER_HEIGHT + row * cell_height
        draw.text((10, top + 8), view, fill="black", font=font)
        for column, pixels in enumerate((base_pixels, head_pixels, changed_pixels(base_pixels, head_pixels))):
            cell = Image.fromarray(pixels).resize((cell_width, cell_height), Image.Resampling.LANCZOS)
            comparison_image.paste(cell, (COMPARISON_VIEW_NAME_WIDTH + column * cell_width, top))
    return encode_png(np.asarray(comparison_image, dtype=np.uint8))


def changed_pixels(base: NDArray[np.uint8], head: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """The head faded towards white, with the pixels that differ from the base in magenta."""
    changed = (np.abs(base.astype(int) - head.astype(int)) > COMPARISON_THRESHOLD).any(axis=2)
    faded = (255 - (255 - head.astype(float)) * COMPARISON_FADE).astype(np.uint8)
    faded[changed] = COMPARISON_MARK_COLOUR
    return faded


def markdown_table(comparisons: Sequence[Comparison], views: Sequence[str]) -> str:
    """The table for the Renders section of a pull request. It names the views that the statuses cover."""
    lines = [f"| Part | Status in {', '.join(views)} | Comparison |", "| --- | --- | --- |"]
    lines += [f"| {item.part} | {item.status} | {item.image or '-'} |" for item in comparisons]
    return "\n".join(lines)


def write_head_steps(
    repository: Path, project: Project, config_file: Path | None, folder: Path, printer_name: str | None
) -> None:
    """Builds the working tree's model and writes the STEP files that renders and base builds are compared on."""
    model = build_model(project, config_file, printer_for(repository, project.folder, printer_name))
    write_model_steps(model, folder)


def write_model_steps(model: Model, folder: Path) -> None:
    """Writes one STEP file per part and then the assembly into an existing folder."""
    for part in model.parts:
        write_step(part_shapes(part), part.name, folder / f"{part.name}.step")
    write_assembly(model, folder)


def run_git(repository: Path, *arguments: str, advice: str) -> str:
    """Runs git in the repository and returns its standard output.

    The error for a failure gives the `advice`, followed by what git wrote to its standard error.
    """
    try:
        process = subprocess.run(
            ["git", "-C", str(repository), *arguments], capture_output=True, text=True, check=False
        )
    except FileNotFoundError as error:
        raise WorkshopError("command git: it is not installed. Install git") from error
    if process.returncode:
        raise WorkshopError(f"command git {arguments[0]}: it failed. {advice}:\n{process.stderr.strip()}")
    return process.stdout.strip()


@contextmanager
def base_checkout(repository: Path, ref: str) -> Iterator[Path]:
    """Checks out the commit that `ref` names in a temporary worktree, and removes the worktree afterwards."""
    # This fails outside a git repository, where the next command would blame the ref.
    run_git(repository, "rev-parse", "--show-toplevel", advice="Run the comparison in a git clone of the repository")
    commit = run_git(
        repository,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{ref}^{{commit}}",
        advice="Check that the ref given to --against exists",
    )
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "base"
        run_git(
            repository,
            "worktree",
            "add",
            "--detach",
            str(folder),
            commit,
            advice=FIX_CAUSE_ADVICE,
        )
        try:
            yield folder
        finally:
            # The build leaves an untracked .venv and build/ behind, so removing it needs --force.
            subprocess.run(
                ["git", "-C", str(repository), "worktree", "remove", "--force", str(folder)],
                capture_output=True,
                check=False,
            )


def base_environment() -> dict[str, str]:
    """The environment for commands in the base checkout, which must use its own environment, not the working tree's."""
    return {key: value for key, value in os.environ.items() if key not in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")}


def run_uv(
    base: Path, *arguments: str, extra_environment: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Runs uv in the base checkout and returns the finished process, whatever its exit code.

    The process gets the environment for commands in the base checkout, with `extra_environment` added to it.
    """
    environment = base_environment() | (extra_environment or {})
    try:
        return subprocess.run(
            ["uv", *arguments], cwd=base, env=environment, capture_output=True, text=True, check=False
        )
    except FileNotFoundError as error:
        raise WorkshopError("command uv: it is not installed. Install it from docs.astral.sh/uv") from error


def base_takes_printer(base: Path) -> bool:
    """Whether the `build` command of the base checkout has the `--printer` option, which refs from before it lack."""
    # A forced colour setting puts escape codes inside the option names, except on a dumb terminal.
    process = run_uv(base, "run", "--no-dev", "workshop", "build", "--help", extra_environment={"TERM": "dumb"})
    return process.returncode == 0 and "--printer" in process.stdout


def readable_base_settings(settings_file: Path) -> dict[str, object] | None:
    """The settings of a project in the base, or None when the file cannot be parsed or has no readable name.

    Only the base's own build can judge the settings, so they are not validated here.
    """
    try:
        settings = tomllib.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return settings if isinstance(settings.get("name"), str) else None


def config_file_for_base(repository: Path, base: Path, config_file: Path) -> Path:
    """The place in the base of a config file of the repository. A file from outside the repository is used as it is."""
    config_file = config_file.resolve()
    return base / config_file.relative_to(repository) if config_file.is_relative_to(repository) else config_file


def empty_base_reason(repository: Path, base: Path, project: Project, config_file: Path | None, ref: str) -> str | None:
    """Why the base has nothing to compare the project with and what to change, or None when no such reason is found."""
    project_folder = project.folder.relative_to(repository)
    settings_file = base / project_folder / SETTINGS_FILE
    if not settings_file.is_file():
        return (
            f"there is no project in {project_folder} at {ref}, so every part is reported as added. "
            "Compare with a ref that has the project"
        )
    settings = readable_base_settings(settings_file)
    if settings is not None and settings["name"] != project.settings.name:
        return (
            f"its name at {ref} is {settings['name']}, so every part is reported as added. "
            "Restore that name to compare the geometry"
        )
    # Refs before the key was renamed to `config` name it `parameters`.
    config_entry = None if settings is None else settings.get("config", settings.get("parameters"))
    if config_file is not None:
        if settings is not None and config_entry is None:
            return (
                f"it takes no config file at {ref} and takes one in the working tree, "
                "so every part is reported as added. Compare with a ref where the project takes a config file"
            )
        base_config_file = config_file_for_base(repository, base, config_file)
        if not base_config_file.is_file():
            return (
                f"the config file {base_config_file.relative_to(base)} does not exist at {ref}, "
                "so every part is reported as added. Compare with a ref that has the file, "
                "or pass a copy of the file from outside the repository to --config"
            )
    elif isinstance(config_entry, str):
        return (
            f"it takes a config file at {ref} and none in the working tree, so every part is reported as added. "
            "Compare with a ref where the project takes no config file"
        )
    return None


def build_base(
    repository: Path,
    base: Path,
    project: Project,
    config_file: Path | None,
    ref: str,
    base_printer_name: str | None = None,
) -> Path:
    """Builds the project in the base checkout with the base's own code and returns its output folder.

    Copies the local settings into the base, and the printers of the working tree that the base lacks. Passes
    `base_printer_name` to the build when it is given.
    """
    project_folder = project.folder.relative_to(repository)
    arguments = ["run", "--no-dev", "workshop", "build", project.settings.name]
    base_config_file = None if config_file is None else config_file_for_base(repository, base, config_file)
    if base_config_file is not None:
        arguments += ["--config", str(base_config_file)]
    if base_printer_name is not None:
        arguments += ["--printer", base_printer_name]
    for relative in (Path(LOCAL_SETTINGS_FILE), project_folder / LOCAL_SETTINGS_FILE):
        if (repository / relative).is_file():
            shutil.copyfile(repository / relative, base / relative)
    base_printers = base / PRINTERS_FOLDER
    base_printers.mkdir(exist_ok=True)
    for name in set(printer_names(repository)) - set(printer_names(base)):
        shutil.copyfile(repository / PRINTERS_FOLDER / f"{name}.toml", base_printers / f"{name}.toml")
    process = run_uv(base, *arguments)
    folder = output_folder(base, project, base_config_file)
    # The build exits with 1 when a check finds a problem, and still writes its files. It writes the assembly last, so
    # a build that crashed earlier has no assembly.
    if not (folder / f"{ASSEMBLY_NAME}.step").is_file():
        is_outside_config_file = base_config_file is not None and not base_config_file.is_relative_to(base)
        # The build starts an error about a config file with the path of the file.
        if is_outside_config_file and str(base_config_file) in process.stderr:
            raise WorkshopError(
                f"config file {base_config_file}: the build of project {project.settings.name} at {ref} does not "
                "accept it. Compare with a newer ref, or use a config file that is in the repository both at that ref "
                f"and in the working tree:\n{process.stderr.strip()}"
            )
        raise WorkshopError(
            f"project {project.settings.name}: the build at {ref} failed. "
            f"Fix the build at that ref or give another ref to --against:\n{process.stderr.strip()}"
        )
    return folder


def render_runs(
    repository: Path,
    runs: Sequence[Run],
    views: Sequence[str],
    ref: str | None,
    printer_name: str | None,
) -> Iterator[RunReport]:
    """Renders each run into the `renders` folder of its output folder, and compares with `ref` when given.

    The `printer_name` overrides the local settings in the working tree. The base build gets it too when its
    `build` command has the option.
    """
    if ref is None:
        yield from render_each(repository, runs, views, None, None, printer_name, None)
        return
    for project, _ in runs:
        if project.is_private:
            raise WorkshopError(
                f"project {project.settings.name}: it is private, and a checkout of {ref} has no private/ folder. "
                "Render it without --against"
            )
    with base_checkout(repository, ref) as base:
        base_printer_name = printer_name if printer_name is not None and base_takes_printer(base) else None
        yield from render_each(repository, runs, views, base, ref, printer_name, base_printer_name)


def render_each(
    repository: Path,
    runs: Sequence[Run],
    views: Sequence[str],
    base: Path | None,
    ref: str | None,
    printer_name: str | None,
    base_printer_name: str | None,
) -> Iterator[RunReport]:
    for project, config_file in runs:
        with tempfile.TemporaryDirectory() as temporary:
            head_folder = Path(temporary) / "head"
            head_folder.mkdir()
            write_head_steps(repository, project, config_file, head_folder, printer_name)
            base_folder = None
            reason = None
            if base is not None and ref is not None:
                reason = empty_base_reason(repository, base, project, config_file, ref)
                if reason is None:
                    base_folder = build_base(repository, base, project, config_file, ref, base_printer_name)
                else:
                    base_folder = Path(temporary) / "empty"
                    base_folder.mkdir()
            renders = render_run(head_folder, views, base_folder)
        files = write_renders(output_folder(repository, project, config_file) / RENDERS_FOLDER, renders.images)
        yield RunReport(project, config_file, files, renders, reason)
