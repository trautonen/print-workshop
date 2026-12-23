from pathlib import Path

import pytest

from workshop.build import build_model
from workshop.errors import WorkshopError
from workshop.projects import find_clone, get_project

GRIDFINITY = get_project(find_clone(Path(__file__).parent), "gridfinity")
BASE = "[base]\ndrawer = [100, 100]\n"
PLAIN_BOX = "[[box]]\nsize = [1, 1, 5]\n"


def error_for(folder: Path, config: str) -> str:
    path = folder / "drawer.toml"
    path.write_text(config)
    with pytest.raises(WorkshopError) as error:
        build_model(GRIDFINITY, path)
    return str(error.value)


def test_names_the_box_and_the_misspelled_key(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + PLAIN_BOX + "stacking_lp = false\n")

    assert "box 2: stacking_lp" in message


def test_rejects_a_wall_outside_the_limits(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + "wall = 0.4\n")

    assert "box 1: wall" in message
    assert "0.8" in message


def test_rejects_a_drawer_smaller_than_one_cell(tmp_path: Path):
    message = error_for(tmp_path, "[base]\ndrawer = [42, 100]\n")

    assert "drawer" in message
    assert "42.5" in message


def test_rejects_a_box_too_low_for_its_shelf(tmp_path: Path):
    message = error_for(tmp_path, BASE + '[[box]]\nsize = [1, 1, 3]\nlabel = "M3"\n')

    assert "at least 4 height units" in message


def test_rejects_a_label_wider_than_its_box(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + f'label = "{"W" * 40}"\n')

    assert "Shorten the label" in message


def test_rejects_an_unknown_symbol(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + 'label = "{bolt} M3"\n')

    assert "{bolt}" in message
    assert all(symbol in message for symbol in ("{screw", "{nut}", "{washer}"))


def test_rejects_a_box_without_room_for_its_floor(tmp_path: Path):
    message = error_for(tmp_path, BASE + "[[box]]\nsize = [1, 1, 1]\n")

    assert "box 1" in message
    assert "at least 2 height units" in message


def test_rejects_a_shelf_too_shallow_for_a_label_insert(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + 'label_shelf = true\nlabel_style = "insert"\nshelf_depth = 4\n')

    assert "box 1" in message
    assert "deeper shelf_depth" in message


def test_rejects_a_shelf_deeper_than_its_box(tmp_path: Path):
    message = error_for(tmp_path, BASE + "[[box]]\nsize = [1, 1, 9]\nlabel_shelf = true\nshelf_depth = 45\n")

    assert "box 1" in message
    assert "smaller shelf_depth" in message


def test_rejects_a_label_without_a_shelf(tmp_path: Path):
    message = error_for(tmp_path, BASE + PLAIN_BOX + 'label = "M3"\nlabel_shelf = false\n')

    assert "box 1" in message
    assert "label_shelf" in message
