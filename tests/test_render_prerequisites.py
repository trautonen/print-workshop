import ctypes
import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from conftest import AddDemo
from typer.testing import CliRunner

from workshop.cli import app
from workshop.errors import WorkshopError

BLOCK = """\
from build123d import Box
from workshop.model import Model, Part

def build() -> Model:
    return Model(parts=[Part("block", Box(20, 10, 5))])
"""


@pytest.fixture(scope="module")
def render() -> ModuleType:
    """The render module, imported before the repository fixture replaces sys.modules with a copy."""
    pytest.importorskip("pyvista", reason="needs the render extra: uv sync --extra render")
    return importlib.import_module("workshop.render")


def test_importing_the_renderer_without_pyvista_raises_a_workshop_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(sys.modules, "pyvista", None)
    monkeypatch.delitem(sys.modules, "workshop.render", raising=False)

    with pytest.raises(WorkshopError):
        importlib.import_module("workshop.render")


def test_render_stops_before_it_writes_anything_when_egl_has_a_problem(
    render: ModuleType, repository: Path, add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch
):
    add_demo(BLOCK)
    monkeypatch.setattr(render, "egl_problem", lambda: "there is a problem")

    result = CliRunner().invoke(app, ["render", "demo"])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()


def test_preparing_the_renderer_raises_a_workshop_error_when_the_egl_library_cannot_be_loaded(
    render: ModuleType, monkeypatch: pytest.MonkeyPatch
):
    def fail_to_load(name: str) -> None:
        raise OSError(f"{name}: cannot open shared object file")

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(ctypes, "CDLL", fail_to_load)

    with pytest.raises(WorkshopError):
        render.prepare_renderer()


def test_preparing_the_renderer_raises_a_workshop_error_when_egl_returns_no_display(
    render: ModuleType, monkeypatch: pytest.MonkeyPatch
):
    def no_display(_native_display: object) -> None:
        return None

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(ctypes, "CDLL", lambda _name: SimpleNamespace(eglGetDisplay=no_display))

    with pytest.raises(WorkshopError):
        render.prepare_renderer()
