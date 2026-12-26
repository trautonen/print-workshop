"""The helpers and pytest marks that the render tests share."""

import os
import subprocess
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Cylinder, Polygon, Pos, Rot, extrude
from conftest import import_render
from typer.testing import CliRunner

from workshop.build import output_folder
from workshop.cli import app
from workshop.model import Hardware, Model, Part
from workshop.printer import Printer, printer_for
from workshop.project import Project, Run, get_project

if TYPE_CHECKING:
    from workshop.render.comparison import Status
    from workshop.render.run import RunRenders

drawing_module = import_render("drawing")
run_module = import_render("run")

# CI installs EGL, so a missing one there is an error: the tests run and prepare_renderer stops them with a message.
NO_EGL_REASON = drawing_module.egl_problem()
RENDER_MARKS = [
    pytest.mark.skipif(NO_EGL_REASON is not None and not os.environ.get("CI"), reason=str(NO_EGL_REASON)),
    pytest.mark.usefixtures("load_vtk_modules"),
]


COMPARED_VIEWS = ["iso", "top"]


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


def interlocking_parts() -> list[Part]:
    """The parts `upright`, which has an inlay, and `sideways`, whose bodies have the same measures and vertices."""
    # A square cut along its diagonals. Opposite triangles are one part, so both parts have the same vertices.
    front = extrude(Polygon((-10, -10), (10, -10), (0, 0), align=None), 20)
    front_and_back = front + Rot(0, 0, 180) * front
    upright = Part("upright", front_and_back, inlays={"label": Pos(0, -7, 20.5) * Box(4, 4, 1)}, bodies=2)
    sideways = Part("sideways", Rot(0, 0, 90) * front_and_back, bodies=2)
    return [upright, sideways]


def statuses(renders: "RunRenders") -> "dict[str, Status]":
    return {item.part: item.status for item in renders.comparisons}


def table_rows(text: str) -> list[list[str]]:
    """The cells of each row below the header of the Markdown table in `text`."""
    _header, _separator, *rows = [line.strip("|").split("|") for line in text.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in row] for row in rows]


def table_statuses(text: str) -> dict[str, str]:
    """The status of each part in the Markdown table in `text`."""
    return {part: status for part, status, _ in table_rows(text)}


def notices(stderr: str) -> list[str]:
    """The lines that a comparison prints to stderr besides the paths of the files it wrote."""
    return [line for line in stderr.splitlines() if not line.startswith("build/")]


def named_blocks(*names: str, distance: float = 20) -> Model:
    """A row of 10 mm cubes with the given part names and `distance` between their centres, by default apart."""
    return Model(parts=[Part(name, Pos(distance * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])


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


def use_base_folder(monkeypatch: pytest.MonkeyPatch, base: Path) -> None:
    """Makes the comparison of render_runs use the base folder instead of a checkout."""
    monkeypatch.setattr(run_module, "base_checkout", lambda repository, ref: nullcontext(base))
