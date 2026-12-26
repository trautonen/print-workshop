import importlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from itertools import pairwise
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, TypedDict, Unpack

import pytest

from workshop import process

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

AddDemo = Callable[..., Path]


class GhOptions(TypedDict):
    """The options that a gh command is started with."""

    cwd: Path
    env: Mapping[str, str]
    input: bytes | None
    capture_output: object
    check: object


class FakeGh:
    """A stand-in for gh that answers commands for pull request 14 and never reaches GitHub.

    `pr edit` replaces the body and keeps the attached paths. A command that starts with the words in `failing` exits
    with 1 and writes `error` to stderr. The working folder and the environment of each command are appended to
    `folders` and `environments`.
    """

    error = "gh reports a problem"

    def __init__(
        self, body: str = "", *, state: str = "OPEN", version: str = "2.108.0", failing: str | None = None
    ) -> None:
        self.body = body
        self.state = state
        self.version = version
        self.failing = failing
        self.commands: list[str] = []
        self.folders: list[Path] = []
        self.environments: list[Mapping[str, str]] = []
        self.attached: list[str] = []

    def run(self, command: Sequence[str], **options: Unpack[GhOptions]) -> "subprocess.CompletedProcess[bytes]":
        words = " ".join(command[1:])
        self.commands.append(words)
        self.folders.append(options["cwd"])
        self.environments.append(options["env"])
        if self.failing is not None and words.startswith(self.failing):
            return subprocess.CompletedProcess(command, 1, stdout=b"", stderr=self.error.encode())
        output = ""
        if words == "--version":
            output = f"gh version {self.version} (2026-12-16)\n"
        elif words.startswith("pr view"):
            output = json.dumps({"number": 14, "body": self.body, "state": self.state})
        elif words.startswith("pr edit 14 --body-file -"):
            self.body = (options["input"] or b"").decode()
            self.attached = [path for flag, path in pairwise(command) if flag == "--attach"]
        return subprocess.CompletedProcess(command, 0, stdout=output.encode(), stderr=b"")


def install_stand_ins(
    monkeypatch: pytest.MonkeyPatch, *, gh: FakeGh | None = None, uv: SimpleNamespace | None = None
) -> None:
    """Makes `workshop.process` start the stand-ins in place of gh and uv.

    git runs for real. A gh or uv command without a stand-in fails the test.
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


def import_render() -> ModuleType:
    """The render module. Without the render extra, the calling test or module is skipped, but fails in CI.

    Call it before the repository fixture replaces sys.modules with a copy.
    """
    # CI installs the render extra, so the import below fails there when the extra is missing.
    if not os.environ.get("CI"):
        pytest.importorskip("pyvista", reason="needs the render extra: uv sync --extra render")
    return importlib.import_module("workshop.render")


def write_wide_printer(repository: Path) -> None:
    """Adds the printer `wide` to the repository, which is the test printer with a plate width of 300 mm.

    The plate keeps its length. Both nozzles reach to 300 mm in X, and the right nozzle has a maximum height of 300 mm.
    """
    (repository / "printers/wide.toml").write_text(PRINTER.replace("200", "300"))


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
    # Every test has its own projects, so modules of the previous test's projects must not be reused.
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "modules", dict(sys.modules))
    return tmp_path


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
