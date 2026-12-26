from pathlib import Path

import pytest
from build123d import Box, Torus
from conftest import LABELLED_BLOCK, AddDemo, import_render
from render_helper import RENDER_MARKS, run, write_model

from workshop.model import Model, Part

drawing_module = import_render("drawing")
run_module = import_render("run")

pytestmark = RENDER_MARKS


def test_render_without_views_writes_a_different_image_for_each_default_view(repository: Path, add_demo: AddDemo):
    add_demo(LABELLED_BLOCK)

    result = run("render", "demo")

    assert result.exit_code == 0, result.output
    images = {file.name: file.read_bytes() for file in (repository / "build/demo/renders").glob("block.*.png")}
    assert images.keys() == {f"block.{view}.png" for view in drawing_module.DEFAULT_VIEWS}
    assert len(set(images.values())) == len(images)


def test_a_part_without_sharp_edges_is_rendered(tmp_path: Path):
    write_model(Model(parts=[Part("ring", Torus(10, 3))]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.images.keys() == {"ring.iso.png", "assembly.iso.png"}


def test_a_part_with_sharp_edges_is_rendered_with_edge_lines(tmp_path: Path):
    write_model(Model(parts=[Part("block", Box(20, 10, 5))]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    edge_colour = drawing_module.pv.Color(drawing_module.EDGE_COLOUR).int_rgb
    assert (drawing_module.decode_png(renders.images["block.iso.png"]) == edge_colour).all(axis=2).any()


@pytest.mark.parametrize("views", ["nonsense", "iso,nonsense", ""])
def test_render_rejects_an_unknown_view_and_an_empty_list_of_views(repository: Path, add_demo: AddDemo, views: str):
    add_demo(LABELLED_BLOCK)

    result = run("render", "demo", "--views", views)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()
