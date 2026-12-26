"""The helpers and pytest marks that the render tests share."""

import os
import subprocess
from collections.abc import Sequence
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Cylinder, Pos
from conftest import import_render
from typer.testing import CliRunner

from workshop.build import output_folder
from workshop.cli import app
from workshop.model import Hardware, Model, Part
from workshop.project import Project, Run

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


def fake_build_process(project: Project, *, model: Model) -> SimpleNamespace:
    """A stand-in for uv that writes the steps of `model` instead of building and exits with 0.

    The files go into the output folder of the config file after `--config`, or into the folder without a config when
    the command names none. A real base build would sync a uv environment in the checkout.
    """

    def run(command: Sequence[str], *, cwd: Path, **_: object) -> "subprocess.CompletedProcess[bytes]":
        config_file = Path(command[command.index("--config") + 1]) if "--config" in command else None
        write_model(model, output_folder(cwd, Run(project, config_file)))
        return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

    return SimpleNamespace(run=run)


def use_base_folder(monkeypatch: pytest.MonkeyPatch, base: Path) -> None:
    """Makes the comparison of render_runs use the base folder instead of a checkout."""
    monkeypatch.setattr(run_module, "base_checkout", lambda repository, ref: nullcontext(base))
