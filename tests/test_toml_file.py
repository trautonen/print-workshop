import re
from datetime import datetime
from pathlib import Path
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from workshop.error import WorkshopError
from workshop.filament import Filament
from workshop.toml_file import describe_validation_error, read_file


def test_names_a_file_outside_the_folder_by_its_absolute_path(tmp_path: Path):
    folder = tmp_path / "repository"
    folder.mkdir()
    file = tmp_path / "outside.toml"
    file.write_text('width = "wide"')

    with pytest.raises(WorkshopError) as error:
        read_file(folder, file, dict[str, float])

    assert str(error.value).startswith(f"{file}: width: ")


def test_names_a_file_that_is_not_utf_8(tmp_path: Path):
    (tmp_path / "latin.toml").write_bytes('name = "Jyväskylä"'.encode("latin-1"))

    with pytest.raises(WorkshopError) as error:
        read_file(tmp_path, "latin.toml", dict[str, str])

    assert str(error.value).startswith("latin.toml: ")
    assert "UTF-8" in str(error.value)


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


def test_reports_only_the_wrong_key_when_another_default_follows_from_it():
    class Tray(BaseModel):
        width: float
        depth: float = Field(default_factory=lambda data: data["width"])

    with pytest.raises(ValidationError) as error:
        Tray.model_validate({"width": "wide"})

    [line] = describe_validation_error(error.value)
    assert line.startswith("width: ")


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


def test_names_the_wrong_entry_of_a_list_by_its_number():
    class Settings(BaseModel):
        allowed_emails: list[str]

    with pytest.raises(ValidationError) as error:
        Settings.model_validate({"allowed_emails": ["someone@example.com", 1]})

    [line] = describe_validation_error(error.value)
    advice = re.split(r"\. (?=[A-Z])", line, maxsplit=1)[1]
    assert "entry 2 of allowed_emails" in advice


def test_reports_an_empty_list_as_too_short():
    class Tray(BaseModel):
        heights: list[float] = Field(min_length=1)

    with pytest.raises(ValidationError) as error:
        Tray.model_validate({"heights": []})

    [line] = describe_validation_error(error.value)
    assert line.startswith("heights: ")


def test_explains_a_plain_value_for_a_dict_as_not_a_table():
    class Fit(BaseModel):
        filament: dict[Filament, float]

    with pytest.raises(ValidationError) as error:
        Fit.model_validate({"filament": 5})

    [line] = describe_validation_error(error.value)
    assert "table" in line
    assert "dictionary" not in line
