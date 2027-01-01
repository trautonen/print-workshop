import itertools

import numpy as np
import pytest

from workshop.image import flat, style


@pytest.mark.parametrize("extents", [(200, 0.2), (2, 300)], ids=["a very thin rectangle", "a very tall rectangle"])
def test_the_plot_of_an_extreme_rectangle_stays_within_its_heights_and_holds_it(extents: tuple[float, float]):
    lowest, highest = np.zeros(2), np.array(extents, dtype=float)

    frame = flat.frame_plot(lowest, highest)

    assert flat.MIN_PLOT_HEIGHT <= frame.height <= style.MAX_PANEL_HEIGHT
    for corner in itertools.product(*zip(lowest, highest, strict=True)):
        x, y = frame.pixels(corner)
        assert frame.left <= x <= frame.left + frame.width
        assert frame.top <= y <= frame.top + frame.height
