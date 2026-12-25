import re
import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from typer.testing import CliRunner

from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.filament import Filament
from workshop.projects import describe_validation_error, find_projects, find_repository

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


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def test_finds_the_repository_from_a_subfolder(repository: Path):
    folder = repository / "projects/a/src"
    folder.mkdir(parents=True)

    assert find_repository(folder) == repository


def test_finds_the_repository_from_inside_the_private_repository(repository: Path):
    subprocess.run(["git", "init", "--quiet", str(repository / "private")], check=True)
    (repository / "private/a").mkdir()

    assert find_repository(repository / "private/a") == repository


def test_stops_outside_the_repository(tmp_path: Path):
    with pytest.raises(WorkshopError):
        find_repository(tmp_path)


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


def test_new_project_is_listed(repository: Path):
    created = run("new", "cable-clip", "--private")

    assert created.exit_code == 0
    assert (repository / "private/cable-clip/src/cable_clip/assembly.py").is_file()
    assert "cable-clip" in run("list").stdout


def test_new_does_not_touch_an_existing_folder(repository: Path):
    run("new", "cable-clip")
    readme = repository / "projects/cable-clip/README.md"
    readme.write_text("edited")

    result = run("new", "cable-clip")

    assert result.exit_code == 1
    assert readme.read_text() == "edited"


def test_new_rejects_a_name_used_by_the_other_kind_of_project(repository: Path, add_project: AddProject):
    add_project("private/box")

    result = run("new", "box")

    assert result.exit_code == 1
    assert not (repository / "projects/box").exists()


@pytest.mark.parametrize("name", ["Cable_Clip", "../x", "class"])
def test_new_rejects_a_bad_name(repository: Path, name: str):
    before = sorted(repository.rglob("*"))

    assert run("new", name).exit_code == 1
    assert sorted(repository.rglob("*")) == before


def test_new_private_needs_the_private_folder(repository: Path):
    (repository / "private").rmdir()

    result = run("new", "cable-clip", "--private")

    assert result.exit_code == 1
    assert not (repository / "private").exists()


def test_shows_a_validator_message_as_it_was_raised():
    class Box(BaseModel):
        wall: float

        @field_validator("wall")
        @classmethod
        def check_wall(cls, wall: float) -> float:
            if wall <= 0:
                raise ValueError("wall must be thicker than 0. Set a positive wall")
            return wall

    class Grid(BaseModel):
        boxes: list[Box]

        @model_validator(mode="after")
        def check_boxes(self) -> "Grid":
            if not self.boxes:
                raise ValueError("grid has no boxes. Add at least one box")
            return self

    with pytest.raises(ValidationError) as wrong_wall:
        Grid.model_validate({"boxes": [{"wall": 1}, {"wall": 0}]})
    with pytest.raises(ValidationError) as no_boxes:
        Grid.model_validate({"boxes": []})

    assert describe_validation_error(wrong_wall.value) == [
        "boxes 2: wall: wall must be thicker than 0. Set a positive wall"
    ]
    assert describe_validation_error(no_boxes.value) == ["grid has no boxes. Add at least one box"]


def test_says_what_is_wrong_and_what_to_change_for_a_pydantic_error():
    class Shelf(BaseModel):
        model_config = ConfigDict(extra="forbid")
        width: float = Field(gt=0)
        depth: float
        style: Literal["inlay", "insert"]
        shelves: int
        built: datetime

    with pytest.raises(ValidationError) as error:
        Shelf.model_validate({"width": 0, "style": "glued", "shelves": "two", "built": "x", "colour": "red"})

    lines = describe_validation_error(error.value)
    places = [line.split(": ", 1)[0] for line in lines]
    messages = [line.split(": ", 1)[1] for line in lines]
    assert sorted(places) == ["built", "colour", "depth", "shelves", "style", "width"]
    for message in messages:
        assert message[0].islower()
        assert re.search(r"\. [A-Z]", message)
        assert not message.endswith(".")
    assert "colour" in messages[places.index("colour")]


def test_lists_the_choices_as_bare_values():
    class Tray(BaseModel):
        style: Literal["inlay", "insert", "glued"]
        filament: Filament

    with pytest.raises(ValidationError) as error:
        Tray.model_validate({"style": "taped", "filament": "wood"})

    style, filament = describe_validation_error(error.value)
    assert "inlay, insert, glued" in style
    assert "pla, petg" in filament
    for line in (style, filament):
        assert "'" not in line
        assert " or " not in line


def test_shows_a_float_bound_without_a_fractional_part():
    class Tray(BaseModel):
        width: float = Field(gt=0.0)

    with pytest.raises(ValidationError) as error:
        Tray.model_validate({"width": -1})

    [line] = describe_validation_error(error.value)
    assert " 0" in line
    assert "0.0" not in line


def test_asks_for_the_missing_entry_of_a_fixed_length_list_and_not_for_the_key():
    class Tray(BaseModel):
        area: tuple[float, float]

    with pytest.raises(ValidationError) as error:
        Tray.model_validate({"area": [160]})

    [line] = describe_validation_error(error.value)
    assert line.startswith("area 2: ")
    assert "key" not in line
    change = re.split(r"\. (?=[A-Z])", line.removeprefix("area 2: "), maxsplit=1)[1]
    assert re.search(r"\b2\b", change)
    assert "None" not in line


def test_names_a_wrong_dict_key_without_the_pydantic_marker():
    class Fit(BaseModel):
        filament: dict[Filament, float]

    with pytest.raises(ValidationError) as error:
        Fit.model_validate({"filament": {"wood": 0.1}})

    [line] = describe_validation_error(error.value)
    assert line.startswith("filament: wood: ")
    assert "[key]" not in line
    assert "pla, petg" in line
