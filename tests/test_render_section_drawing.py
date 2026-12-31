import itertools

import numpy as np
import pytest
import shapely
from conftest import import_render

from workshop.image import style

section_drawing_module = import_render("section_drawing")


@pytest.mark.parametrize("extents", [(200, 0.2), (2, 300)], ids=["a very thin cut", "a very tall cut"])
def test_the_plot_of_an_extreme_cut_stays_within_its_heights_and_holds_the_cut(extents: tuple[float, float]):
    lowest, highest = np.zeros(2), np.array(extents, dtype=float)

    frame = section_drawing_module.frame_cut(lowest, highest)

    assert section_drawing_module.MIN_PLOT_HEIGHT <= frame.height <= style.MAX_PANEL_HEIGHT
    for corner in itertools.product(*zip(lowest, highest, strict=True)):
        x, y = frame.pixels(corner)
        assert frame.left <= x <= frame.left + frame.width
        assert frame.top <= y <= frame.top + frame.height


def test_the_number_of_a_narrow_gap_stays_clear_of_the_long_edges_it_measures():
    edges = [shapely.LineString([(x, 0), (x, 1000)]) for x in (700, 730)]

    box = section_drawing_module.place_number((110, 30), ((700.0, 500.0), (730.0, 500.0)), edges, (1440, 1000))

    assert shapely.box(0, 0, 1440, 1000).covers(shapely.box(*box))
    assert not any(shapely.box(*box).intersects(edge) for edge in edges)
