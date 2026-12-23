import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.hardware import catalogue_for, load_catalogue
from workshop.projects import Filament

REPOSITORY_HARDWARE = Path(__file__).parents[1] / "hardware"

FITS = """\
[push_together]
clearance_per_side = 0.10
use_for = "Parts that stay together."
[push_together.filament]
petg = 0.12

[hinge]
clearance_per_side = 0.25
use_for = "The gap between hinge knuckles."

[screw_head_recess]
clearance_per_side = 0.30
use_for = "The recess that a screw head sits in."
"""

STOCK = """\
[[screw]]
type = "machine-button"
diameter = {diameter}
lengths = [12, 14, 18]
"""


@pytest.fixture
def hardware(clone: Path) -> Path:
    """The screws of this repository with the fits above, and no list of owned lengths."""
    folder = clone / "hardware"
    folder.mkdir()
    shutil.copy(REPOSITORY_HARDWARE / "screws.toml", folder)
    (folder / "fits.toml").write_text(FITS)
    return folder


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def test_fitted_adds_the_clearance_on_both_sides(hardware: Path):
    catalogue = load_catalogue(hardware, Filament.PLA)
    assert catalogue.fitted(5.7, "screw_head_recess") == pytest.approx(6.3)


def test_a_filament_overrides_only_its_own_fit(hardware: Path):
    pla, petg = load_catalogue(hardware, Filament.PLA), load_catalogue(hardware, Filament.PETG)
    assert (pla.clearance("push_together"), petg.clearance("push_together")) == (0.10, 0.12)
    assert pla.clearance("hinge") == petg.clearance("hinge") == 0.25


def test_an_unknown_fit_lists_the_valid_names(hardware: Path):
    with pytest.raises(WorkshopError, match=r"snug.*push_together"):
        load_catalogue(hardware, Filament.PLA).clearance("snug")


def test_an_unknown_type_lists_the_valid_types(hardware: Path):
    with pytest.raises(WorkshopError, match=r"machine-socket.*machine-button, machine-cylinder, wood-countersunk"):
        load_catalogue(hardware, Filament.PLA).screw("machine-socket", diameter=3, length=12)


def test_an_unknown_diameter_lists_the_valid_diameters(hardware: Path):
    with pytest.raises(WorkshopError, match=r"machine-button.*6.*3, 4, 5"):
        load_catalogue(hardware, Filament.PLA).screw("machine-button", diameter=6, length=12)


def test_stops_for_a_length_the_owner_does_not_have(hardware: Path):
    (hardware / "stock.local.toml").write_text(STOCK.format(diameter=3.0))
    with pytest.raises(WorkshopError, match=r"3 x 16.*12, 14, 18"):
        load_catalogue(hardware, Filament.PLA).screw("machine-button", diameter=3, length=16)


def test_stops_for_a_screw_missing_from_the_owned_lengths(hardware: Path):
    (hardware / "stock.local.toml").write_text(STOCK.format(diameter=3.0))
    with pytest.raises(WorkshopError, match=r"machine-button 5 x 12.*none"):
        load_catalogue(hardware, Filament.PLA).screw("machine-button", diameter=5, length=12)


def test_skips_the_length_check_without_the_local_file(hardware: Path):
    screw = load_catalogue(hardware, Filament.PLA).screw("machine-button", diameter=3, length=16)
    assert (screw.length, screw.head_diameter, screw.head_height) == (16, 5.7, 1.65)


def test_calculates_the_height_of_a_countersunk_head(hardware: Path):
    screw = load_catalogue(hardware, Filament.PLA).screw("wood-countersunk", diameter=3, length=16)
    assert screw.head_height == pytest.approx(1.25)


def test_stock_for_an_unknown_screw_is_an_error(hardware: Path):
    (hardware / "stock.local.toml").write_text(STOCK.format(diameter=33.0))
    with pytest.raises(WorkshopError, match=r"stock\.local\.toml.*machine-button.*33"):
        load_catalogue(hardware, Filament.PLA)


def test_two_sizes_for_one_screw_are_an_error(hardware: Path):
    screws = (hardware / "screws.toml").read_text()
    (hardware / "screws.toml").write_text(screws.replace("diameter = 4.0", "diameter = 3.0", 1))
    with pytest.raises(WorkshopError, match=r"machine-button 3 is listed twice"):
        load_catalogue(hardware, Filament.PLA)


def test_a_countersunk_head_needs_an_angle(hardware: Path):
    screws = (hardware / "screws.toml").read_text()
    (hardware / "screws.toml").write_text(screws.replace("head_angle = 90.0\n", ""))
    with pytest.raises(WorkshopError, match=r"screws\.toml: screw 5: .*head_angle"):
        load_catalogue(hardware, Filament.PLA)


def test_a_fit_needs_a_description(hardware: Path):
    (hardware / "fits.toml").write_text("[hinge]\nclearance_per_side = 0.25\n")
    result = run("hardware", "check")
    assert result.exit_code == 1
    assert "hinge: use_for" in result.output


def test_a_project_gets_the_clearances_of_its_filament(hardware: Path):
    folder = hardware.parent / "projects/lid"
    (folder / "src/lid").mkdir(parents=True)
    (folder / "project.toml").write_text(
        'name = "lid"\ndescription = "A lid"\nentry = "lid:build"\n'
        'printer = "x2d"\nnozzle_diameter = 0.4\nfilament = "petg"\n'
    )
    assert catalogue_for(str(folder / "src/lid/parameters.py")).clearance("push_together") == 0.12


def test_fits_command_prints_json(hardware: Path):
    result = run("fits", "--json")
    assert result.exit_code == 0
    fits = json.loads(result.output)
    assert [fit["name"] for fit in fits] == ["push_together", "hinge", "screw_head_recess"]
    assert all(fit["use_for"] and fit["clearance_per_side"] for fit in fits)


def test_the_repository_files_are_valid():
    load_catalogue(REPOSITORY_HARDWARE, Filament.PLA)
