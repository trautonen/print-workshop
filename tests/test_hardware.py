import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workshop.cli import app
from workshop.error import WorkshopError
from workshop.filament import Filament
from workshop.hardware import catalogue_for, load_catalogue

SIZES = """\
[[screw]]
type = "machine"
diameter = 3.0
head = "button"
head_diameter = 5.0
head_height = 2.0
dimensions_from = "standard"

[[screw]]
type = "machine"
diameter = 5.0
head = "button"
head_diameter = 9.0
head_height = 3.0
dimensions_from = "standard"

[[screw]]
type = "wood"
diameter = 4.0
head = "countersunk"
head_diameter = 8.0
head_angle = 90.0
dimensions_from = "measured"
"""

FITS = """\
[tight]
clearance_per_side = 0.1
use_for = "Parts that stay together."
[tight.filament]
petg = 0.2

[loose]
clearance_per_side = 0.4
use_for = "Parts that move."
"""

STOCK = """\
[[screw]]
type = "machine"
diameter = {diameter}
lengths = [12, 18]
"""


@pytest.fixture
def hardware(repository: Path) -> Path:
    """The hardware folder of the test's repository, without a list of owned lengths."""
    folder = repository / "hardware"
    folder.mkdir()
    (folder / "sizes.toml").write_text(SIZES)
    (folder / "fits.toml").write_text(FITS)
    return folder


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def test_the_clearance_is_added_on_both_sides(repository: Path, hardware: Path):
    assert load_catalogue(repository, Filament.PLA).fitted(5, "loose") == pytest.approx(5.8)


def test_a_filament_overrides_only_the_fits_that_name_it(repository: Path, hardware: Path):
    module = str(repository / "projects/lid/src/lid.py")
    pla, petg = catalogue_for(module, Filament.PLA), catalogue_for(module, Filament.PETG)
    assert (pla.clearance("tight"), petg.clearance("tight")) == (0.1, 0.2)
    assert petg.clearance("loose") == 0.4


def test_an_unknown_name_lists_the_known_ones(repository: Path, hardware: Path):
    catalogue = load_catalogue(repository, Filament.PLA)
    with pytest.raises(WorkshopError, match=r"snug.*tight, loose"):
        catalogue.clearance("snug")
    with pytest.raises(WorkshopError, match=r"plastic.*machine, wood"):
        catalogue.screw("plastic", diameter=3, length=12)
    with pytest.raises(WorkshopError, match=r"machine.*6.*3, 5"):
        catalogue.screw("machine", diameter=6, length=12)


def test_only_owned_lengths_are_allowed(repository: Path, hardware: Path):
    (hardware / "stock.local.toml").write_text(STOCK.format(diameter=3))
    catalogue = load_catalogue(repository, Filament.PLA)
    assert catalogue.screw("machine", diameter=3, length=12).length == 12
    with pytest.raises(WorkshopError, match=r"3 x 16.*12, 18"):
        catalogue.screw("machine", diameter=3, length=16)
    with pytest.raises(WorkshopError, match=r"5 x 12.*none"):
        catalogue.screw("machine", diameter=5, length=12)


def test_every_length_is_allowed_without_a_list_of_owned_lengths(repository: Path, hardware: Path):
    assert load_catalogue(repository, Filament.PLA).screw("machine", diameter=3, length=16).length == 16


def test_the_height_of_a_countersunk_head_follows_from_its_angle(repository: Path, hardware: Path):
    screw = load_catalogue(repository, Filament.PLA).screw("wood", diameter=4, length=16)
    assert screw.head_height == pytest.approx(2)


def test_an_owned_length_of_an_unknown_screw_is_an_error(repository: Path, hardware: Path):
    (hardware / "stock.local.toml").write_text(STOCK.format(diameter=33))
    with pytest.raises(WorkshopError, match=r"stock\.local\.toml.*machine 33"):
        load_catalogue(repository, Filament.PLA)


def test_a_wrong_file_is_reported_with_the_entry(repository: Path, hardware: Path):
    (hardware / "sizes.toml").write_text(SIZES.replace("head_angle = 90.0\n", ""))
    (hardware / "fits.toml").write_text("[loose]\nclearance_per_side = 0.4\n")
    result = run("hardware", "check")
    assert result.exit_code == 1
    assert "hardware/sizes.toml: screw 3: " in result.output
    result = run("hardware", "fits")
    assert result.exit_code == 1
    assert "hardware/fits.toml: loose: use_for" in result.output


def test_an_infinite_clearance_for_one_filament_is_refused(repository: Path, hardware: Path):
    (hardware / "fits.toml").write_text(FITS.replace("petg = 0.2", "petg = inf"))
    with pytest.raises(WorkshopError, match=r"hardware/fits\.toml: tight: filament: petg: "):
        load_catalogue(repository, Filament.PLA)


def test_two_sizes_for_one_screw_are_an_error(repository: Path, hardware: Path):
    (hardware / "sizes.toml").write_text(SIZES.replace("diameter = 5.0\nhead =", "diameter = 3.0\nhead ="))
    with pytest.raises(WorkshopError, match="machine 3 is listed twice"):
        load_catalogue(repository, Filament.PLA)


def test_fits_as_json_say_when_to_use_them(hardware: Path):
    fits = json.loads(run("hardware", "fits", "--json").output)
    assert [(fit["name"], fit["use_for"]) for fit in fits] == [
        ("tight", "Parts that stay together."),
        ("loose", "Parts that move."),
    ]
