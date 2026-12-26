import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import RunWorkshop

from workshop.error import WorkshopError
from workshop.project import find_projects, find_repository

SETTINGS = """\
name = "{name}"
description = "A part"
entry = "part:build"
"""

AddProject = Callable[..., Path]


@pytest.fixture
def add_project(repository: Path) -> AddProject:
    def add(folder: str, *, name: str | None = None) -> Path:
        path = repository / folder
        path.mkdir(parents=True)
        (path / "project.toml").write_text(SETTINGS.format(name=name or path.name))
        return path

    return add


def test_finds_the_repository_from_a_subfolder(repository: Path):
    folder = repository / "projects/a/src"
    folder.mkdir(parents=True)

    assert find_repository(folder) == repository


def test_passes_a_folder_whose_project_value_is_not_a_table(repository: Path):
    folder = repository / "projects/a"
    folder.mkdir(parents=True)
    (folder / "pyproject.toml").write_text('project = "x"\n')

    assert find_repository(folder) == repository


def test_finds_the_repository_from_inside_the_private_repository(repository: Path):
    subprocess.run(["git", "init", "--quiet", str(repository / "private")], check=True)
    (repository / "private/a").mkdir()

    assert find_repository(repository / "private/a") == repository


def test_stops_outside_the_repository(tmp_path: Path):
    with pytest.raises(WorkshopError):
        find_repository(tmp_path)


def test_lists_public_and_private_projects(add_project: AddProject, run: RunWorkshop):
    add_project("projects/box")
    add_project("private/tray")

    result = run("list")

    assert result.exit_code == 0
    box, tray = sorted(result.stdout.splitlines())
    assert box.startswith("box")
    assert "private" not in box
    assert tray.startswith("tray")
    assert "private" in tray


def test_lists_the_other_projects_when_one_is_broken(add_project: AddProject, run: RunWorkshop):
    add_project("projects/box")
    broken = add_project("projects/broken") / "project.toml"
    broken.write_text(broken.read_text() + "colour = 1\n")
    (add_project("projects/unreadable") / "project.toml").write_text("name = ")

    result = run("list")

    assert result.exit_code == 1
    assert "box" in result.stdout
    assert "projects/broken/project.toml" in result.stderr
    assert "colour" in result.stderr
    assert "projects/unreadable/project.toml" in result.stderr


def test_stops_on_a_name_used_twice(repository: Path, add_project: AddProject):
    add_project("projects/a", name="box")
    add_project("private/b", name="box")

    with pytest.raises(WorkshopError) as error:
        find_projects(repository)

    assert "projects/a" in str(error.value)
    assert "private/b" in str(error.value)


def test_new_project_is_listed(repository: Path, run: RunWorkshop):
    created = run("new", "cable-clip", "--private")

    assert created.exit_code == 0
    assert (repository / "private/cable-clip/src/cable_clip/assembly.py").is_file()
    assert "cable-clip" in run("list").stdout


def test_new_does_not_touch_an_existing_folder(repository: Path, run: RunWorkshop):
    run("new", "cable-clip")
    readme = repository / "projects/cable-clip/README.md"
    readme.write_text("edited")

    result = run("new", "cable-clip")

    assert result.exit_code == 1
    assert readme.read_text() == "edited"


def test_new_rejects_a_name_used_by_the_other_kind_of_project(
    repository: Path, add_project: AddProject, run: RunWorkshop
):
    add_project("private/box")

    result = run("new", "box")

    assert result.exit_code == 1
    assert not (repository / "projects/box").exists()


@pytest.mark.parametrize("name", ["Cable_Clip", "../x", "class"])
def test_new_rejects_a_bad_name(repository: Path, name: str, run: RunWorkshop):
    before = sorted(repository.rglob("*"))

    assert run("new", name).exit_code == 1
    assert sorted(repository.rglob("*")) == before


def test_new_private_needs_the_private_folder(repository: Path, run: RunWorkshop):
    (repository / "private").rmdir()

    result = run("new", "cable-clip", "--private")

    assert result.exit_code == 1
    assert not (repository / "private").exists()
