import importlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from itertools import pairwise
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner, Result

# Set before numpy loads. Several test processes share the thread limit of one machine.
os.environ["OPENBLAS_NUM_THREADS"] = "1"

from workshop import process
from workshop.cli import app
from workshop.project import Project, get_project

PRINTER = """\
name = "Test Printer"

[plate]
width = 200
length = 150

[[nozzle]]
name = "left"
reach_x = [0, 200]
reach_y = [0, 150]
max_height = 180

[[nozzle]]
name = "right"
reach_x = [20, 200]
reach_y = [0, 150]
max_height = 200
"""
DEMO_SETTINGS = """\
name = "demo"
description = "A block"
entry = "demo:build"
"""
PRINTER_SIZED_BLOCK = """\
from build123d import Box
from workshop.model import Model, Part
from workshop.printer import Printer

def build(printer: Printer) -> Model:
    return Model(parts=[Part("block", Box(printer.plate.width, 10, 5))])
"""
SIZED_BLOCK = """\
from build123d import Box
from pydantic import BaseModel
from workshop.model import Model, Part

class Size(BaseModel):
    width: float

def build(config: Size) -> Model:
    return Model(parts=[Part("block", Box(config.width, 10, 5))])
"""
LABELLED_BLOCK = """\
from build123d import Box, Cylinder, Pos
from workshop.model import Hardware, Model, Part

def build() -> Model:
    block = Part("block", Box(20, 10, 5), inlays={"label": Pos(0, 0, 2.5) * Box(8, 4, 1)})
    return Model(parts=[block], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))])
"""

AddDemo = Callable[..., Path]
RunWorkshop = Callable[..., Result]
DemoWithBase = tuple[Path, Project, Path]
"""The repository, its demo project and the base folder: the first path is the repository, the last the base folder."""


class FakeGh:
    """A stand-in for gh that never reaches GitHub.

    `pr view` answers with the pull request number that the command names. Without a number it answers with 14, the pull
    request of the current branch. `pr edit` of pull request 14 replaces the body and keeps the attached paths.
    """

    def __init__(self, body: str = "", *, state: str = "OPEN") -> None:
        self.body = body
        self.state = state
        self.attached: list[str] = []

    def run(self, command: Sequence[str], **options: Any) -> "subprocess.CompletedProcess[bytes]":
        words = " ".join(command[1:])
        output = ""
        if words == "--version":
            output = "gh version 2.108.0 (2026-12-16)\n"
        elif words.startswith("pr view"):
            number = int(command[3]) if command[3].isdigit() else 14
            output = json.dumps({"number": number, "body": self.body, "state": self.state})
        elif words.startswith("pr edit 14 --body-file -"):
            self.body = (options["input"] or b"").decode()
            self.attached = [path for flag, path in pairwise(command) if flag == "--attach"]
        return subprocess.CompletedProcess(command, 0, stdout=output.encode(), stderr=b"")


def install_stand_ins(monkeypatch: pytest.MonkeyPatch, *, gh: FakeGh, uv: SimpleNamespace | None = None) -> None:
    """Makes `workshop.process` start the stand-ins in place of gh and uv.

    git runs for real. A uv command without a stand-in fails the test.
    """
    stand_ins = {"gh": gh, "uv": uv}

    def run(command: Sequence[str], **options: Any) -> "subprocess.CompletedProcess[bytes]":
        if command[0] == "git":
            return subprocess.run(command, **options)
        stand_in = stand_ins.get(command[0])
        if stand_in is None:
            pytest.fail(f"there is no stand-in for {command[0]}")
        return stand_in.run(command, **options)

    monkeypatch.setattr(process, "subprocess", SimpleNamespace(run=run))


def import_render(name: str) -> ModuleType:
    """The module of this name in workshop.render, after loading every module there.

    Without the render extra, the calling test or module is skipped, but fails in CI. Call it before the repository
    fixture replaces sys.modules with a copy.
    """
    # CI installs the render extra, so the imports below fail there when the extra is missing.
    if not os.environ.get("CI"):
        pytest.importorskip("pyvista", reason="needs the render extra: uv sync --extra render")
    # This module imports all the others.
    importlib.import_module("workshop.render.run")
    return importlib.import_module(f"workshop.render.{name}")


def write_wide_printer(repository: Path) -> None:
    """Adds the printer `wide` to the repository, which is the test printer with a plate width of 300 mm.

    The plate keeps its length. Both nozzles reach to 300 mm in X, and the right nozzle has a maximum height of 300 mm.
    """
    (repository / "printers/wide.toml").write_text(PRINTER.replace("200", "300"))


def copy_demo_to_base(repository: Path, tmp_path_factory: pytest.TempPathFactory) -> DemoWithBase:
    """Copies the demo project into a new base folder and returns the repository, the project and the base folder."""
    root = repository.resolve()
    project = get_project(root, "demo")
    base = tmp_path_factory.mktemp("base")
    shutil.copytree(project.folder, base / "projects/demo")
    return root, project, base


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A print-workshop repository without projects, set up for the printer above, which is also the current folder."""
    # Git sets these for hooks. Inherited here, they would point the test's git commands at this repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "print-workshop"\n')
    (tmp_path / "projects").mkdir()
    (tmp_path / "private").mkdir()
    (tmp_path / "printers").mkdir()
    (tmp_path / "printers/test.toml").write_text(PRINTER)
    (tmp_path / "settings.local.toml").write_text('printer = "test"\n')
    monkeypatch.chdir(tmp_path)
    # Multiprocessing imports this when it first spawns a process. Imported into the copy of sys.modules below, its
    # functions could no longer be pickled for later processes.
    importlib.import_module("multiprocessing.popen_spawn_posix")
    # Every test has its own projects, so modules of the previous test's projects must not be reused.
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "modules", dict(sys.modules))
    return tmp_path


@pytest.fixture
def run() -> RunWorkshop:
    """A function that runs a workshop command with the given arguments and returns its result."""

    def invoke(*arguments: str) -> Result:
        return CliRunner().invoke(app, list(arguments))

    return invoke


@pytest.fixture
def add_demo(repository: Path) -> AddDemo:
    """A function that creates the project `demo` with the given code and returns its folder."""

    def add(code: str, *, extra_settings: str = "", private: bool = False) -> Path:
        folder = repository / ("private" if private else "projects") / "demo"
        (folder / "src").mkdir(parents=True)
        (folder / "project.toml").write_text(DEMO_SETTINGS + extra_settings)
        (folder / "src/demo.py").write_text(code)
        return folder

    return add


@pytest.fixture
def demo_with_base(repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory) -> DemoWithBase:
    """The repository, its demo project, and a base folder that holds the same project."""
    add_demo(LABELLED_BLOCK)
    return copy_demo_to_base(repository, tmp_path_factory)


@pytest.fixture
def sized_demo_with_base(repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory) -> DemoWithBase:
    """The repository, its parametric demo project with two examples, and a base folder that holds the same project."""
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/small.toml").write_text("width = 30\n")
    (folder / "examples/large.toml").write_text("width = 40\n")
    return copy_demo_to_base(repository, tmp_path_factory)


@pytest.fixture(scope="session")
def load_vtk_modules(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Renders once so that VTK imports its modules before the repository fixture runs.

    VTK imports them on the first render, in C, where the fixture's copy of sys.modules does not apply.
    """
    # The helpers load the CAD library, which most test files do not need.
    from render_helper import block_model, write_model

    folder = tmp_path_factory.mktemp("warm_up") / "model"
    write_model(block_model(5), folder)
    import_render("run").render_run(folder, ["iso"])
