from pathlib import Path
from typing import TYPE_CHECKING

from build123d import Box, Pos
from conftest import import_render
from render_helper import COMPARED_VIEWS, RENDER_MARKS, block_model, named_blocks, statuses, write_model

from workshop.model import Model, Part

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

comparison_module = import_render("comparison")
drawing_module = import_render("drawing")
run_module = import_render("run")

pytestmark = RENDER_MARKS


def comparison_columns(image: bytes) -> "list[NDArray[np.uint8]]":
    """The pixels of each column of a comparison image, below the header row."""
    pixels = drawing_module.decode_png(image)[comparison_module.COMPARISON_HEADER_HEIGHT :]
    cell_width = round(drawing_module.IMAGE_SIZE[0] * comparison_module.COMPARISON_SCALE)
    lefts = [
        comparison_module.COMPARISON_VIEW_NAME_WIDTH + index * cell_width
        for index in range(len(comparison_module.COMPARISON_COLUMNS))
    ]
    return [pixels[:, left : left + cell_width] for left in lefts]


def test_a_change_that_no_rendered_view_shows_is_reported_as_unchanged(tmp_path: Path):
    block = Box(20, 10, 5)
    pocket = Pos(0, 0, -2) * Box(8, 4, 1)
    write_model(Model(parts=[Part("block", block)]), tmp_path / "base")
    write_model(Model(parts=[Part("block", block - pocket)]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["top"], tmp_path / "base")

    assert statuses(renders) == dict.fromkeys(["block", "assembly"], comparison_module.Status.UNCHANGED)
    assert not any(name.endswith(".compare.png") for name in renders.images)


def test_a_comparison_image_replaces_no_render_when_parts_are_named_compare_and_iso(tmp_path: Path):
    compare = Part("compare", Box(10, 10, 10))
    write_model(Model(parts=[compare, Part("iso", Pos(20, 0, 0) * Box(10, 10, 10))]), tmp_path / "base")
    write_model(Model(parts=[compare, Part("iso", Pos(20, 0, 0) * Box(10, 10, 15))]), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["iso"], tmp_path / "base")

    assert {"compare.iso.png", "iso.iso.png", "iso.compare.png"} <= renders.images.keys()


def test_the_comparison_image_marks_changed_pixels_only_in_its_third_column(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    columns = comparison_columns(renders.images["block.compare.png"])
    has_marks = [bool((column == comparison_module.COMPARISON_MARK_COLOUR).all(axis=2).any()) for column in columns]
    assert has_marks == [False, False, True]


def test_the_comparison_image_shows_the_base_before_the_head(tmp_path: Path):
    write_model(block_model(5), tmp_path / "base")
    write_model(block_model(8), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    # Both sides share one frame, so the taller block covers more pixels.
    base, head, _changed = comparison_columns(renders.images["block.compare.png"])
    background = drawing_module.pv.Color(drawing_module.BACKGROUND_COLOUR).int_rgb
    assert 0 < (base != background).any(axis=2).sum() < (head != background).any(axis=2).sum()


def test_the_comparison_image_shows_the_whole_base_when_the_part_got_shorter(tmp_path: Path):
    write_model(block_model(18), tmp_path / "base")
    write_model(block_model(5), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", ["front"], tmp_path / "base")

    base, _head, _changed = comparison_columns(renders.images["block.compare.png"])
    background = drawing_module.pv.Color(drawing_module.BACKGROUND_COLOUR).int_rgb
    assert (base != background).any()
    assert (base[[0, -1]] == background).all()


def test_comparison_reports_parts_that_only_one_side_has(tmp_path: Path):
    write_model(named_blocks("kept", "gone"), tmp_path / "base")
    write_model(named_blocks("kept", "new"), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    by_part = {item.part: item for item in renders.comparisons}
    assert by_part["kept"].status == comparison_module.Status.UNCHANGED
    assert by_part["new"].status == comparison_module.Status.ADDED
    assert by_part["new"].image in renders.images
    assert by_part["gone"].status == comparison_module.Status.REMOVED
    assert by_part["gone"].image is None
