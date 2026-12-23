import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.projects import find_clone, find_projects

SETTINGS = """\
name = "{name}"
description = "A part"
entry = "part:build"
printer = "{printer}"
nozzle_diameter = 0.4
filament = "petg"
"""

AddProject = Callable[..., Path]


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git sets these for hooks. Inherited here, they would point the test's git commands at this repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "print-workshop"\n')
    (tmp_path / "projects").mkdir()
    (tmp_path / "private").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def add_project(clone: Path) -> AddProject:
    def add(folder: str, *, name: str | None = None, printer: str = "x2d") -> Path:
        path = clone / folder
        path.mkdir(parents=True)
        (path / "project.toml").write_text(SETTINGS.format(name=name or path.name, printer=printer))
        return path

    return add


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def test_finds_the_clone_from_a_subfolder(clone: Path):
    folder = clone / "projects/a/src"
    folder.mkdir(parents=True)

    assert find_clone(folder) == clone


def test_finds_the_clone_from_inside_the_private_repository(clone: Path):
    subprocess.run(["git", "init", "--quiet", str(clone / "private")], check=True)
    (clone / "private/a").mkdir()

    assert find_clone(clone / "private/a") == clone


def test_stops_outside_a_clone(tmp_path: Path):
    with pytest.raises(WorkshopError, match="print-workshop"):
        find_clone(tmp_path)


def test_lists_public_and_private_projects(add_project: AddProject):
    add_project("projects/box")
    add_project("private/tray")

    result = run("list")

    assert result.exit_code == 0
    box, tray = sorted(result.stdout.splitlines())
    assert box.startswith("box")
    assert "private" not in box
    assert tray.startswith("tray")
    assert "private" in tray


def test_lists_the_other_projects_when_one_is_broken(add_project: AddProject):
    add_project("projects/box")
    add_project("projects/broken", printer="x9")
    (add_project("projects/unreadable") / "project.toml").write_text("name = ")

    result = run("list")

    assert result.exit_code == 1
    assert "box" in result.stdout
    assert "projects/broken/project.toml: printer: " in result.stderr
    assert "projects/unreadable/project.toml" in result.stderr


def test_rejects_a_nozzle_that_does_not_exist(add_project: AddProject):
    settings = add_project("projects/box") / "project.toml"
    settings.write_text(settings.read_text().replace("0.4", "0.5"))

    result = run("list")

    assert result.exit_code == 1
    assert "nozzle_diameter" in result.stderr
    assert "0.2, 0.4, 0.6, 0.8" in result.stderr


def test_stops_on_a_name_used_twice(clone: Path, add_project: AddProject):
    add_project("projects/a", name="box")
    add_project("private/b", name="box")

    with pytest.raises(WorkshopError) as error:
        find_projects(clone)

    assert "projects/a" in str(error.value)
    assert "private/b" in str(error.value)


def test_new_project_is_listed(clone: Path):
    created = run("new", "cable-clip", "--private")

    assert created.exit_code == 0
    assert (clone / "private/cable-clip/src/cable_clip.py").is_file()
    assert "cable-clip" in run("list").stdout


def test_new_does_not_touch_an_existing_folder(clone: Path):
    run("new", "cable-clip")
    readme = clone / "projects/cable-clip/README.md"
    readme.write_text("edited")

    result = run("new", "cable-clip")

    assert result.exit_code == 1
    assert readme.read_text() == "edited"


def test_new_rejects_a_name_used_by_the_other_kind_of_project(clone: Path, add_project: AddProject):
    add_project("private/box")

    result = run("new", "box")

    assert result.exit_code == 1
    assert not (clone / "projects/box").exists()


@pytest.mark.parametrize("name", ["Cable_Clip", "../x", "class"])
def test_new_rejects_a_bad_name(clone: Path, name: str):
    before = sorted(clone.rglob("*"))

    assert run("new", name).exit_code == 1
    assert sorted(clone.rglob("*")) == before


def test_new_private_needs_the_private_folder(clone: Path):
    (clone / "private").rmdir()

    result = run("new", "cable-clip", "--private")

    assert result.exit_code == 1
    assert "private/" in result.stderr
