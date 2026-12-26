import copy
import math
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest
from build123d import Box, Cylinder, Polygon, Pos, Rot, extrude
from build123d.topology import Shape
from conftest import import_render
from render_helper import COMPARED_VIEWS, RENDER_MARKS, block_model, interlocking_parts, statuses, write_model

from workshop import export
from workshop.model import Hardware, Model, Part

if TYPE_CHECKING:
    from workshop.render.comparison import Status

comparison_module = import_render("comparison")
match_module = import_render("match")
run_module = import_render("run")
scene_module = import_render("scene")

pytestmark = RENDER_MARKS


def label_shallow_copy(shape: Shape, label: str) -> Shape:
    """A copy that shares the underlying shape, whose STEP file has the last label on every body with that shape."""
    labelled_shape = copy.copy(shape)
    labelled_shape.label = label
    return labelled_shape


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


def test_comparison_of_an_unchanged_model_checks_the_space_of_each_body_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # The parts stand apart, because overlapping parts need an additional shared volume for the overlap check.
    block = Part("block", Box(20, 10, 5), inlays={"label": Pos(0, 0, 2.5) * Box(8, 4, 1)})
    other = Part("other", Pos(40, 0, 0) * Box(12, 12, 12))
    model = Model(parts=[block, other], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))])
    write_model(model, tmp_path / "base")
    write_model(model, tmp_path / "head")
    body_count = len(scene_module.load_scenes(tmp_path / "head").assembly.bodies)
    shared_volume = Mock(wraps=match_module.shared_volume)
    monkeypatch.setattr(scene_module, "shared_volume", shared_volume)
    monkeypatch.setattr(match_module, "shared_volume", shared_volume)

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "other", "assembly"], comparison_module.Status.UNCHANGED)
    assert shared_volume.call_count == body_count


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


@pytest.mark.parametrize(("base_size", "head_size"), [(10, 12), (12, 10)])
def test_comparison_reports_a_part_that_is_scaled_evenly_as_changed(tmp_path: Path, base_size: float, head_size: float):
    write_model(Model(parts=[Part("cube", Box(base_size, base_size, base_size))]), tmp_path / "base")
    write_model(Model(parts=[Part("cube", Box(head_size, head_size, head_size))]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders)["cube"] == comparison_module.Status.CHANGED


def test_comparison_reports_a_plate_whose_holes_move_to_the_other_diagonal_as_changed(tmp_path: Path):
    plate = Box(40, 40, 4)
    hole = Cylinder(3, 4)
    base = plate - Pos(12, 12, 0) * hole - Pos(-12, -12, 0) * hole
    head = plate - Pos(12, -12, 0) * hole - Pos(-12, 12, 0) * hole
    write_model(Model(parts=[Part("plate", base)]), tmp_path / "base")
    write_model(Model(parts=[Part("plate", head)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["plate", "assembly"], comparison_module.Status.CHANGED)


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


def test_the_assembly_is_changed_when_a_part_becomes_hardware_with_the_same_geometry(tmp_path: Path):
    block = Part("a", Box(10, 10, 10))
    pin = Pos(20, 0, 0) * Cylinder(2, 10)
    write_model(Model(parts=[block, Part("pin", pin)]), tmp_path / "base")
    write_model(Model(parts=[block], hardware=[Hardware("pin", pin)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == {
        "a": comparison_module.Status.UNCHANGED,
        "pin": comparison_module.Status.REMOVED,
        "assembly": comparison_module.Status.CHANGED,
    }
    assert "assembly.compare.png" in renders.images


def test_assemblies_with_the_same_parts_in_another_order_have_equal_bodies(tmp_path: Path):
    parts = interlocking_parts()
    write_model(Model(parts=parts), tmp_path / "base")
    write_model(Model(parts=parts[::-1]), tmp_path / "head")

    base = scene_module.load_scenes(tmp_path / "base").assembly
    head = scene_module.load_scenes(tmp_path / "head").assembly

    assert match_module.have_equal_bodies(base.bodies, head.bodies, match_module.fill_same_space)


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


def test_an_unchanged_model_is_unchanged_when_bodies_that_share_a_shape_have_one_label_in_the_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    box = Box(10, 10, 10)
    labelled = Part("labelled", box, inlays={"label": Pos(0, 0, 5.5) * Box(4, 4, 1)})
    model = Model(parts=[labelled, Part("plain", Pos(20, 0, 0) * box)])
    with monkeypatch.context() as patch:
        patch.setattr(export, "labelled", label_shallow_copy)
        write_model(model, tmp_path / "base")
    write_model(model, tmp_path / "head")
    base_labels = [shape.label for shape in scene_module.import_children(tmp_path / "base/assembly.step")]
    assert base_labels == ["plain", "label", "plain"]

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["labelled", "plain", "assembly"], comparison_module.Status.UNCHANGED)


@pytest.mark.parametrize("is_hardware", [False, True], ids=["two parts", "part and hardware"])
def test_rotated_curved_bodies_that_share_a_shape_in_the_base_are_changed_only_when_they_are_turned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_hardware: bool
):
    curved = Cylinder(5, 12) - Pos(0, 0, 3) * Cylinder(3, 12)

    def curved_model(angle: float) -> Model:
        rotated = Pos(30, 0, 0) * Rot(angle, 35, 50) * curved
        if is_hardware:
            return Model(parts=[Part("upright", curved)], hardware=[Hardware("rotated", rotated)])
        return Model(parts=[Part("upright", curved), Part("rotated", rotated)])

    with monkeypatch.context() as patch:
        patch.setattr(export, "labelled", label_shallow_copy)
        write_model(curved_model(20), tmp_path / "base")
    write_model(curved_model(20), tmp_path / "same")
    write_model(curved_model(21), tmp_path / "turned")

    same = run_module.render_run(tmp_path / "same", COMPARED_VIEWS, tmp_path / "base")
    turned = run_module.render_run(tmp_path / "turned", COMPARED_VIEWS, tmp_path / "base")

    assert set(statuses(same).values()) == {comparison_module.Status.UNCHANGED}
    assert statuses(turned)["assembly"] == comparison_module.Status.CHANGED
