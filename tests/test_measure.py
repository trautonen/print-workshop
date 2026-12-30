import math
from collections.abc import Mapping

import manifold3d
import pytest
from build123d import Align, Box, Cylinder, Polyline, Pos, Torus, extrude, make_face
from build123d.topology import Shape

from workshop.check import LayerHeights, measure_results, part_layer_heights
from workshop.error import WorkshopError
from workshop.measure.overhang import find_largest_overhang
from workshop.measure.solid import join_solid
from workshop.measure.wall import find_thinnest_wall
from workshop.mesh import TOLERANCE, mesh_part
from workshop.model import Part

CORNER = (Align.MIN, Align.MIN, Align.MIN)
BOTTOM = (Align.CENTER, Align.CENTER, Align.MIN)


def block(corner: tuple[float, float, float], size: tuple[float, float, float]) -> Shape:
    """A box with its lowest corner at `corner`."""
    return Pos(*corner) * Box(*size, align=CORNER)


def solid_of(shape: Shape, inlays: Mapping[str, Shape] | None = None) -> manifold3d.Manifold:
    solid = join_solid(mesh_part(Part("part", shape, inlays=inlays or {})))
    assert solid is not None
    return solid


def slope_of_45_degrees() -> Shape:
    """A 4 mm high block with one side that leans out at 45 degrees."""
    profile = Polyline((0, 0, 0), (5, 0, 0), (9, 0, 4), (0, 0, 4), close=True)
    return extrude(make_face(profile), 10, dir=(0, 1, 0))


def test_a_thin_rib_on_a_plate_is_the_thinnest_wall():
    plate = block((0, 0, 0), (20, 20, 5))
    ribs = block((3, 0, 5), (2, 20, 4)) + block((9, 0, 5), (0.8, 20, 4))

    wall = find_thinnest_wall(solid_of(plate + ribs))

    assert wall is not None
    assert wall.thickness == pytest.approx(0.8, abs=0.01)
    assert wall.position[2] > 5


def test_a_tapered_edge_is_not_a_thin_wall():
    # The two long faces meet at 6 degrees.
    wedge = extrude(make_face(Polyline((0, 0), (20, 0), (20, 20 * math.tan(math.radians(6))), close=True)), 10)

    assert find_thinnest_wall(solid_of(wedge)) is None


def test_a_thin_rib_with_slightly_sloped_sides_is_a_wall():
    foot_width, height = 1.2, 4
    top_width = foot_width - 2 * height * math.tan(math.radians(3))
    profile = Polyline(
        (10 - foot_width / 2, 0, 5),
        (10 + foot_width / 2, 0, 5),
        (10 + top_width / 2, 0, 5 + height),
        (10 - top_width / 2, 0, 5 + height),
        close=True,
    )
    rib = extrude(make_face(profile), 20, dir=(0, 1, 0))

    wall = find_thinnest_wall(solid_of(block((0, 0, 0), (20, 20, 5)) + rib))

    assert wall is not None
    assert top_width <= wall.thickness <= foot_width


def test_a_post_that_flares_out_to_its_flat_base_has_no_thin_wall():
    # The side of the 4 mm post runs out to the bottom face along a concave curve of 10 mm radius.
    foot = Cylinder(12, 10, align=BOTTOM) - Pos(0, 0, 10) * Torus(12, 10)

    assert find_thinnest_wall(solid_of(foot + Pos(0, 0, 10) * Cylinder(2, 5, align=BOTTOM))) is None


def test_a_rib_on_a_crowned_strip_is_the_thinnest_wall():
    # The top of the 1.5 mm high and 15 mm long strip is an arc of 200 mm radius that runs out to the flat bottom.
    crown = Pos(0, 0, 1.5 - 200) * Cylinder(200, 15, rotation=(90, 0, 0))
    strip = crown & block((-30, -7.5, 0), (60, 15, 2))

    wall = find_thinnest_wall(solid_of(strip + block((-0.5, -7.5, 1), (1, 15, 4))))

    assert wall is not None
    assert wall.thickness == pytest.approx(1, abs=0.01)


def test_the_floor_of_a_pocket_that_an_inlay_fills_is_not_a_wall():
    pocket = block((5, 5, 1), (10, 10, 4))

    assert find_thinnest_wall(solid_of(block((0, 0, 0), (20, 20, 5)) - pocket, {"filling": pocket})) is None


def test_a_shelf_overhangs_by_its_reach():
    post = block((0, 0, 0), (2, 10, 7))
    shelves = block((0, 0, 4), (5, 10, 1)) + block((0, 0, 7), (3, 10, 1))

    overhang = find_largest_overhang(solid_of(post + shelves), layer_height=0.2, first_layer_height=0.2)

    assert overhang is not None
    assert overhang.reach == pytest.approx(3, abs=0.01)
    assert overhang.position[0] == pytest.approx(5, abs=0.01)
    assert overhang.position[2] == pytest.approx(4.1)


def test_a_shelf_supported_at_one_end_of_its_free_edge_is_an_overhang():
    walls = block((0, 0, 0), (2, 10, 5)) + block((0, 0, 0), (5, 2, 5))

    solid = solid_of(walls + block((0, 0, 4), (5, 10, 1)))

    overhang = find_largest_overhang(solid, layer_height=0.2, first_layer_height=0.2)

    assert overhang is not None
    assert overhang.reach == pytest.approx(3, abs=0.01)


def test_a_ledge_narrower_than_a_layer_height_is_an_overhang():
    ledge = Cylinder(5, 4, align=BOTTOM) + Pos(0, 0, 4) * Cylinder(5.15, 1, align=BOTTOM)

    overhang = find_largest_overhang(solid_of(ledge), layer_height=0.2, first_layer_height=0.2)

    assert overhang is not None
    assert overhang.reach == pytest.approx(0.15, abs=0.01)


def test_a_slope_of_45_degrees_overhangs_by_one_layer_height():
    overhang = find_largest_overhang(solid_of(slope_of_45_degrees()), layer_height=0.08, first_layer_height=0.08)

    assert overhang is not None
    assert overhang.reach == pytest.approx(0.08, abs=0.001)


def test_the_layer_on_a_thicker_first_layer_reaches_out_furthest():
    overhang = find_largest_overhang(solid_of(slope_of_45_degrees()), layer_height=0.08, first_layer_height=0.16)

    assert overhang is not None
    assert overhang.reach == pytest.approx(0.12, abs=0.001)
    assert overhang.position[2] == pytest.approx(0.2)


@pytest.mark.parametrize(
    ("first_layer_height", "layer_height", "heights"),
    [
        (0.16, 0.12, LayerHeights(0.12, 0.12)),
        (0.16, None, LayerHeights(0.08, 0.16)),
        (None, None, LayerHeights(0.08, 0.08)),
    ],
    ids=["the option replaces both heights", "the part's own heights", "a first layer like the others"],
)
def test_which_layer_heights_apply_to_a_part(
    first_layer_height: float | None, layer_height: float | None, heights: LayerHeights
):
    part = Part("part", block((0, 0, 0), (5, 5, 1)), layer_height=0.08, first_layer_height=first_layer_height)

    assert part_layer_heights(part, layer_height) == heights


def test_a_layer_height_below_the_mesh_accuracy_stops_the_measurement():
    mesh = mesh_part(Part("part", block((0, 0, 0), (5, 5, 1)), layer_height=TOLERANCE / 2))

    with pytest.raises(WorkshopError):
        measure_results(mesh)


def test_a_straight_bridge_is_not_an_overhang():
    bridge = block((0, 0, 0), (2, 5, 4)) + block((12, 0, 0), (2, 5, 4)) + block((0, 0, 4), (14, 5, 1))

    assert find_largest_overhang(solid_of(bridge), layer_height=0.2, first_layer_height=0.2) is None


def test_a_bridge_that_stands_out_past_its_pillars_is_not_an_overhang():
    pillars = block((0, 0.1, 0), (2, 4.8, 4)) + block((12, 0.1, 0), (2, 4.8, 4))

    solid = solid_of(pillars + block((0, 0, 4), (14, 5, 1)))

    overhang = find_largest_overhang(solid, layer_height=0.2, first_layer_height=0.2)

    assert overhang is None or overhang.reach < 0.11
