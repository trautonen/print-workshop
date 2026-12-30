from pathlib import Path

import pytest
from build123d import Box
from conftest import RunWorkshop

from workshop.check import Level, part_results
from workshop.error import WorkshopError
from workshop.mesh import mesh_part
from workshop.model import Part
from workshop.printer import Printer, load_printer, printer_for

REPOSITORY = Path(__file__).parents[1]
SMALL_PRINTER = """\
name = "Small"

[plate]
width = 50
length = 50

[[nozzle]]
name = "only"
reach_x = [0, 50]
reach_y = [0, 50]
max_height = 50
"""


@pytest.mark.parametrize(
    ("size", "level"),
    [
        ((180, 150, 180), None),
        ((150, 180, 180), None),  # Fits when turned by 90 degrees.
        ((190, 100, 100), Level.WARNING),
        ((190, 100, 190), Level.PROBLEM),  # Too wide for the right nozzle and too high for the left one.
    ],
)
def test_a_part_is_compared_with_every_nozzle(repository: Path, size: tuple[float, float, float], level: Level | None):
    printer = load_printer(repository, "test")

    results = part_results(mesh_part(Part("block", Box(*size))), printer)

    assert [result.level for result in results] == ([] if level is None else [level])


def test_a_warning_names_the_nozzle_that_fits(repository: Path):
    [result] = part_results(mesh_part(Part("block", Box(190, 100, 100))), load_printer(repository, "test"))

    assert "left" in result.message
    assert "right" not in result.message


def test_a_project_overrides_the_printer(repository: Path):
    (repository / "printers/small.toml").write_text(SMALL_PRINTER)
    folder = repository / "projects/box"
    folder.mkdir()

    assert printer_for(repository, folder).name == "Test Printer"

    (folder / "settings.local.toml").write_text('printer = "small"\n')
    assert printer_for(repository, folder).name == "Small"


@pytest.mark.parametrize("command", ["build", "check"])
def test_stops_when_no_printer_is_set(repository: Path, command: str, run: RunWorkshop):
    run("new", "cable-clip")
    (repository / "settings.local.toml").unlink()

    result = run(command, "cable-clip")

    assert result.exit_code == 1
    assert "settings.local.toml" in result.stderr
    assert not (repository / "build").exists()


@pytest.mark.parametrize("command", ["build", "check"])
@pytest.mark.parametrize("settings_folder", ["repository", "project", None])
def test_the_printer_option_overrides_every_local_settings_file(
    repository: Path, command: str, settings_folder: str | None, run: RunWorkshop
):
    # The template's bracket is 40 mm wide, so it does not fit the tiny printer and does fit the test printer.
    (repository / "printers/tiny.toml").write_text(SMALL_PRINTER.replace("50", "10"))
    run("new", "cable-clip")
    (repository / "settings.local.toml").unlink()
    if settings_folder is not None:
        folder = repository if settings_folder == "repository" else repository / "projects/cable-clip"
        (folder / "settings.local.toml").write_text('printer = "tiny"\n')

    assert run(command, "cable-clip", "--printer", "test").exit_code == 0
    assert run(command, "cable-clip", "--printer", "tiny").exit_code == 1


def test_an_unknown_printer_lists_the_known_ones(repository: Path):
    (repository / "settings.local.toml").write_text('printer = "prusa"\n')

    with pytest.raises(WorkshopError, match=r"\btest\b"):
        printer_for(repository, repository / "projects/box")


def test_an_unknown_printer_option_lists_the_known_ones_despite_valid_local_settings(repository: Path):
    (repository / "settings.local.toml").write_text('printer = "test"\n')

    with pytest.raises(WorkshopError, match=r"\btest\b"):
        printer_for(repository, repository / "projects/box", "prusa")


def test_a_wrong_printer_file_names_the_field(repository: Path):
    (repository / "printers/test.toml").write_text(SMALL_PRINTER.replace("max_height = 50", ""))

    with pytest.raises(WorkshopError, match=r"test\.toml.*max_height"):
        load_printer(repository, "test")


@pytest.mark.parametrize("reach", ["reach_x = [10, 60]", "reach_x = [-10, 50]", "reach_x = [50, 10]"])
def test_rejects_a_reach_that_is_not_on_the_plate(repository: Path, reach: str):
    (repository / "printers/test.toml").write_text(SMALL_PRINTER.replace("reach_x = [0, 50]", reach))

    with pytest.raises(WorkshopError, match="reach_x"):
        load_printer(repository, "test")


def test_reports_an_infinite_height_as_the_only_error(repository: Path):
    (repository / "printers/test.toml").write_text(SMALL_PRINTER.replace("max_height = 50", "max_height = inf"))

    with pytest.raises(WorkshopError) as error:
        load_printer(repository, "test")

    [line] = str(error.value).splitlines()
    assert line.startswith("printers/test.toml: nozzle 1: max_height: ")


def printer_with_processes(repository: Path, *layer_heights: float) -> Printer:
    entries = "".join(
        f'[[slicer_profile.process]]\nlayer_height = {height}\nname = "{height} mm"\n' for height in layer_heights
    )
    profile = '[slicer_profile]\nmachine = "machine"\nplate = "Textured PEI Plate"\nfilament = {pla = "filament"}\n'
    (repository / "printers/test.toml").write_text(SMALL_PRINTER + profile + entries)
    return load_printer(repository, "test")


@pytest.mark.parametrize(("layer_height", "selected"), [(0.12, 0.12), (0.19, 0.2), (0.1, 0.08)])
def test_the_closest_process_profile_is_selected(repository: Path, layer_height: float, selected: float):
    profile = printer_with_processes(repository, 0.2, 0.12, 0.08).slicer_profile

    assert profile is not None
    assert profile.closest_process(layer_height).layer_height == selected


def test_rejects_two_process_profiles_of_one_layer_height(repository: Path):
    with pytest.raises(WorkshopError, match="slicer_profile"):
        printer_with_processes(repository, 0.2, 0.12, 0.2)


def test_the_printers_in_the_repository_are_valid():
    files = list((REPOSITORY / "printers").glob("*.toml"))

    assert files
    for file in files:
        load_printer(REPOSITORY, file.stem)
