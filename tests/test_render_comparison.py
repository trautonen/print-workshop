from pathlib import Path

from build123d import Box, Pos
from conftest import import_render
from render_helper import COMPARED_VIEWS, RENDER_MARKS, named_blocks, statuses, write_model

from workshop.model import Model, Part

comparison_module = import_render("comparison")
run_module = import_render("run")

pytestmark = RENDER_MARKS


def test_a_change_that_no_rendered_view_shows_is_reported_as_unchanged(tmp_path: Path):
    block = Box(20, 10, 5)
    pocket = Pos(0, 0, -2) * Box(8, 4, 1)
    write_model(Model(parts=[Part("block", block)]), tmp_path / "base")
    write_model(Model(parts=[Part("block", block - pocket)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["top"], tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "assembly"], comparison_module.Status.UNCHANGED)
    assert not any(name.endswith(".compare.png") for name in renders.images)


def test_comparison_reports_parts_that_only_one_side_has(tmp_path: Path):
    write_model(named_blocks("kept", "gone"), tmp_path / "base")
    write_model(named_blocks("kept", "new"), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    by_part = {item.part: item for item in renders.comparisons}
    assert by_part["kept"].status == comparison_module.Status.UNCHANGED
    assert by_part["new"].status == comparison_module.Status.ADDED
    assert by_part["new"].image in renders.images
    assert {f"new.{view}.png" for view in COMPARED_VIEWS} <= renders.images.keys()
    assert by_part["gone"].status == comparison_module.Status.REMOVED
    assert by_part["gone"].image is None
