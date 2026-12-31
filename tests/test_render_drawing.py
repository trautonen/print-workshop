from pathlib import Path

import numpy as np
import pytest
import trimesh
from conftest import LABELLED_BLOCK, AddDemo, RunWorkshop, import_render

from workshop.image import style

drawing_module = import_render("drawing")


@pytest.mark.parametrize("extents", [(200, 10, 0.2), (2, 2, 300)], ids=["a very thin box", "a very tall box"])
def test_the_panel_of_an_extreme_box_stays_within_its_heights_and_holds_the_box(extents: tuple[float, float, float]):
    bounds = np.array([(0, 0, 0), extents], dtype=float)

    framing = drawing_module.frame_panel(drawing_module.VIEWS["front"], bounds)

    width, height = framing.size
    assert style.MIN_PANEL_HEIGHT <= height <= style.MAX_PANEL_HEIGHT
    for corner in trimesh.bounds.corners(bounds):
        x, y = framing.pixel(corner)
        assert 0 <= x <= width
        assert 0 <= y <= height


@pytest.mark.parametrize("views", ["nonsense", "iso,nonsense", ""])
def test_render_rejects_an_unknown_view_and_an_empty_list_of_views(
    repository: Path, add_demo: AddDemo, views: str, run: RunWorkshop
):
    add_demo(LABELLED_BLOCK)

    result = run("render", "demo", "--views", views)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()
