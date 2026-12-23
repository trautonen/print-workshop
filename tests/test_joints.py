from dataclasses import replace
from pathlib import Path

import pytest
from build123d import Box, Location, Pos, import_step
from build123d.topology import Shape
from typer.testing import CliRunner

from workshop.checks import CheckResult, Level
from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.hardware import Catalogue, load_catalogue
from workshop.joints import Joint, NutTrap, check_joint
from workshop.model import Model, Part
from workshop.projects import Filament

HARDWARE_FOLDER = Path(__file__).parents[1] / "hardware"
PROJECT = """\
from build123d import Box, Location, Pos

from workshop.hardware import catalogue_for
from workshop.joints import Joint, NutTrap
from workshop.model import Model, Part
from workshop.projects import Filament

HARDWARE = catalogue_for(__file__, Filament.PLA)


def build() -> Model:
    joint = Joint(
        "corner", HARDWARE, HARDWARE.screw("machine-button", diameter=3, length={length}), Location(), "lid", "body",
        nut=NutTrap(HARDWARE.nut(diameter=3), seat=13, slot=(1, 0, 0)),
    )
    lid = Pos(0, 0, 5) * Box(20, 20, 10) - joint.head_cut()
    body = Pos(0, 0, 15) * Box(20, 20, 10) - joint.tip_cut()
    return Model(parts=[Part("lid", lid), Part("body", body)], joints=[joint])
"""


@pytest.fixture(scope="module")
def catalogue(tmp_path_factory: pytest.TempPathFactory) -> Catalogue:
    """The sizes and fits of this repository, without any list of owned lengths."""
    folder = tmp_path_factory.mktemp("hardware")
    for name in ("screws.toml", "fits.toml"):
        (folder / name).write_bytes((HARDWARE_FOLDER / name).read_bytes())
    return load_catalogue(folder, Filament.PLA)


@pytest.fixture
def joint(catalogue: Catalogue) -> Joint:
    """An M3 x 16 joint down the Z axis, through a lid from z = 0 to 10 into a body from z = 10 to 20."""
    return Joint(
        "corner",
        catalogue,
        catalogue.screw("machine-button", diameter=3, length=16),
        Location(),
        head_part="lid",
        tip_part="body",
        nut=NutTrap(catalogue.nut(diameter=3), seat=13, slot=(1, 0, 0)),
    )


def lid(joint: Joint) -> Part:
    return Part("lid", Pos(0, 0, 5) * Box(20, 20, 10) - joint.head_cut())


def body(joint: Joint) -> Part:
    return Part("body", Pos(0, 0, 15) * Box(20, 20, 10) - joint.tip_cut())


def messages(results: list[CheckResult]) -> str:
    assert all(result.level == Level.PROBLEM for result in results)
    return "\n".join(map(str, results))


def diameter_at(cut: Shape, z: float) -> float:
    slice_ = cut & Pos(0, 0, z) * Box(100, 100, 0.0002)
    assert slice_ is not None
    return slice_.bounding_box().size.Y


def test_button_head_gets_a_flat_recess(joint: Joint):
    cut = joint.head_cut()
    assert diameter_at(cut, 0) == pytest.approx(6.3, abs=0.01)
    assert diameter_at(cut, 1.64) == pytest.approx(6.3, abs=0.01)
    assert diameter_at(cut, 1.66) == pytest.approx(3.3, abs=0.01)


def test_cylinder_head_gets_its_own_recess(joint: Joint, catalogue: Catalogue):
    nut = NutTrap(catalogue.nut(diameter=4), seat=11)
    cut = replace(joint, screw=catalogue.screw("machine-cylinder", diameter=4, length=12), nut=nut).head_cut()
    assert diameter_at(cut, 0) == pytest.approx(7.5, abs=0.01)
    assert diameter_at(cut, 2.89) == pytest.approx(7.5, abs=0.01)
    assert diameter_at(cut, 2.91) == pytest.approx(4.3, abs=0.01)


def test_countersunk_head_gets_a_cone(joint: Joint, catalogue: Catalogue):
    cut = replace(joint, screw=catalogue.screw("wood-countersunk", diameter=3, length=16), nut=None).head_cut()
    assert diameter_at(cut, 0) == pytest.approx(6.1, abs=0.01)
    assert diameter_at(cut, 0.7) == pytest.approx(6.1 - 2 * 0.7, abs=0.01)
    assert diameter_at(cut, 1.41) == pytest.approx(3.3, abs=0.01)


def test_a_washer_widens_and_deepens_the_recess(joint: Joint, catalogue: Catalogue):
    cut = replace(joint, washer=catalogue.washer(diameter=3)).head_cut()
    assert diameter_at(cut, 1.65 + 0.54) == pytest.approx(7.6, abs=0.01)
    assert diameter_at(cut, 1.65 + 0.56) == pytest.approx(3.3, abs=0.01)


def test_wood_screw_gets_a_pilot_hole(joint: Joint, catalogue: Catalogue):
    wood = replace(joint, screw=catalogue.screw("wood-countersunk", diameter=3, length=16), nut=None)
    assert diameter_at(wood.tip_cut(), 12) == pytest.approx(2.2, abs=0.01)
    assert check_joint(wood, Model([lid(wood), body(wood)])) == []


def test_a_machine_screw_needs_a_nut(joint: Joint):
    with pytest.raises(WorkshopError, match=r"corner.*nut"):
        replace(joint, nut=None)


def test_a_good_joint_has_no_results(joint: Joint):
    assert check_joint(joint, Model([lid(joint), body(joint)])) == []


def test_a_good_joint_works_in_any_direction(joint: Joint):
    """Upside down and moved, with the nut's direction still given in the model's coordinates."""
    turned = replace(joint, at=Location((5, 6, 7), (180, 0, 0)))
    lid_block = Pos(5, 6, 2) * Box(20, 20, 10)
    body_block = Pos(5, 6, -8) * Box(20, 20, 10)
    model = Model([Part("lid", lid_block - turned.head_cut()), Part("body", body_block - turned.tip_cut())])
    assert check_joint(turned, model) == []


def test_reports_a_screw_that_runs_into_plastic(joint: Joint):
    model = Model([Part("lid", Pos(0, 0, 5) * Box(20, 20, 10)), body(joint)])
    text = messages(check_joint(joint, model))
    assert "corner: problem: the screw runs into lid" in text


def test_reports_a_blocked_nut_slot(joint: Joint):
    assert joint.nut is not None
    from_the_side = replace(joint, nut=replace(joint.nut, slot=(0, 1, 0)))
    text = messages(check_joint(from_the_side, Model([lid(joint), body(joint)])))
    assert "nut can't be pushed in" in text
    assert "body" in text


def test_reports_a_screw_that_ends_before_its_nut(joint: Joint, catalogue: Catalogue):
    short = replace(joint, screw=catalogue.screw("machine-button", diameter=3, length=12))
    text = messages(check_joint(short, Model([lid(short), body(short)])))
    assert "1.8 mm too short" in text


def test_reports_a_tip_that_comes_out(joint: Joint, catalogue: Catalogue):
    long = replace(joint, screw=catalogue.screw("machine-button", diameter=3, length=30))
    model = Model([lid(long), body(long)])
    assert "the tip comes out of body" in messages(check_joint(long, model))
    assert check_joint(replace(long, tip_may_show=True), model) == []


def test_reports_a_thin_wall(joint: Joint):
    at_the_edge = Part("lid", Pos(0, 7, 5) * Box(20, 20, 10) - joint.head_cut())
    text = messages(check_joint(joint, Model([at_the_edge, body(joint)])))
    assert "1.4 mm" in text
    assert "lid" in text


def test_accepts_only_a_wall_of_at_least_the_minimum(joint: Joint):
    """The hole's edge is 1.65 from the axis, so these walls are 2.4 and 2.6 mm."""
    for edge, count in ((4.05, 1), (4.25, 0)):
        part = Part("lid", Pos(0, 10 - edge, 5) * Box(20, 20, 10) - joint.head_cut())
        assert len(check_joint(joint, Model([part, body(joint)]))) == count


def test_reports_a_thin_wall_beside_the_nut(joint: Joint):
    """The pocket reaches y = -2.9, the edge is at y = -4.4."""
    at_the_edge = Part("body", Pos(0, 5.6, 15) * Box(20, 20, 10) - joint.tip_cut())
    text = messages(check_joint(joint, Model([lid(joint), at_the_edge])))
    assert "around the nut" in text


def test_reports_a_head_the_screwdriver_cannot_reach(joint: Joint):
    cover = Part("cover", Pos(0, 0, -6) * Box(20, 20, 2))
    text = messages(check_joint(joint, Model([lid(joint), body(joint), cover])))
    assert "screwdriver" in text
    assert "cover" in text


def test_a_joint_names_existing_parts(joint: Joint):
    with pytest.raises(WorkshopError, match=r"corner.*body"):
        Model([lid(joint)], joints=[joint])


def add_project(clone: Path, length: int) -> None:
    folder = clone / "projects/demo"
    (folder / "src").mkdir(parents=True)
    (folder / "project.toml").write_text(
        'name = "demo"\ndescription = "Two blocks"\nentry = "demo:build"\nprinter = "x2d"\n'
    )
    (folder / "src/demo.py").write_text(PROJECT.format(length=length))
    (clone / "hardware").mkdir()
    for name in ("screws.toml", "fits.toml"):
        (clone / "hardware" / name).write_bytes((HARDWARE_FOLDER / name).read_bytes())


def test_joint_hardware_is_not_exported_for_printing(clone: Path):
    add_project(clone, length=16)
    result = CliRunner().invoke(app, ["build", "demo"])
    assert result.exit_code == 0, result.output
    folder = clone / "build/demo"
    assert sorted(file.name for file in folder.iterdir() if file.suffix != ".step") == [
        "body.3mf", "body.stl", "lid.3mf", "lid.stl",
    ]  # fmt: skip
    # Importing a STEP file turns spaces in labels into underscores.
    labels = [shape.label.replace("_", " ") for shape in import_step(folder / "assembly.step").children]
    assert labels == ["lid", "body", "corner screw", "corner nut"]


def test_check_command_reports_joints(clone: Path):
    add_project(clone, length=30)
    result = CliRunner().invoke(app, ["check", "demo"])
    assert result.exit_code == 1
    assert "corner: problem:" in result.output


def test_reports_a_nut_slot_that_ends_inside_the_part(joint: Joint):
    wide = Part("body", Pos(0, 0, 15) * Box(100, 100, 10) - joint.tip_cut())
    assert "nut can't be pushed in" in messages(check_joint(joint, Model([lid(joint), wide])))

    assert joint.nut is not None
    longer = replace(joint, nut=replace(joint.nut, slot_length=60))
    wide = Part("body", Pos(0, 0, 15) * Box(100, 100, 10) - longer.tip_cut())
    assert check_joint(longer, Model([lid(longer), wide])) == []


def test_reports_a_deep_nut_pocket_that_ends_inside_the_part(joint: Joint):
    assert joint.nut is not None
    along = replace(joint, nut=replace(joint.nut, slot=None), tip_may_show=True)
    thick = Part("body", Pos(0, 0, 50) * Box(20, 20, 80) - along.tip_cut())
    assert "nut can't be pushed in" in messages(check_joint(along, Model([lid(along), thick])))


def test_reports_too_little_plastic_under_the_head(joint: Joint):
    thin = Part("lid", Pos(0, 0, 1) * Box(20, 20, 2) - joint.head_cut())
    body = Part("body", Pos(0, 0, 11) * Box(20, 20, 18) - joint.tip_cut())
    assert "under the head in lid" in messages(check_joint(joint, Model([thin, body])))


def test_reports_too_little_plastic_above_the_nut(joint: Joint):
    assert joint.nut is not None
    shallow = replace(joint, nut=replace(joint.nut, seat=10.2))
    text = messages(check_joint(shallow, Model([lid(shallow), body(shallow)])))
    assert "above the nut in body" in text


def test_reports_a_wood_screw_that_barely_grips(joint: Joint, catalogue: Catalogue):
    wood = replace(joint, screw=catalogue.screw("wood-countersunk", diameter=3, length=16), nut=None)
    thick_lid = Part("lid", Pos(0, 0, 7) * Box(20, 20, 14) - wood.head_cut())
    low_body = Part("body", Pos(0, 0, 19) * Box(20, 20, 10) - wood.tip_cut())
    assert "grips only 2.0 mm of body" in messages(check_joint(wood, Model([thick_lid, low_body])))


@pytest.mark.parametrize("angle", [5, 30])
def test_accepts_a_slanted_face_between_the_parts(joint: Joint, catalogue: Catalogue, angle: float):
    slanted = replace(
        joint,
        screw=catalogue.screw("machine-button", diameter=3, length=20),
        nut=NutTrap(catalogue.nut(diameter=3), seat=17, slot=(1, 0, 0)),
    )
    block = Pos(0, 0, 15) * Box(30, 30, 30)
    lower = Location((0, 0, 8), (0, angle, 0)) * Pos(0, 0, 50) * Box(200, 200, 100)
    model = Model([Part("lid", block - lower - slanted.head_cut()), Part("body", (block & lower) - slanted.tip_cut())])
    assert check_joint(slanted, model) == []


def test_a_wood_screw_needs_two_parts(joint: Joint, catalogue: Catalogue):
    wood = catalogue.screw("wood-countersunk", diameter=3, length=16)
    with pytest.raises(WorkshopError, match=r"corner.*two different parts"):
        replace(joint, screw=wood, nut=None, tip_part="lid")


def test_nut_and_washer_must_match_the_screw(joint: Joint, catalogue: Catalogue):
    with pytest.raises(WorkshopError, match=r"corner.*nut is for 4 mm"):
        replace(joint, nut=NutTrap(catalogue.nut(diameter=4), seat=13))
    with pytest.raises(WorkshopError, match=r"corner.*washer is for 4 mm"):
        replace(joint, washer=catalogue.washer(diameter=4))


def test_a_head_is_not_sunk_by_less_than_nothing(joint: Joint):
    with pytest.raises(WorkshopError, match=r"corner.*head_sink"):
        replace(joint, head_sink=-1)
