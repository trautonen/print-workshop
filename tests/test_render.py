import copy
import math
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from itertools import batched, combinations
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest
from build123d import Box, Cylinder, Polygon, Pos, Rot, Torus, extrude
from build123d.topology import Shape
from conftest import (
    DEMO_SETTINGS,
    PRINTER,
    PRINTER_SIZED_BLOCK,
    SIZED_BLOCK,
    AddDemo,
    FakeGh,
    import_render,
    install_stand_ins,
    write_wide_printer,
)
from typer.testing import CliRunner

from workshop import export
from workshop.build import output_folder
from workshop.cli import app
from workshop.error import WorkshopError
from workshop.model import Hardware, Model, Part
from workshop.printer import Printer, printer_for
from workshop.project import Project, Run, get_project

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    from workshop.render.comparison import Status
    from workshop.render.run import RunRenders

base_module = import_render("base")
comparison_module = import_render("comparison")
drawing_module = import_render("drawing")
match_module = import_render("match")
run_module = import_render("run")
scene_module = import_render("scene")

# CI installs EGL, so a missing one there is an error: the tests run and prepare_renderer stops them with a message.
NO_EGL_REASON = drawing_module.egl_problem()
pytestmark = pytest.mark.skipif(NO_EGL_REASON is not None and not os.environ.get("CI"), reason=str(NO_EGL_REASON))

BLOCK = """\
from build123d import Box, Cylinder, Pos
from workshop.model import Hardware, Model, Part

def build() -> Model:
    block = Part("block", Box(20, 10, 5), inlays={"label": Pos(0, 0, 2.5) * Box(8, 4, 1)})
    return Model(parts=[block], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))])
"""
OVERLAPPING_BLOCKS = """\
from build123d import Box, Pos
from workshop.model import Model, Part

def build() -> Model:
    names = ["first", "second", "third"]
    return Model(parts=[Part(name, Pos(2 * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])
"""
VIEWS = ["iso", "top"]


@pytest.fixture(scope="module", autouse=True)
def load_vtk_modules(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Renders once so that VTK imports its modules before the repository fixture runs.

    VTK imports them on the first render, in C, where the fixture's copy of sys.modules does not apply.
    """
    folder = tmp_path_factory.mktemp("warm_up") / "model"
    write_model(block_model(5), folder)
    run_module.render_run(folder, ["iso"])


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def write_model(model: Model, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    run_module.write_model_steps(model, folder)


def block_model(height: float) -> Model:
    return Model(
        parts=[Part("block", Box(20, 10, height))],
        hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))],
    )


def statuses(renders: "RunRenders") -> "dict[str, Status]":
    return {item.part: item.status for item in renders.comparisons}


def table_rows(text: str) -> list[list[str]]:
    """The cells of each row below the header of the Markdown table in `text`."""
    _header, _separator, *rows = [line.strip("|").split("|") for line in text.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in row] for row in rows]


def table_statuses(text: str) -> dict[str, str]:
    """The status of each part in the Markdown table in `text`."""
    return {part: status for part, status, _ in table_rows(text)}


def table_images(text: str) -> dict[str, str]:
    """The Comparison column of each part in the Markdown table in `text`."""
    return {part: image for part, _, image in table_rows(text)}


def prose_lines(body: str) -> list[str]:
    """The lines of a description that are no heading, table row or image."""
    return [line for line in body.splitlines() if line and not line.startswith(("#", "|", "!["))]


def comparison_columns(image: bytes) -> "list[NDArray[np.uint8]]":
    """The pixels of each column of a comparison image, below the header row."""
    pixels = drawing_module.decode_png(image)[comparison_module.COMPARISON_HEADER_HEIGHT :]
    cell_width = round(drawing_module.IMAGE_SIZE[0] * comparison_module.COMPARISON_SCALE)
    lefts = [
        comparison_module.COMPARISON_VIEW_NAME_WIDTH + index * cell_width
        for index in range(len(comparison_module.COMPARISON_COLUMNS))
    ]
    return [pixels[:, left : left + cell_width] for left in lefts]


def notices(stderr: str) -> list[str]:
    """The lines that a comparison prints to stderr besides the paths of the files it wrote."""
    return [line for line in stderr.splitlines() if not line.startswith("build/")]


def named_blocks(*names: str, distance: float = 20) -> Model:
    """A row of 10 mm cubes with the given part names and `distance` between their centres, by default apart."""
    return Model(parts=[Part(name, Pos(distance * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])


def interlocking_parts() -> list[Part]:
    """The parts `upright`, which has an inlay, and `sideways`, whose bodies have the same measures and vertices."""
    # A square cut along its diagonals. Opposite triangles are one part, so both parts have the same vertices.
    front = extrude(Polygon((-10, -10), (10, -10), (0, 0), align=None), 20)
    front_and_back = front + Rot(0, 0, 180) * front
    upright = Part("upright", front_and_back, inlays={"label": Pos(0, -7, 20.5) * Box(4, 4, 1)}, bodies=2)
    sideways = Part("sideways", Rot(0, 0, 90) * front_and_back, bodies=2)
    return [upright, sideways]


def label_shallow_copy(shape: Shape, label: str) -> Shape:
    """A copy that shares the underlying shape, whose STEP file has the last label on every body with that shape."""
    labelled_shape = copy.copy(shape)
    labelled_shape.label = label
    return labelled_shape


def git(folder: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false"]
    process = subprocess.run(
        ["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True
    )
    return process.stdout.strip()


def worktrees(repository: Path) -> list[str]:
    """The folders of the worktrees that git has on record, starting with the repository itself."""
    lines = git(repository, "worktree", "list", "--porcelain").splitlines()
    return [line.removeprefix("worktree ") for line in lines if line.startswith("worktree ")]


def commit_repository(repository: Path) -> None:
    """Creates a git repository in the folder and commits every file in it."""
    git(repository, "init", "--quiet")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "base")


@dataclass(frozen=True)
class UnsuccessfulBuild:
    """A build that exits with 1."""

    files: Sequence[str] = ()
    """The names of the empty files that it writes before it exits."""
    standard_error: str = "the build failed"


@dataclass
class BuildRecorder:
    """What the stand-in for uv records.

    It records the commands and environments that it is given, and the printers that its builds look up.
    """

    commands: list[list[str]] = field(default_factory=list)
    environments: list[dict[str, str]] = field(default_factory=list)
    """The environment of each command."""
    printers: list[Printer] | None = None
    """The printer of each build. With None, a build looks up no printer."""


def fake_build_process(
    project: Project,
    *,
    model: Model | None = None,
    unsuccessful_build: UnsuccessfulBuild | None = None,
    recorder: BuildRecorder | None = None,
) -> SimpleNamespace:
    """A stand-in for uv that writes files instead of building.

    A build writes the steps of `model` when it is given. They go into the output folder of the config file after
    `--config`, or into the folder without a config when the command names none. The build exits with 0, or as
    `unsuccessful_build` says when it is given. Every command and its environment are appended to `recorder`. When the
    recorder has a list of printers, a build looks up its printer in its working folder, by the name after `--printer`
    or else in the local settings, and appends it to the list. A real base build would sync a uv environment in the
    checkout.
    """
    recorder = recorder or BuildRecorder()

    def run(
        command: Sequence[str], *, cwd: Path, env: dict[str, str], **_: object
    ) -> "subprocess.CompletedProcess[bytes]":
        recorder.commands.append(list(command))
        recorder.environments.append(env)
        if recorder.printers is not None:
            printer_name = command[command.index("--printer") + 1] if "--printer" in command else None
            recorder.printers.append(printer_for(cwd, get_project(cwd, project.settings.name).folder, printer_name))
        config_file = Path(command[command.index("--config") + 1]) if "--config" in command else None
        folder = output_folder(cwd, Run(project, config_file))
        folder.mkdir(parents=True, exist_ok=True)
        if model is not None:
            write_model(model, folder)
        if unsuccessful_build is None:
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
        for name in unsuccessful_build.files:
            (folder / name).write_text("")
        return subprocess.CompletedProcess(command, 1, stdout=b"", stderr=unsuccessful_build.standard_error.encode())

    return SimpleNamespace(run=run)


def copy_demo_to_base(repository: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Project, Path]:
    """Copies the demo project into a new base folder and returns the repository, the project and the base folder."""
    root = repository.resolve()
    project = get_project(root, "demo")
    base = tmp_path_factory.mktemp("base")
    shutil.copytree(project.folder, base / "projects/demo")
    return root, project, base


def use_base_folder(monkeypatch: pytest.MonkeyPatch, base: Path) -> None:
    """Makes the comparison of render_runs use the base folder instead of a checkout."""
    monkeypatch.setattr(run_module, "base_checkout", lambda repository, ref: nullcontext(base))


@pytest.fixture
def demo_with_base(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Project, Path]:
    """The repository, its demo project, and a base folder that holds the same project."""
    add_demo(BLOCK)
    return copy_demo_to_base(repository, tmp_path_factory)


@pytest.fixture
def sized_demo_with_base(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Project, Path]:
    """The repository, its parametric demo project with two examples, and a base folder that holds the same project."""
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/small.toml").write_text("width = 30\n")
    (folder / "examples/large.toml").write_text("width = 40\n")
    return copy_demo_to_base(repository, tmp_path_factory)


def publish_comparison_of_overlapping_blocks(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch, base_model: Model
) -> FakeGh:
    """Compares the demo, built as OVERLAPPING_BLOCKS, with `base_model` and returns gh with the written description.

    The parts overlap on both sides, so there is no assembly whose image would show that a part differs.
    """
    _, project, base = demo_with_base
    (project.folder / "src/demo.py").write_text(OVERLAPPING_BLOCKS)
    gh = FakeGh()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, gh=gh, uv=fake_build_process(project, model=base_model))

    result = run("render", "demo", "--views", "iso", "--against", "main", "--pr")

    assert result.exit_code == 0, result.output
    return gh


def test_rendering_twice_gives_identical_files_and_keeps_other_files(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK)
    renders = repository / "build/demo/renders"
    arguments = ["render", "demo", "--views", ",".join(VIEWS)]

    first = run(*arguments)
    assert first.exit_code == 0, first.output
    renders.joinpath("notes.txt").write_text("kept")
    files = {file.name: file.read_bytes() for file in renders.iterdir()}
    second = run(*arguments)

    assert second.exit_code == 0, second.output
    assert {"block.iso.png", "assembly.top.png", "renders.json"} <= files.keys()
    assert {file.name: file.read_bytes() for file in renders.iterdir()} == files


def test_render_without_views_writes_a_different_image_for_each_default_view(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK)

    result = run("render", "demo")

    assert result.exit_code == 0, result.output
    images = {file.name: file.read_bytes() for file in (repository / "build/demo/renders").glob("block.*.png")}
    assert images.keys() == {f"block.{view}.png" for view in drawing_module.DEFAULT_VIEWS}
    assert len(set(images.values())) == len(images)


def test_rendering_with_a_printer_name_draws_the_model_for_that_printer(repository: Path, add_demo: AddDemo):
    add_demo(PRINTER_SIZED_BLOCK)
    write_wide_printer(repository)
    image = repository / "build/demo/renders/block.top.png"

    local = run("render", "demo", "--views", "top")
    assert local.exit_code == 0, local.output
    local_image = image.read_bytes()
    wide = run("render", "demo", "--views", "top", "--printer", "wide")

    assert wide.exit_code == 0, wide.output
    assert image.read_bytes() != local_image


def test_a_part_without_sharp_edges_is_rendered(tmp_path: Path):
    write_model(Model(parts=[Part("ring", Torus(10, 3))]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.images.keys() == {"ring.iso.png", "assembly.iso.png"}


def test_a_part_with_sharp_edges_is_rendered_with_edge_lines(tmp_path: Path):
    write_model(Model(parts=[Part("block", Box(20, 10, 5))]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    edge_colour = drawing_module.pv.Color(drawing_module.EDGE_COLOUR).int_rgb
    assert (drawing_module.decode_png(renders.images["block.iso.png"]) == edge_colour).all(axis=2).any()


def test_comparison_reports_changed_geometry_and_leaves_the_same_model_unchanged(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "taller")
    write_model(block_model(5), tmp_path / "same")

    taller = run_module.render_run(tmp_path / "taller", VIEWS, tmp_path / "base")
    same = run_module.render_run(tmp_path / "same", VIEWS, tmp_path / "base")

    assert statuses(taller) == {"block": comparison_module.Status.CHANGED, "assembly": comparison_module.Status.CHANGED}
    assert all(item.image in taller.images for item in taller.comparisons)
    assert statuses(same) == {
        "block": comparison_module.Status.UNCHANGED,
        "assembly": comparison_module.Status.UNCHANGED,
    }
    assert not any(name.endswith(".compare.png") for name in same.images)


def test_comparison_of_an_unchanged_model_checks_the_space_of_each_body_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # The parts stand apart, because overlapping parts need an additional shared volume for the overlap check.
    block = Part("block", Box(20, 10, 5), inlays={"label": Pos(0, 0, 2.5) * Box(8, 4, 1)})
    other = Part("other", Pos(40, 0, 0) * Box(12, 12, 12))
    model = Model(parts=[block, other], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))])
    write_model(model, tmp_path / "base")
    write_model(model, tmp_path / "head")
    body_count = len(scene_module.load_scenes(tmp_path / "head").assembly.bodies)
    shared_volume = Mock(wraps=match_module.shared_volume)
    monkeypatch.setattr(scene_module, "shared_volume", shared_volume)
    monkeypatch.setattr(match_module, "shared_volume", shared_volume)

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "other", "assembly"], comparison_module.Status.UNCHANGED)
    assert shared_volume.call_count == body_count


@pytest.mark.parametrize(
    ("inlays", "hardware", "block_status"),
    [
        ({"label": Pos(0, 0, 2.5) * Box(8, 4, 1)}, [], comparison_module.Status.CHANGED),
        ({}, [Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))], comparison_module.Status.UNCHANGED),
    ],
    ids=["inlay", "hardware"],
)
def test_comparison_reports_an_added_body_as_changed_when_the_other_bodies_are_the_same(
    tmp_path: Path, inlays: dict[str, Shape], hardware: list[Hardware], block_status: "Status"
):
    block = Box(20, 10, 5)
    write_model(Model(parts=[Part("block", block)]), tmp_path / "base")
    write_model(Model(parts=[Part("block", block, inlays=inlays)], hardware=hardware), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == {"block": block_status, "assembly": comparison_module.Status.CHANGED}


@pytest.mark.parametrize(("base_size", "head_size"), [(10, 12), (12, 10)])
def test_comparison_reports_a_part_that_is_scaled_evenly_as_changed(tmp_path: Path, base_size: float, head_size: float):
    write_model(Model(parts=[Part("cube", Box(base_size, base_size, base_size))]), tmp_path / "base")
    write_model(Model(parts=[Part("cube", Box(head_size, head_size, head_size))]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders)["cube"] == comparison_module.Status.CHANGED


def test_comparison_reports_a_plate_whose_holes_move_to_the_other_diagonal_as_changed(tmp_path: Path):
    plate = Box(40, 40, 4)
    hole = Cylinder(3, 4)
    base = plate - Pos(12, 12, 0) * hole - Pos(-12, -12, 0) * hole
    head = plate - Pos(12, -12, 0) * hole - Pos(-12, 12, 0) * hole
    write_model(Model(parts=[Part("plate", base)]), tmp_path / "base")
    write_model(Model(parts=[Part("plate", head)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["plate", "assembly"], comparison_module.Status.CHANGED)


def test_comparison_reports_a_crown_that_is_turned_by_one_tooth_as_changed(tmp_path: Path):
    # The crown has a corner at both radii every 45 degrees, so the turned crown has the same corners.
    corners = [
        (radius * math.cos(math.radians(angle)), radius * math.sin(math.radians(angle)))
        for tooth in range(0, 360, 90)
        for radius, angle in ((10, tooth), (10, tooth + 45), (6, tooth + 45), (6, tooth + 90))
    ]
    crown = extrude(Polygon(*corners, align=None), 5)
    write_model(Model(parts=[Part("crown", crown)]), tmp_path / "base")
    write_model(Model(parts=[Part("crown", Rot(0, 0, 45) * crown)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["crown", "assembly"], comparison_module.Status.CHANGED)
    assert all(item.image in renders.images for item in renders.comparisons)


@pytest.mark.parametrize(("plain_side", "pocket_side"), [("base", "head"), ("head", "base")], ids=["added", "removed"])
def test_comparison_reports_a_small_pocket_that_is_added_or_removed_as_changed(
    tmp_path: Path, plain_side: str, pocket_side: str
):
    block = Box(20, 10, 5)
    # The pocket is so small that the bounds, volume and centre of mass still agree and only the vertices reveal it.
    pocket = Pos(4, 2, 2.4) * Box(0.2, 0.2, 0.2)
    write_model(Model(parts=[Part("block", block)]), tmp_path / plain_side)
    write_model(Model(parts=[Part("block", block - pocket)]), tmp_path / pocket_side)

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "assembly"], comparison_module.Status.CHANGED)


def test_the_assembly_is_changed_when_a_part_becomes_hardware_with_the_same_geometry(tmp_path: Path):
    block = Part("a", Box(10, 10, 10))
    pin = Pos(20, 0, 0) * Cylinder(2, 10)
    write_model(Model(parts=[block, Part("pin", pin)]), tmp_path / "base")
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == {
        "a": comparison_module.Status.UNCHANGED,
        "pin": comparison_module.Status.REMOVED,
        "assembly": comparison_module.Status.CHANGED,
    }
    assert "assembly.compare.png" in renders.images


def test_assemblies_with_the_same_parts_in_another_order_have_equal_bodies(tmp_path: Path):
    parts = interlocking_parts()
    write_model(Model(parts=parts), tmp_path / "base")
    write_model(Model(parts=parts[::-1]), tmp_path / "head")

    base = scene_module.load_scenes(tmp_path / "base").assembly
    head = scene_module.load_scenes(tmp_path / "head").assembly

    assert match_module.have_equal_bodies(base.bodies, head.bodies, match_module.fill_same_space)


def test_reordering_the_parts_leaves_every_status_unchanged(tmp_path: Path):
    # The assembly renders differently in the other order, so equal renders cannot hide a failure to match its bodies.
    plate = Part("plate", Box(20, 20, 4), inlays={"label": Pos(0, 0, 2.5) * Box(20, 20, 1)})
    post = Part("post", Pos(0, 0, 8) * Cylinder(8, 10))
    write_model(Model(parts=[plate, post]), tmp_path / "base")
    write_model(Model(parts=[post, plate]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["plate", "post", "assembly"], comparison_module.Status.UNCHANGED)


def test_the_assembly_is_changed_when_one_of_two_pieces_of_hardware_at_one_place_moves_away(tmp_path: Path):
    block = Part("block", Box(10, 10, 10))
    pin = Pos(20, 0, 0) * Cylinder(2, 10)
    moved_pin = Pos(20, 0, 0) * pin
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin), Hardware("pin", pin)]), tmp_path / "base")
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin), Hardware("pin", moved_pin)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders)["assembly"] == comparison_module.Status.CHANGED


def test_a_change_that_no_rendered_view_shows_is_reported_as_unchanged(tmp_path: Path):
    block = Box(20, 10, 5)
    pocket = Pos(0, 0, -2) * Box(8, 4, 1)
    write_model(Model(parts=[Part("block", block)]), tmp_path / "base")
    write_model(Model(parts=[Part("block", block - pocket)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["top"], tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "assembly"], comparison_module.Status.UNCHANGED)
    assert not any(name.endswith(".compare.png") for name in renders.images)


def test_a_comparison_image_replaces_no_render_when_parts_are_named_compare_and_iso(tmp_path: Path):
    compare = Part("compare", Box(10, 10, 10))
    write_model(Model(parts=[compare, Part("iso", Pos(20, 0, 0) * Box(10, 10, 10))]), tmp_path / "base")
    write_model(Model(parts=[compare, Part("iso", Pos(20, 0, 0) * Box(10, 10, 15))]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["iso"], tmp_path / "base")

    assert {"compare.iso.png", "iso.iso.png", "iso.compare.png"} <= renders.images.keys()


def test_the_comparison_image_marks_changed_pixels_only_in_its_third_column(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    columns = comparison_columns(renders.images["block.compare.png"])
    has_marks = [bool((column == comparison_module.COMPARISON_MARK_COLOUR).all(axis=2).any()) for column in columns]
    assert has_marks == [False, False, True]


def test_the_comparison_image_shows_the_base_before_the_head(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    # Both sides share one frame, so the taller block covers more pixels.
    base, head, _changed = comparison_columns(renders.images["block.compare.png"])
    background = drawing_module.pv.Color(drawing_module.BACKGROUND_COLOUR).int_rgb
    assert 0 < (base != background).any(axis=2).sum() < (head != background).any(axis=2).sum()


def test_the_comparison_image_shows_the_whole_base_when_the_part_got_shorter(tmp_path: Path):
    write_model(block_model(18), tmp_path / "base")
    write_model(block_model(5), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    base, _head, _changed = comparison_columns(renders.images["block.compare.png"])
    background = drawing_module.pv.Color(drawing_module.BACKGROUND_COLOUR).int_rgb
    assert (base != background).any()
    assert (base[[0, -1]] == background).all()


def test_the_assembly_shows_a_part_and_its_two_inlays_in_their_own_colours_and_the_screw_in_another(tmp_path: Path):
    inlays = {"left": Pos(-6, 0, 2.5) * Box(4, 4, 1), "right": Pos(6, 0, 2.5) * Box(4, 4, 1)}
    block = Part("block", Box(20, 10, 5), inlays=inlays)
    write_model(Model(parts=[block], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for body in scenes.parts["block"].bodies]
    *assembly_part_colours, screw_colour = [body.colour for body in scenes.assembly.bodies]
    assert len(set(part_colours)) == 3
    assert assembly_part_colours == part_colours
    assert screw_colour not in part_colours


def test_the_assembly_shows_bodies_made_from_one_shape_object_in_their_own_colours(tmp_path: Path):
    box = Box(10, 10, 10)
    first = Part("first", box, inlays={"label": Pos(0, 0, 5) * Box(4, 4, 1)})
    second = Part("second", Pos(20, 0, 0) * box)
    write_model(Model(parts=[first, second], hardware=[Hardware("card", Pos(40, 0, 0) * box)]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for name in ("first", "second") for body in scenes.parts[name].bodies]
    *assembly_part_colours, card_colour = [body.colour for body in scenes.assembly.bodies]
    assert assembly_part_colours == part_colours
    assert card_colour not in part_colours


def test_the_assembly_shows_interlocking_parts_with_the_same_bounds_in_their_own_colours(tmp_path: Path):
    wedge = extrude(Polygon((-10, -10), (10, -10), (10, 10), align=None), 20)
    # The scenes are matched in the order of the file names, so the part without an inlay is tried first.
    right = Part("right", wedge, inlays={"label": Pos(5, -5, 20.5) * Box(4, 4, 1)})
    left = Part("left", Rot(0, 0, 180) * wedge)
    write_model(Model(parts=[right, left]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for name in ("right", "left") for body in scenes.parts[name].bodies]
    assert [body.colour for body in scenes.assembly.bodies] == part_colours
    assert scene_module.HARDWARE_COLOUR not in part_colours
    assert scenes.overlaps() == []


def test_the_assembly_recognises_parts_that_differ_only_in_the_space_they_fill(tmp_path: Path):
    # The part without an inlay is first in the order of the file names, and second in the assembly.
    write_model(Model(parts=interlocking_parts()), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_bodies = [body for name in ("upright", "sideways") for body in scenes.parts[name].bodies]
    assert [body.colour for body in scenes.assembly.bodies] == [body.colour for body in part_bodies]
    assert [body.shape for body in scenes.assembly.bodies] == [body.shape for body in part_bodies]
    assert scenes.overlaps() == []


def test_an_unchanged_model_is_unchanged_when_bodies_that_share_a_shape_have_one_label_in_the_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    box = Box(10, 10, 10)
    labelled = Part("labelled", box, inlays={"label": Pos(0, 0, 5.5) * Box(4, 4, 1)})
    model = Model(parts=[labelled, Part("plain", Pos(20, 0, 0) * box)])
    with monkeypatch.context() as patch:
        patch.setattr(export, "labelled", label_shallow_copy)
        write_model(model, tmp_path / "base")
    write_model(model, tmp_path / "head")
    base_labels = [shape.label for shape in scene_module.import_children(tmp_path / "base/assembly.step")]
    assert base_labels == ["plain", "label", "plain"]

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["labelled", "plain", "assembly"], comparison_module.Status.UNCHANGED)


@pytest.mark.parametrize("is_hardware", [False, True], ids=["two parts", "part and hardware"])
def test_rotated_curved_bodies_that_share_a_shape_in_the_base_are_changed_only_when_they_are_turned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_hardware: bool
):
    curved = Cylinder(5, 12) - Pos(0, 0, 3) * Cylinder(3, 12)

    def curved_model(angle: float) -> Model:
        rotated = Pos(30, 0, 0) * Rot(angle, 35, 50) * curved
        if is_hardware:
            return Model(parts=[Part("upright", curved)], hardware=[Hardware("rotated", rotated)])
        return Model(parts=[Part("upright", curved), Part("rotated", rotated)])

    with monkeypatch.context() as patch:
        patch.setattr(export, "labelled", label_shallow_copy)
        write_model(curved_model(20), tmp_path / "base")
    write_model(curved_model(20), tmp_path / "same")
    write_model(curved_model(21), tmp_path / "turned")

    same = run_module.render_run(tmp_path / "same", VIEWS, tmp_path / "base")
    turned = run_module.render_run(tmp_path / "turned", VIEWS, tmp_path / "base")

    assert set(statuses(same).values()) == {comparison_module.Status.UNCHANGED}
    assert statuses(turned)["assembly"] == comparison_module.Status.CHANGED


def test_the_assembly_shows_hardware_named_like_a_part_in_the_colour_of_hardware(tmp_path: Path):
    hinge = Part("hinge", Box(10, 10, 10), inlays={"label": Pos(0, 0, 5) * Box(4, 4, 1)})
    hardware = [Hardware("hinge", Pos(20, 0, 0) * Box(5, 5, 5)), Hardware("screw", Pos(40, 0, 0) * Cylinder(1, 8))]
    write_model(Model(parts=[hinge], hardware=hardware), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for body in scenes.parts["hinge"].bodies]
    *assembly_part_colours, hinge_colour, screw_colour = [body.colour for body in scenes.assembly.bodies]
    assert assembly_part_colours == part_colours
    assert hinge_colour not in part_colours
    assert screw_colour not in part_colours


def test_render_prints_one_overlap_notice_for_the_head_and_one_for_the_base(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    (project.folder / "src/demo.py").write_text(OVERLAPPING_BLOCKS)
    head_parts = ["first", "second", "third"]
    base_parts = ["left", "middle", "right"]
    head_pairs = list(combinations(head_parts, 2))
    base_pairs = list(combinations(base_parts, 2))
    fake = fake_build_process(project, model=named_blocks(*base_parts, distance=2))
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    def overlap_notices(stderr: str) -> list[list[tuple[str, ...]]]:
        """The pairs of parts on each line that names several parts. A line with a file path names only one."""
        part_name = re.compile("|".join(head_parts + base_parts))
        named = [part_name.findall(line) for line in stderr.splitlines()]
        return [list(batched(parts, 2, strict=True)) for parts in named if len(parts) > 1]

    alone = run("render", "demo", "--views", "iso")
    compared = run("render", "demo", "--views", "iso", "--against", "main")

    assert alone.exit_code == 0, alone.output
    assert overlap_notices(alone.stderr) == [head_pairs]
    assert compared.exit_code == 0, compared.output
    assert overlap_notices(compared.stderr) == [head_pairs, base_pairs]
    renders = {file.name for file in (root / "build/demo/renders").iterdir()}
    assert {"first.iso.png", "second.iso.png", "third.iso.png"} <= renders
    assert not any(name.startswith("assembly.") for name in renders)


def test_a_comparison_prints_only_the_table_to_stdout_and_the_file_names_to_stderr(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(8)))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert all(line.startswith("|") for line in result.stdout.splitlines() if line)
    images = table_images(result.stdout)
    assert images == {"block": "block.compare.png", "assembly": "assembly.compare.png"}
    written = {file.name for file in (root / "build/demo/renders").iterdir()}
    assert set(images.values()) <= written
    assert written <= {Path(line).name for line in result.stderr.splitlines()}
    assert notices(result.stderr) == []


def test_the_comparison_table_names_the_views_that_its_statuses_cover(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5)))

    result = run("render", "demo", "--views", "top", "--against", "main")

    assert result.exit_code == 0, result.output
    assert set(re.findall(r"\w+", result.stdout)) & drawing_module.VIEWS.keys() == {"top"}


def test_each_comparison_table_of_several_runs_has_a_heading_that_names_its_example(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    _, project, base = sized_demo_with_base
    small_block = Model(parts=[Part("block", Box(30, 10, 5))])
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=small_block))

    result = run("render", "--all", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    large, small = re.split(r"^#+ ", result.stdout, flags=re.MULTILINE)[1:]
    assert "large" in large.splitlines()[0]
    assert table_statuses(large)["block"] == comparison_module.Status.CHANGED
    assert "small" in small.splitlines()[0]
    assert table_statuses(small)["block"] == comparison_module.Status.UNCHANGED


def test_a_comparison_of_two_examples_replaces_the_renders_section_with_both_and_attaches_their_images(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    gh = FakeGh("Text\n\n## Renders\n\nAn earlier table\n\n## Proof\n")
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, gh=gh, uv=fake_build_process(project, model=block_model(8)))
    # The renders folder keeps the images of earlier runs, which are not part of this comparison.
    earlier_image = root / "build/demo/small/renders/earlier.compare.png"
    earlier_image.parent.mkdir(parents=True)
    earlier_image.write_bytes(b"")

    result = run("render", "--all", "--views", "iso", "--against", "main", "--pr")

    assert result.exit_code == 0, result.output
    assert re.findall(r"^##+ .*", gh.body, flags=re.MULTILINE) == [
        "## Renders",
        "### demo large",
        "### demo small",
        "## Proof",
    ]
    assert "An earlier table" not in gh.body
    assert sorted(gh.attached) == [
        f"build/demo/{example}/renders/{part}.compare.png"
        for example in ("large", "small")
        for part in ("assembly", "block")
    ]
    assert re.findall(r"\]\((.*)\)", gh.body) == gh.attached
    assert all((root / path).is_file() for path in gh.attached)


def test_the_renders_section_of_an_unchanged_run_has_only_the_count_of_unchanged_parts(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    base_model = named_blocks("first", "second", "third", distance=2)

    gh = publish_comparison_of_overlapping_blocks(demo_with_base, monkeypatch, base_model)

    assert "|" not in gh.body
    assert "![" not in gh.body
    [count_line] = prose_lines(gh.body)
    assert "iso" in count_line
    assert re.findall(r"\d+", count_line) == ["3"]
    assert gh.attached == []


@pytest.mark.parametrize(
    ("base_model", "differing", "unchanged_count"),
    [
        (
            named_blocks("first", "second", "third", "fourth", distance=2),
            {"fourth": comparison_module.Status.REMOVED},
            3,
        ),
        (
            Model(
                parts=[
                    *named_blocks("first", "second", distance=2).parts,
                    Part("third", Pos(4, 0, 0) * Box(10, 10, 12)),
                ]
            ),
            {"third": comparison_module.Status.CHANGED},
            2,
        ),
    ],
    ids=["a removed part", "a changed part"],
)
def test_the_renders_section_lists_only_the_parts_that_differ_and_counts_the_rest(
    demo_with_base: tuple[Path, Project, Path],
    monkeypatch: pytest.MonkeyPatch,
    base_model: Model,
    differing: "dict[str, Status]",
    unchanged_count: int,
):
    gh = publish_comparison_of_overlapping_blocks(demo_with_base, monkeypatch, base_model)

    assert table_statuses(gh.body) == differing
    [count_line] = prose_lines(gh.body)
    assert re.findall(r"\d+", count_line) == [str(unchanged_count)]
    assert gh.attached == [
        f"build/demo/renders/{part}.compare.png"
        for part, status in differing.items()
        if status != comparison_module.Status.REMOVED
    ]


def test_a_private_project_cannot_be_compared_and_writes_nothing(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
):
    add_demo(BLOCK, private=True)
    base = tmp_path_factory.mktemp("base")
    use_base_folder(monkeypatch, base)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()


def test_the_head_assembly_is_rendered_when_only_the_base_parts_share_volume(tmp_path: Path):
    write_model(named_blocks("first", "second", distance=5), tmp_path / "base")
    write_model(named_blocks("first", "second", distance=20), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert renders.overlaps == []
    assert renders.base_overlaps == [("first", "second")]
    assert {"assembly.iso.png", "assembly.top.png"} <= renders.images.keys()
    assembly = next(item for item in renders.comparisons if item.part == "assembly")
    assert assembly.status == comparison_module.Status.ADDED
    assert assembly.image in renders.images


def test_the_assembly_is_rendered_when_a_part_sits_inside_the_cavity_of_another(tmp_path: Path):
    cavity = Pos(0, 0, 1) * Box(16, 16, 18)
    parts = [Part("body", Box(20, 20, 20) - cavity), Part("insert", Box(10, 10, 10))]
    write_model(Model(parts=parts), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.overlaps == []
    assert "assembly.iso.png" in renders.images


def test_the_assembly_is_not_rendered_when_only_an_inlay_of_a_part_shares_volume_with_another(tmp_path: Path):
    first = Part("first", Box(10, 10, 10), inlays={"label": Pos(6, 0, 0) * Box(4, 4, 4)})
    second = Part("second", Pos(11, 0, 0) * Box(10, 10, 10))
    write_model(Model(parts=[first, second]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.overlaps == [("first", "second")]
    assert renders.images.keys() == {"first.iso.png", "second.iso.png"}


def test_the_base_assembly_is_not_compared_when_only_the_head_parts_share_volume(tmp_path: Path):
    write_model(named_blocks("first", "second", distance=20), tmp_path / "base")
    write_model(named_blocks("first", "second", distance=5), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders).keys() == {"first", "second"}


def test_comparison_reports_parts_that_only_one_side_has(tmp_path: Path):
    write_model(named_blocks("kept", "gone"), tmp_path / "base")
    write_model(named_blocks("kept", "new"), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    by_part = {item.part: item for item in renders.comparisons}
    assert by_part["kept"].status == comparison_module.Status.UNCHANGED
    assert by_part["new"].status == comparison_module.Status.ADDED
    assert by_part["new"].image in renders.images
    assert by_part["gone"].status == comparison_module.Status.REMOVED
    assert by_part["gone"].image is None


@pytest.mark.parametrize("views", ["nonsense", "iso,nonsense", ""])
def test_render_rejects_an_unknown_view_and_an_empty_list_of_views(repository: Path, add_demo: AddDemo, views: str):
    add_demo(BLOCK)

    result = run("render", "demo", "--views", views)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()


def test_base_checkout_holds_the_ref_and_is_removed_with_its_untracked_files(repository: Path):
    (repository / "tracked.txt").write_text("base")
    commit_repository(repository)
    git(repository, "tag", "base")
    (repository / "tracked.txt").write_text("head")
    git(repository, "commit", "--quiet", "--all", "--message", "head")

    with base_module.base_checkout(repository, "base") as folder:
        assert (folder / "tracked.txt").read_text() == "base"
        (folder / "build").mkdir()
        (folder / "build/assembly.step").write_text("")
        (folder / ".venv").mkdir()
        (folder / ".venv/marker").write_text("")

    assert not folder.exists()
    assert worktrees(repository) == [str(repository.resolve())]


def test_base_checkout_is_removed_when_the_comparison_fails(repository: Path):
    commit_repository(repository)

    with pytest.raises(WorkshopError, match="the build failed"), base_module.base_checkout(repository, "HEAD"):
        raise WorkshopError("the build failed")

    assert worktrees(repository) == [str(repository.resolve())]


def test_a_failed_removal_of_the_base_checkout_keeps_the_error_of_the_comparison(repository: Path):
    commit_repository(repository)

    with (
        pytest.raises(WorkshopError, match="the build failed"),
        base_module.base_checkout(repository, "HEAD") as folder,
    ):
        # git refuses to remove a locked worktree with one --force.
        git(repository, "worktree", "lock", str(folder))
        raise WorkshopError("the build failed")


def test_base_checkout_keeps_the_record_of_a_worktree_whose_folder_is_moved_away(repository: Path):
    root = repository.resolve()
    commit_repository(root)
    git(root, "worktree", "add", "--quiet", "--detach", str(root / "other"))
    (root / "other").rename(root / "moved")

    with base_module.base_checkout(root, "HEAD"):
        pass

    assert str(root / "other") in worktrees(root)


def test_a_comparison_with_a_ref_that_does_not_exist_fails_and_writes_nothing(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK)
    commit_repository(repository)

    result = run("render", "demo", "--views", "iso", "--against", "missing")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "--against" in result.stderr
    assert not (repository / "build").exists()


def test_a_comparison_in_a_folder_without_git_fails_without_blaming_the_ref(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.stderr
    assert "--against" not in result.stderr
    assert not (repository / "build").exists()


def test_a_missing_git_is_reported(repository: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(repository))

    with pytest.raises(WorkshopError), base_module.base_checkout(repository, "main"):
        pass


def test_a_missing_uv_is_reported(demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch):
    root, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    monkeypatch.setenv("PATH", str(root))

    with pytest.raises(WorkshopError):
        list(run_module.render_runs(root, [Run(project)], ["iso"], "main"))


def test_a_project_that_the_base_does_not_have_is_reported_as_added(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
):
    add_demo(BLOCK)
    base = tmp_path_factory.mktemp("base")
    use_base_folder(monkeypatch, base)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    renders = {file.name for file in (repository / "build/demo/renders").iterdir()}
    assert {"block.compare.png", "assembly.compare.png"} <= renders
    [notice] = notices(result.stderr)
    assert "projects/demo" in notice


def test_a_project_with_another_name_in_the_base_is_reported_as_added_with_a_notice(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text().replace('name = "demo"', 'name = "earlier-demo"'))
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert "earlier-demo" in notice
    assert recorder.commands == []


def test_a_project_that_takes_a_config_file_only_in_the_base_is_reported_as_added_with_a_notice(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text() + 'config = "demo:Size"\n')
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    assert len(notices(result.stderr)) == 1
    assert recorder.commands == []


@pytest.mark.parametrize("config_file_in_repository", [True, False])
def test_a_project_that_takes_a_config_file_only_in_the_working_tree_is_reported_as_added_with_a_notice(
    sized_demo_with_base: tuple[Path, Project, Path],
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    config_file_in_repository: bool,
):
    _, project, base = sized_demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text().replace('config = "demo:Size"\n', ""))
    folder = project.folder / "examples" if config_file_in_repository else tmp_path_factory.mktemp("configs")
    config_file = folder / "new.toml"
    config_file.write_text("width = 30\n")
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--config", str(config_file), "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert "new.toml" not in notice
    assert recorder.commands == []


@pytest.mark.parametrize(
    "settings",
    [
        "name = \n",
        DEMO_SETTINGS.replace('name = "demo"', "name = 1"),
        DEMO_SETTINGS + "config = 1\n",
        DEMO_SETTINGS + 'config = "demo:Size"\nunknown_field = 1\n',
    ],
)
def test_base_settings_that_the_working_tree_rejects_are_left_to_the_base_build(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch, settings: str
):
    _, project, base = demo_with_base
    (base / "projects/demo/project.toml").write_text(settings)
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(
        monkeypatch, uv=fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(), recorder=recorder)
    )

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert len(recorder.commands) == 1


@pytest.mark.parametrize(
    "settings",
    [
        "name = \n",
        DEMO_SETTINGS + "unknown_field = 1\n",
    ],
)
def test_base_settings_that_the_working_tree_rejects_are_left_to_the_base_build_of_a_run_with_a_config_file(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch, settings: str
):
    _, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    (base / "projects/demo/project.toml").write_text(settings)
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(
        monkeypatch, uv=fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(), recorder=recorder)
    )

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.stdout == ""
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(base / config_file)


def test_a_run_whose_config_file_the_base_lacks_is_reported_as_added_with_a_notice(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/new.toml"
    (root / config_file).write_text("width = 30\n")
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert config_file in notice
    assert recorder.commands == []


def test_both_sides_of_a_comparison_are_built_with_their_own_copy_of_the_config_file(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=Model(parts=[Part("block", Box(30, 10, 5))]), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert (root / "build/demo/small/renders/block.iso.png").is_file()
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(base / config_file)


def test_both_sides_of_a_comparison_are_built_with_the_same_config_file_from_outside_the_repository(
    sized_demo_with_base: tuple[Path, Project, Path],
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
):
    _, project, base = sized_demo_with_base
    config_file = tmp_path_factory.mktemp("configs").resolve() / "outside.toml"
    config_file.write_text("width = 30\n")
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=Model(parts=[Part("block", Box(30, 10, 5))]), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--config", str(config_file), "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(config_file)


def test_base_build_fails_when_it_writes_no_assembly(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(["block.step"]))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError):
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))


@pytest.mark.parametrize("names_config_file", [True, False])
def test_a_base_build_that_rejects_a_config_file_from_outside_the_repository_is_reported_as_such(
    sized_demo_with_base: tuple[Path, Project, Path],
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    names_config_file: bool,
):
    root, project, base = sized_demo_with_base
    config_file = tmp_path_factory.mktemp("configs").resolve() / "outside.toml"
    config_file.write_text("width = 30\n")
    stderr = f"{config_file}: width: it is unknown" if names_config_file else "the build failed"
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(standard_error=stderr))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError) as raised:
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project, config_file))

    first_line = str(raised.value).splitlines()[0]
    assert (str(config_file) in first_line) == names_config_file
    assert stderr in str(raised.value)


def test_a_base_build_that_rejects_a_config_file_of_the_repository_is_reported_as_a_failed_build(
    sized_demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    stderr = f"{base / config_file}: width: it is unknown"
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(standard_error=stderr))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError) as raised:
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project, root / config_file))

    first_line = str(raised.value).splitlines()[0]
    assert str(base / config_file) not in first_line
    assert stderr in str(raised.value)


def test_base_build_that_exits_1_but_wrote_its_files_is_used(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(["block.step", "assembly.step"]))
    install_stand_ins(monkeypatch, uv=fake)

    folder = base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert folder == output_folder(base, Run(project))


def test_a_comparison_with_a_named_printer_draws_the_head_for_that_printer(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
):
    add_demo(PRINTER_SIZED_BLOCK)
    root, project, base = copy_demo_to_base(repository, tmp_path_factory)
    write_wide_printer(root)
    wide_block = Model(parts=[Part("block", Box(300, 10, 5))])
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=wide_block))

    result = run("render", "demo", "--views", "iso", "--against", "main", "--printer", "wide")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED


def test_commands_in_the_base_do_not_get_the_python_environment_of_the_working_tree(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    monkeypatch.setenv("VIRTUAL_ENV", "/working-tree/.venv")
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", "/working-tree/.venv")
    monkeypatch.setenv("UNRELATED", "kept")
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=block_model(5), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    list(run_module.render_runs(root, [Run(project)], ["iso"], "main"))

    [environment] = recorder.environments
    assert environment["UNRELATED"] == "kept"
    assert not {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"} & environment.keys()


@pytest.mark.parametrize("settings_folder", [".", "projects/demo"])
def test_the_base_build_gets_the_printer_of_the_untracked_local_settings(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch, settings_folder: str
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    (root / settings_folder / "settings.local.toml").write_text('printer = "wide"\n')
    recorder = BuildRecorder(printers=[])
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5), recorder=recorder))

    base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert [printer.plate.width for printer in recorder.printers or []] == [300]


def test_the_base_build_finds_a_printer_that_only_the_working_tree_has(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    recorder = BuildRecorder(printers=[])
    fake = fake_build_process(project, model=block_model(5), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--views", "iso", "--against", "main", "--printer", "wide")

    assert result.exit_code == 0, result.output
    assert [printer.plate.width for printer in recorder.printers or []] == [300]


def test_a_printer_that_the_base_has_keeps_its_own_values(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    (base / "printers").mkdir()
    (base / "printers/wide.toml").write_text(PRINTER.replace("200", "250"))
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5)))

    base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert printer_for(base, base / "projects/demo", "wide").plate.width == 250
