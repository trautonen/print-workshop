import math
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Cylinder, Polygon, Pos, Rot, extrude
from build123d.topology import Shape
from conftest import import_render
from render_helper import COMPARED_VIEWS, RENDER_MARKS, block_model, statuses, write_model

from workshop.model import Hardware, Model, Part

if TYPE_CHECKING:
    from workshop.render.comparison import Status

comparison_module = import_render("comparison")
run_module = import_render("run")

pytestmark = RENDER_MARKS


def test_comparison_reports_changed_geometry_and_leaves_the_same_model_unchanged(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "taller")
    write_model(block_model(5), tmp_path / "same")

    taller = run_module.render_run(tmp_path / "taller", COMPARED_VIEWS, tmp_path / "base")
    same = run_module.render_run(tmp_path / "same", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(taller) == {"block": comparison_module.Status.CHANGED, "assembly": comparison_module.Status.CHANGED}
    assert all(item.image in taller.images for item in taller.comparisons)
    assert statuses(same) == {
        "block": comparison_module.Status.UNCHANGED,
        "assembly": comparison_module.Status.UNCHANGED,
    }
    assert not any(name.endswith(".compare.png") for name in same.images)


@pytest.mark.parametrize(
    ("inlays", "hardware", "block_status"),
    [
        ({"label": Pos(0, 0, 2.5) * Box(8, 4, 1)}, [], comparison_module.Status.CHANGED),
        ({}, [Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))], comparison_module.Status.UNCHANGED),
    ],
    ids=["inlay", "hardware"],
)
def test_comparison_reports_an_added_body_as_changed_when_the_other_bodies_are_the_same(
    tmp_path: Path, inlays: dict[str, Shape], hardware: list[Hardware], block_status: "Status"
):
    block = Box(20, 10, 5)
    write_model(Model(parts=[Part("block", block)]), tmp_path / "base")
    write_model(Model(parts=[Part("block", block, inlays=inlays)], hardware=hardware), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == {"block": block_status, "assembly": comparison_module.Status.CHANGED}


def test_comparison_reports_a_crown_that_is_turned_by_one_tooth_as_changed(tmp_path: Path):
    # The crown has a corner at both radii every 45 degrees, so the turned crown has the same corners.
    corners = [
        (radius * math.cos(math.radians(angle)), radius * math.sin(math.radians(angle)))
        for tooth in range(0, 360, 90)
        for radius, angle in ((10, tooth), (10, tooth + 45), (6, tooth + 45), (6, tooth + 90))
    ]
    crown = extrude(Polygon(*corners, align=None), 5)
    write_model(Model(parts=[Part("crown", crown)]), tmp_path / "base")
    write_model(Model(parts=[Part("crown", Rot(0, 0, 45) * crown)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["crown", "assembly"], comparison_module.Status.CHANGED)
    assert all(item.image in renders.images for item in renders.comparisons)


@pytest.mark.parametrize(("plain_side", "pocket_side"), [("base", "head"), ("head", "base")], ids=["added", "removed"])
def test_comparison_reports_a_small_pocket_that_is_added_or_removed_as_changed(
    tmp_path: Path, plain_side: str, pocket_side: str
):
    block = Box(20, 10, 5)
    # The pocket is so small that the bounds, volume and centre of mass still agree and only the vertices reveal it.
    pocket = Pos(4, 2, 2.4) * Box(0.2, 0.2, 0.2)
    write_model(Model(parts=[Part("block", block)]), tmp_path / plain_side)
    write_model(Model(parts=[Part("block", block - pocket)]), tmp_path / pocket_side)

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "assembly"], comparison_module.Status.CHANGED)


def test_reordering_the_parts_leaves_every_status_unchanged(tmp_path: Path):
    # The assembly renders differently in the other order, so equal renders cannot hide a failure to match its bodies.
    plate = Part("plate", Box(20, 20, 4), inlays={"label": Pos(0, 0, 2.5) * Box(20, 20, 1)})
    post = Part("post", Pos(0, 0, 8) * Cylinder(8, 10))
    write_model(Model(parts=[plate, post]), tmp_path / "base")
    write_model(Model(parts=[post, plate]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["plate", "post", "assembly"], comparison_module.Status.UNCHANGED)


def test_the_assembly_is_changed_when_one_of_two_pieces_of_hardware_at_one_place_moves_away(tmp_path: Path):
    block = Part("block", Box(10, 10, 10))
    pin = Pos(20, 0, 0) * Cylinder(2, 10)
    moved_pin = Pos(20, 0, 0) * pin
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin), Hardware("pin", pin)]), tmp_path / "base")
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin), Hardware("pin", moved_pin)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders)["assembly"] == comparison_module.Status.CHANGED
