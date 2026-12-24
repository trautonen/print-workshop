import shutil
import subprocess
from collections.abc import Sequence
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Cylinder, Pos, import_step
from typer.testing import CliRunner

from workshop.build import output_folder
from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.export import part_shapes, write_assembly, write_step
from workshop.model import Hardware, Model, Part
from workshop.projects import Project, get_project

if TYPE_CHECKING:
    from workshop.render import RunRenders, Status

pytest.importorskip("pyvista", reason="needs the render extra: uv sync --extra render")
render = pytest.importorskip("workshop.render")

NO_EGL_REASON = render.egl_problem()
pytestmark = pytest.mark.skipif(NO_EGL_REASON is not None, reason=str(NO_EGL_REASON))

SETTINGS = """\
name = "demo"
description = "A block with a label"
entry = "demo:build"
"""
BLOCK = """\
from build123d import Box, Cylinder, Pos
from workshop.model import Hardware, Model, Part

def build() -> Model:
    block = Part("block", Box(20, 10, 5), inlays={"label": Pos(0, 0, 2.5) * Box(8, 4, 1)})
    return Model(parts=[block], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))])
"""
PRINTER_SIZED_BLOCK = """\
from build123d import Box
from workshop.model import Model, Part
from workshop.printers import Printer

def build(printer: Printer) -> Model:
    return Model(parts=[Part("block", Box(printer.plate.width, 10, 5))])
"""
VIEWS = ["iso", "top"]


@pytest.fixture(scope="module", autouse=True)
def load_vtk_modules(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Renders once so that VTK imports its modules before the repository fixture runs.

    VTK imports them on the first render, in C, where the fixture's copy of sys.modules does not apply.
    """
    folder = tmp_path_factory.mktemp("warm_up") / "model"
    write_model(block_model(5), folder)
    render.render_run(folder, ["iso"])


def write_model(model: Model, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for part in model.parts:
        write_step(part_shapes(part), part.name, folder / f"{part.name}.step")
    write_assembly(model, folder)


def block_model(height: float) -> Model:
    return Model(
        parts=[Part("block", Box(20, 10, height))],
        hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))],
    )


def statuses(renders: "RunRenders") -> "dict[str, Status]":
    return {item.part: item.status for item in renders.comparisons}


def two_blocks(distance: float) -> Model:
    """Two 10 mm cubes, with `distance` between their centres along x."""
    return Model(parts=[Part("first", Box(10, 10, 10)), Part("second", Pos(distance, 0, 0) * Box(10, 10, 10))])


def named_blocks(*names: str) -> Model:
    """A row of cubes with the given part names, far enough apart not to overlap."""
    return Model(parts=[Part(name, Pos(20 * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])


def write_demo_project(repository: Path, code: str = BLOCK) -> Path:
    folder = repository / "projects/demo"
    (folder / "src").mkdir(parents=True)
    (folder / "project.toml").write_text(SETTINGS)
    (folder / "src/demo.py").write_text(code)
    return folder


def write_wide_printer(repository: Path) -> None:
    """Adds a printer with a plate of 300 mm to the repository, which names the narrower test printer locally."""
    (repository / "printers/wide.toml").write_text(
        (repository / "printers/test.toml").read_text().replace("200", "300")
    )


def git(folder: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false"]
    completed = subprocess.run(
        ["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()


def fake_build_process(
    project: Project,
    files: Sequence[str] = (),
    exit_code: int = 0,
    *,
    model: Model | None = None,
    takes_printer: bool = False,
    commands: list[list[str]] | None = None,
) -> SimpleNamespace:
    """A stand-in for the subprocess module that writes files instead of building.

    A build writes empty files with the given names, or the steps of `model` when it is given. The help command lists
    `--printer` when `takes_printer` is set. Every command is appended to `commands`.
    A real base build would sync a uv environment in the checkout.
    """

    def run(command: list[str], *, cwd: Path, **_: object) -> "subprocess.CompletedProcess[str]":
        if commands is not None:
            commands.append(command)
        if command[-1] == "--help":
            return subprocess.CompletedProcess(command, 0, stdout="--printer\n" if takes_printer else "--config\n")
        folder = output_folder(cwd, project, None)
        folder.mkdir(parents=True, exist_ok=True)
        if model is not None:
            write_model(model, folder)
        for name in files:
            (folder / name).write_text("")
        return subprocess.CompletedProcess(command, exit_code, stdout="", stderr="the build failed")

    return SimpleNamespace(run=run)


@pytest.fixture
def demo_with_base(repository: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Project, Path]:
    """The repository, its demo project, and a base folder that holds the same project."""
    root = repository.resolve()
    write_demo_project(root)
    project = get_project(root, "demo")
    base = tmp_path_factory.mktemp("base")
    shutil.copytree(project.folder, base / "projects/demo")
    return root, project, base


def test_rendering_twice_gives_identical_files_and_keeps_other_files(repository: Path):
    write_demo_project(repository)
    renders = repository / "build/demo/renders"
    arguments = ["render", "demo", "--views", ",".join(VIEWS)]

    first = CliRunner().invoke(app, arguments)
    assert first.exit_code == 0, first.output
    renders.joinpath("notes.txt").write_text("kept")
    files = {file.name: file.read_bytes() for file in renders.iterdir()}
    second = CliRunner().invoke(app, arguments)

    assert second.exit_code == 0, second.output
    assert {"block.iso.png", "assembly.top.png", "renders.json"} <= files.keys()
    assert {file.name: file.read_bytes() for file in renders.iterdir()} == files


def test_rendering_with_a_printer_name_draws_the_model_for_that_printer(repository: Path):
    write_demo_project(repository, PRINTER_SIZED_BLOCK)
    write_wide_printer(repository)
    image = repository / "build/demo/renders/block.top.png"

    local = CliRunner().invoke(app, ["render", "demo", "--views", "top"])
    assert local.exit_code == 0, local.output
    local_image = image.read_bytes()
    wide = CliRunner().invoke(app, ["render", "demo", "--views", "top", "--printer", "wide"])

    assert wide.exit_code == 0, wide.output
    assert image.read_bytes() != local_image


def test_comparison_reports_changed_geometry_and_leaves_the_same_model_unchanged(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "taller")
    write_model(block_model(5), tmp_path / "same")

    taller = render.render_run(tmp_path / "taller", VIEWS, tmp_path / "base")
    same = render.render_run(tmp_path / "same", VIEWS, tmp_path / "base")

    assert statuses(taller) == {"block": render.Status.CHANGED, "assembly": render.Status.CHANGED}
    assert all(item.image in taller.images for item in taller.comparisons)
    assert statuses(same) == {"block": render.Status.UNCHANGED, "assembly": render.Status.UNCHANGED}
    assert not any(name.startswith("compare.") for name in same.images)


def test_parts_that_share_volume_get_no_assembly_renders(tmp_path: Path):
    write_model(two_blocks(distance=5), tmp_path / "head")

    renders = render.render_run(tmp_path / "head", VIEWS)

    assert renders.overlaps == [("first", "second")]
    assert {"first.iso.png", "second.top.png"} <= renders.images.keys()
    assert not any(name.startswith("assembly.") for name in renders.images)


def test_parts_that_do_not_overlap_get_assembly_renders(tmp_path: Path):
    write_model(two_blocks(distance=20), tmp_path / "head")

    renders = render.render_run(tmp_path / "head", VIEWS)

    assert renders.overlaps == []
    assert {"assembly.iso.png", "assembly.top.png"} <= renders.images.keys()


def test_the_head_assembly_is_rendered_when_only_the_base_parts_share_volume(tmp_path: Path):
    write_model(two_blocks(distance=5), tmp_path / "base")
    write_model(two_blocks(distance=20), tmp_path / "head")

    renders = render.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert renders.overlaps == []
    assert renders.base_overlaps == [("first", "second")]
    assert {"assembly.iso.png", "assembly.top.png"} <= renders.images.keys()
    assembly = next(item for item in renders.comparisons if item.part == "assembly")
    assert assembly.status == render.Status.ADDED
    assert assembly.image in renders.images


def test_comparison_reports_parts_that_only_one_side_has(tmp_path: Path):
    write_model(named_blocks("kept", "gone"), tmp_path / "base")
    write_model(named_blocks("kept", "new"), tmp_path / "head")

    renders = render.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    by_part = {item.part: item for item in renders.comparisons}
    assert by_part["kept"].status == render.Status.UNCHANGED
    assert by_part["new"].status == render.Status.ADDED
    assert by_part["new"].image in renders.images
    assert by_part["gone"].status == render.Status.REMOVED
    assert by_part["gone"].image is None


def test_comparison_with_an_empty_base_adds_every_part_and_the_assembly(tmp_path: Path):
    (tmp_path / "base").mkdir()
    write_model(named_blocks("first", "second"), tmp_path / "head")

    renders = render.render_run(tmp_path / "head", VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["first", "second", "assembly"], render.Status.ADDED)
    assert all(item.image in renders.images for item in renders.comparisons)


@pytest.mark.parametrize("views", ["nonsense", "iso,nonsense", ""])
def test_render_rejects_an_unknown_view_and_an_empty_list_of_views(repository: Path, views: str):
    write_demo_project(repository)

    result = CliRunner().invoke(app, ["render", "demo", "--views", views])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()


def test_base_checkout_holds_the_ref_and_is_removed_with_its_untracked_files(repository: Path):
    git(repository, "init", "--quiet")
    (repository / "tracked.txt").write_text("base")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "base")
    git(repository, "tag", "base")
    (repository / "tracked.txt").write_text("head")
    git(repository, "commit", "--quiet", "--all", "--message", "head")

    with render.base_checkout(repository, "base") as folder:
        assert (folder / "tracked.txt").read_text() == "base"
        (folder / "build").mkdir()
        (folder / "build/assembly.step").write_text("")
        (folder / ".venv").mkdir()
        (folder / ".venv/marker").write_text("")

    worktrees = [
        line for line in git(repository, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")
    ]
    assert not folder.exists()
    assert len(worktrees) == 1


def test_base_build_is_skipped_when_the_base_has_no_such_project(
    repository: Path, tmp_path_factory: pytest.TempPathFactory
):
    root = repository.resolve()
    write_demo_project(root)
    base = tmp_path_factory.mktemp("base")

    assert render.build_base(root, base, get_project(root, "demo"), None, "main") is None


def test_base_build_is_skipped_when_the_base_lacks_the_config_file(demo_with_base: tuple[Path, Project, Path]):
    root, project, base = demo_with_base
    config = project.folder / "examples/new.toml"
    config.parent.mkdir()
    config.write_text("width = 30\n")

    assert render.build_base(root, base, project, config, "main") is None


def test_base_build_fails_when_it_writes_no_assembly(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    monkeypatch.setattr(render, "subprocess", fake_build_process(project, ["block.step"], exit_code=1))

    with pytest.raises(WorkshopError):
        render.build_base(root, base, project, None, "main")


def test_base_build_that_exits_1_but_wrote_its_files_is_used(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    monkeypatch.setattr(render, "subprocess", fake_build_process(project, ["block.step", "assembly.step"], exit_code=1))

    folder = render.build_base(root, base, project, None, "main")

    assert folder == output_folder(base, project, None)


def test_head_steps_use_the_printer_that_is_named_instead_of_the_local_settings(repository: Path, tmp_path: Path):
    write_demo_project(repository, PRINTER_SIZED_BLOCK)
    write_wide_printer(repository)
    project = get_project(repository.resolve(), "demo")

    render.write_head_steps(repository.resolve(), project, None, tmp_path, "wide")

    assert pytest.approx(300) == import_step(tmp_path / "block.step").bounding_box().size.X


@pytest.mark.parametrize("takes_printer", [True, False])
def test_the_printer_goes_to_the_base_build_only_when_it_takes_the_option(
    demo_with_base: tuple[Path, Project, Path], monkeypatch: pytest.MonkeyPatch, takes_printer: bool
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    commands: list[list[str]] = []
    fake = fake_build_process(project, model=block_model(5), takes_printer=takes_printer, commands=commands)
    monkeypatch.setattr(render, "base_checkout", lambda repository, ref: nullcontext(base))
    monkeypatch.setattr(render, "subprocess", fake)

    list(render.render_runs(root, [(project, None)], ["iso"], "main", "wide"))

    command = next(command for command in commands if command[-1] != "--help")
    if takes_printer:
        assert command[-2:] == ["--printer", "wide"]
    else:
        assert "--printer" not in command
