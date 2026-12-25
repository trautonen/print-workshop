import re
from dataclasses import replace
from pathlib import Path

import pytest
from build123d import Box, Location, Pos, import_step
from build123d.topology import Shape
from typer.testing import CliRunner

from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.filament import Filament
from workshop.hardware import Catalogue, load_catalogue
from workshop.joint_checks import check_joints
from workshop.joints import Joint, NutTrap
from workshop.model import Hardware, Model, Part

SIZES = """\
[[screw]]
type = "machine"
diameter = 3.0
head = "button"
head_diameter = 6.0
head_height = 2.0
dimensions_from = "standard"

[[screw]]
type = "wood"
diameter = 3.0
head = "countersunk"
head_diameter = 6.0
head_angle = 90.0
pilot_diameter = 2.0
dimensions_from = "standard"

[[nut]]
diameter = 3.0
across_flats = 5.5
thickness = 2.5
dimensions_from = "standard"

[[nut]]
diameter = 4.0
across_flats = 7.0
thickness = 3.0
dimensions_from = "standard"

[[washer]]
diameter = 3.0
inner_diameter = 3.2
outer_diameter = 7.0
thickness = 0.5
dimensions_from = "standard"
"""

FITS = """\
[screw_hole]
clearance_per_side = 0.2
use_for = "Screws."

[screw_head_recess]
clearance_per_side = 0.3
use_for = "Screw heads."

[nut_pocket]
clearance_per_side = 0.1
use_for = "Nuts."
"""

PROJECT = """\
from build123d import Box, Location, Pos

from workshop.filament import Filament
from workshop.hardware import catalogue_for
from workshop.joints import Joint, NutTrap
from workshop.model import Model, Part

HARDWARE = catalogue_for(__file__, Filament.PLA)


def build() -> Model:
    joint = Joint(
        "corner", HARDWARE, HARDWARE.screw("machine", diameter=3, length={length}), Location(), "lid", "body",
        nut_trap=NutTrap(HARDWARE.nut(diameter=3), seat=13, slot=(1, 0, 0)),
    )
    lid = Pos(0, 0, 5) * Box(20, 20, 10) - joint.head_cut()
    body = Pos(0, 0, 15) * Box(20, 20, 10) - joint.tip_cut()
    return Model(parts=[Part("lid", lid), Part("body", body)], joints=[joint])
"""

LID = Pos(0, 0, 5) * Box(20, 20, 10)
BODY = Pos(0, 0, 15) * Box(20, 20, 10)


@pytest.fixture
def hardware(repository: Path) -> Catalogue:
    (repository / "hardware").mkdir()
    (repository / "hardware/sizes.toml").write_text(SIZES)
    (repository / "hardware/fits.toml").write_text(FITS)
    return load_catalogue(repository, Filament.PLA)


@pytest.fixture
def joint(hardware: Catalogue) -> Joint:
    """Down the Z axis, through a lid from z = 0 to 10 into a body from z = 10 to 20, with the nut pushed in from +X."""
    return Joint(
        "corner",
        hardware,
        hardware.screw("machine", diameter=3, length=16),
        Location(),
        head_part="lid",
        tip_part="body",
        nut_trap=NutTrap(hardware.nut(diameter=3), seat=13, slot=(1, 0, 0)),
    )


@pytest.fixture
def wood_joint(joint: Joint, hardware: Catalogue) -> Joint:
    return replace(joint, screw=hardware.screw("wood", diameter=3, length=16), nut_trap=None)


def model(joint: Joint, lid: Shape = LID, body: Shape = BODY) -> Model:
    """The two blocks with the cuts of the joint."""
    return Model([Part("lid", lid - joint.head_cut()), Part("body", body - joint.tip_cut())], joints=[joint])


def problems(model: Model) -> str:
    return "\n".join(map(str, check_joints(model)))


def test_the_cuts_of_a_joint_make_room_for_its_hardware(joint: Joint, wood_joint: Joint, hardware: Catalogue):
    assert problems(model(joint)) == ""
    assert problems(model(replace(joint, washer=hardware.washer(diameter=3)))) == ""
    assert problems(model(wood_joint)) == ""


def test_a_nut_slot_opens_in_the_direction_of_the_model(joint: Joint):
    assert joint.nut_trap is not None
    pointing_down = Location((5, 6, 7), (180, 0, 0))
    turned = replace(joint, at=pointing_down, nut_trap=replace(joint.nut_trap, slot=(0, -1, 0)))
    slot = turned.tip_cut().bounding_box()
    assert slot.min.Y < 6 - 20
    assert slot.max.Y < 6 + 5
    lid, body = Pos(5, 6, 2) * Box(20, 20, 10), Pos(5, 6, -8) * Box(20, 20, 10)
    assert problems(model(turned, lid, body)) == ""


def test_the_parts_may_meet_on_a_slant(joint: Joint, hardware: Catalogue):
    longer = replace(
        joint,
        screw=hardware.screw("machine", diameter=3, length=20),
        nut_trap=NutTrap(hardware.nut(diameter=3), seat=17, slot=(1, 0, 0)),
    )
    block = Pos(0, 0, 15) * Box(30, 30, 30)
    below = Location((0, 0, 8), (0, 30, 0)) * Pos(0, 0, 50) * Box(200, 200, 100)
    body = block & below
    assert body is not None
    assert problems(model(longer, block - below, body)) == ""


def test_a_countersunk_screw_sits_on_its_cone(wood_joint: Joint):
    """The recess is 0.3 mm wider on each side, so a 90 degree head sinks in by 0.3 mm."""
    screw = wood_joint.hardware()[0].shape.bounding_box()
    assert pytest.approx((0.3, 16.3), abs=0.01) == (screw.min.Z, screw.max.Z)


def test_reports_a_screw_that_runs_into_plastic(joint: Joint):
    lid_without_hole = Part("lid", LID)
    assert "the screw runs into lid" in problems(Model([lid_without_hole, model(joint).parts[1]], joints=[joint]))


def test_reports_screws_that_run_into_each_other(joint: Joint, wood_joint: Joint):
    crossing = replace(wood_joint, name="side", at=Location((-10, 0, 7), (0, 90, 0)))
    blocks = [Part("lid", LID), Part("body", BODY)]
    results = check_joints(Model(blocks, joints=[joint, crossing]))
    assert any(result.name == "corner" and "side screw" in result.message for result in results)


def test_reports_a_screw_that_runs_into_a_device(joint: Joint):
    device = Hardware("battery", Pos(0, 0, 8) * Box(5, 5, 2))
    assert "the screw runs into the battery" in problems(replace(model(joint), hardware=[device]))


def test_reports_a_nut_that_cannot_be_pushed_in(joint: Joint):
    wide_body = Pos(0, 0, 15) * Box(100, 100, 10)
    assert re.search(r"nut.*pushed.*body", problems(model(joint, body=wide_body)))
    assert joint.nut_trap is not None
    assert problems(model(replace(joint, nut_trap=replace(joint.nut_trap, slot_length=60)), body=wide_body)) == ""


def test_reports_a_screw_that_ends_before_its_nut(joint: Joint, hardware: Catalogue):
    short = replace(joint, screw=hardware.screw("machine", diameter=3, length=12))
    assert "1.5 mm too short" in problems(model(short))


def test_reports_a_tip_that_comes_out(joint: Joint, hardware: Catalogue):
    long = replace(joint, screw=hardware.screw("machine", diameter=3, length=30))
    assert "the tip comes out of body" in problems(model(long))
    assert problems(model(replace(long, tip_may_show=True))) == ""


@pytest.mark.parametrize(("wall", "is_enough"), [(2.4, False), (2.6, True)])
def test_needs_plastic_around_the_hole(joint: Joint, wall: float, is_enough: bool):
    hole_radius = 1.7
    lid = Pos(0, 10 - hole_radius - wall, 5) * Box(20, 20, 10)
    assert ("hole in lid" not in problems(model(joint, lid=lid))) == is_enough


def test_needs_plastic_around_the_nut(joint: Joint):
    body = Pos(0, 10 - 4.4, 15) * Box(20, 20, 10)
    results = check_joints(model(joint, body=body))
    assert any(re.search(r"\d mm .*nut in body", result.message) for result in results)


def test_reports_a_head_or_nut_without_plastic_to_rest_on(joint: Joint, hardware: Catalogue):
    lid, body = Pos(0, 0, 0.75) * Box(20, 20, 1.5), Pos(0, 0, 10.75) * Box(20, 20, 18.5)
    assert "the head has no plastic to rest on in lid" in problems(model(joint, lid, body))
    in_the_seam = replace(joint, nut_trap=NutTrap(hardware.nut(diameter=3), seat=10, slot=(1, 0, 0)))
    assert "the nut has no plastic to rest on in body" in problems(model(in_the_seam))


def test_reports_a_head_that_a_screwdriver_cannot_reach(joint: Joint):
    good = model(joint)
    cover = Part("cover", Pos(0, 0, -6) * Box(20, 20, 2))
    assert re.search(r"screwdriver.*cover", problems(replace(good, parts=[*good.parts, cover])))


def test_stops_for_a_joint_that_cannot_hold(joint: Joint, wood_joint: Joint, hardware: Catalogue):
    with pytest.raises(WorkshopError):
        replace(joint, nut_trap=None)
    with pytest.raises(WorkshopError):
        replace(wood_joint, tip_part="lid")
    with pytest.raises(WorkshopError):
        replace(joint, nut_trap=NutTrap(hardware.nut(diameter=4), seat=13))
    with pytest.raises(WorkshopError):
        replace(joint, nut_trap=NutTrap(hardware.nut(diameter=3), seat=13, slot=(0, 0, 0)))
    with pytest.raises(WorkshopError):
        replace(joint, nut_trap=NutTrap(hardware.nut(diameter=3), seat=13, slot=(0, 0, 1)))


def test_a_joint_names_existing_parts(joint: Joint):
    with pytest.raises(WorkshopError, match=r"corner.*body"):
        Model([Part("lid", LID)], joints=[joint])


def add_project(repository: Path, length: int) -> None:
    folder = repository / "projects/demo"
    (folder / "src").mkdir(parents=True)
    (folder / "project.toml").write_text('name = "demo"\ndescription = "Two blocks"\nentry = "demo:build"\n')
    (folder / "src/demo.py").write_text(PROJECT.format(length=length))


def test_screws_are_in_the_assembly_but_not_printed(repository: Path, hardware: Catalogue):
    add_project(repository, length=16)
    result = CliRunner().invoke(app, ["build", "demo"])
    assert result.exit_code == 0, result.output
    folder = repository / "build/demo"
    assert sorted(file.name for file in folder.glob("*.stl")) == ["body.stl", "lid.stl"]
    # Importing a STEP file turns spaces in labels into underscores.
    labels = [shape.label for shape in import_step(folder / "assembly.step").children]
    assert labels == ["lid", "body", "corner_screw", "corner_nut"]


@pytest.mark.parametrize("command", ["build", "check"])
def test_the_commands_check_the_joints(repository: Path, hardware: Catalogue, command: str):
    add_project(repository, length=30)
    result = CliRunner().invoke(app, [command, "demo"])
    assert result.exit_code == 1
    assert re.search(r"corner.*tip.*body", result.output)
