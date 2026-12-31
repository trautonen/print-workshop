import pytest
import shapely
from slice_helper import line, square

from workshop.slice.layer import Layer, LineKind, layer_at


def test_overhang_wall_stays_in_its_loop_and_the_inner_wall_after_it_is_a_loop_of_its_own():
    layer = Layer(
        0.4,
        0.2,
        [
            line(LineKind.OUTER_WALL, (0, 0), (10, 0)),
            line(LineKind.OVERHANG_WALL, (10, 0), (10, 10), (0, 10), continues=True),
            line(LineKind.OUTER_WALL, (0, 10), (0, 0.05), continues=True),
            line(
                LineKind.INNER_WALL,
                (0, 0.05),
                (0.4, 0.4),
                (9.6, 0.4),
                (9.6, 9.6),
                (0.4, 9.6),
                (0.2, 0.2),
                continues=True,
            ),
            # An open wall, which is no loop.
            line(LineKind.OUTER_WALL, (20, 0), (30, 0), (30, 10)),
        ],
    )

    outer, _ = layer.wall_loops

    assert shapely.Polygon(outer.points).area == 100


def test_infill_fills_the_inside_of_walls_whose_third_loop_is_overhang_wall_and_leaves_a_hole_open():
    layer = Layer(
        0.4,
        0.2,
        [
            # The three walls of a body.
            square(0, 0, 30),
            square(0.4, 0.4, 29.2, LineKind.INNER_WALL),
            square(0.8, 0.8, 28.4, LineKind.OVERHANG_WALL),
            # The three walls around a hole in it.
            square(10, 10, 10),
            square(9.6, 9.6, 10.8, LineKind.INNER_WALL),
            square(9.2, 9.2, 11.6, LineKind.OVERHANG_WALL),
            line(LineKind.SPARSE_INFILL, (1.1, 5), (28.9, 5)),
        ],
    )

    assert layer.plastic.contains(shapely.Point(5, 25))
    assert not layer.plastic.contains(shapely.Point(15, 15))


def test_the_middle_of_a_thin_tube_without_infill_is_open():
    layer = Layer(0.4, 0.2, [square(0, 0, 20), square(0.4, 0.4, 19.2, LineKind.INNER_WALL)])

    assert not layer.plastic.contains(shapely.Point(10, 10))


def test_a_hole_in_an_island_stays_open_when_the_area_around_the_island_is_filled():
    layer = Layer(
        0.4,
        0.2,
        [
            square(0, 0, 30),
            line(LineKind.SPARSE_INFILL, (0.3, 5), (29.7, 5)),
            # The island: the wall around a hole, with infill against its outer side.
            square(10, 10, 10),
            line(LineKind.SPARSE_INFILL, (9.7, 11), (9.7, 19)),
        ],
    )

    assert layer.plastic.contains(shapely.Point(5, 25))
    assert not layer.plastic.contains(shapely.Point(15, 15))


@pytest.mark.parametrize(("z", "top_z"), [(0.4, 0.4), (0.5, 0.6), (0.7, None)])
def test_a_height_selects_the_layer_that_fills_it(z: float, top_z: float | None):
    layers = [Layer(top, 0.2, []) for top in (0.2, 0.4, 0.6)]

    layer = layer_at(layers, z)

    assert (layer and layer.top_z) == top_z
