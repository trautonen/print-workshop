import math
from collections.abc import Sequence

import numpy as np
import pytest
import trimesh
from build123d import Box, Pos
from slice_helper import line, square

from workshop.check import CheckResult, Level
from workshop.mesh import mesh_part
from workshop.model import Part, SeamStroke
from workshop.slice.check import bridge_results, seam_results, wall_results
from workshop.slice.layer import Extrusion, Layer, LineKind, SlicedPart


def stack(*layers: list[Extrusion]) -> list[Layer]:
    return [Layer(0.2 * number, 0.2, extrusions) for number, extrusions in enumerate(layers, start=1)]


def warnings(results: Sequence[CheckResult]) -> list[CheckResult]:
    return [result for result in results if result.level == Level.WARNING]


# Two walls with a gap of 10 mm between them.
SUPPORTS = [
    line(LineKind.OUTER_WALL, (0, 0), (0, 5)),
    line(LineKind.OUTER_WALL, (10, 0), (10, 5)),
]


@pytest.mark.parametrize(
    ("bridge", "warned"),
    [
        ([line(LineKind.BRIDGE, (0, 2), (10, 2))], False),
        ([line(LineKind.BRIDGE, (0, 2), (7, 2))], True),
        # One straight line in two extrusions, which meet over air.
        ([line(LineKind.BRIDGE, (0, 2), (5, 2)), line(LineKind.BRIDGE, (5, 2), (10, 2), continues=True)], False),
        # Turns two corners over air, with both ends on the left support.
        ([line(LineKind.BRIDGE, (0, 2), (7, 2), (7, 2.4), (0, 2.4))], True),
    ],
)
def test_a_bridge_needs_support_at_both_ends(bridge: list[Extrusion], warned: bool):
    results = bridge_results("block", stack(SUPPORTS, bridge))

    assert bool(warnings(results)) == warned


@pytest.mark.parametrize(
    ("kind", "is_first", "warned"),
    [(LineKind.INNER_WALL, True, False), (LineKind.INNER_WALL, False, True), (LineKind.BRIDGE, True, True)],
)
def test_a_bridge_end_rests_only_on_an_earlier_line_of_its_layer(kind: LineKind, is_first: bool, warned: bool):
    # Beside the loose end of the bridge, and too short to be judged when it is a bridge line itself.
    beside = line(kind, (7.3, 1.7), (7.3, 2.3))
    bridge = line(LineKind.BRIDGE, (0, 2), (7, 2))
    layer = [beside, bridge] if is_first else [bridge, beside]

    results = bridge_results("block", stack(SUPPORTS, layer))

    assert bool(warnings(results)) == warned


# Two boxes with a gap of 4 mm between them, each with two lines of sparse infill.
BOXES = [
    square(0, 0, 10),
    square(14, 0, 10),
    *(line(LineKind.SPARSE_INFILL, (left, y), (left + 10, y)) for left in (0, 14) for y in (2, 8)),
]


@pytest.mark.parametrize(
    ("points", "levels"),
    [
        # Inside a box, over the sparse infill.
        ([(3, 5), (7, 5)], []),
        # From one box to the other, across the gap.
        ([(5, 5), (19, 5)], [Level.INFORMATION]),
        # As short as the step between two bridge lines, wholly over air.
        ([(12, 5), (12, 5.6)], []),
    ],
)
def test_a_good_bridge_gives_no_warning(points: list[tuple[float, float]], levels: list[Level]):
    bridge = line(LineKind.BRIDGE, *points)

    results = bridge_results("block", stack(BOXES, [bridge]))

    assert [result.level for result in results] == levels


@pytest.mark.parametrize(("left", "warned"), [(0, False), (-2, True)])
def test_a_wall_loop_is_reported_when_it_starts_over_air(left: float, warned: bool):
    # The same loop both times, apart from where it lies: its start is on the wall below or 2 mm beside it.
    results = wall_results("block", stack([square(0, 0, 10)], [square(left, 0, 10)]))

    assert bool(results) == warned


@pytest.mark.parametrize(
    ("kind", "start", "warned"),
    [
        (LineKind.OUTER_WALL, (-5, -5), False),
        (LineKind.OUTER_WALL, (-5, 5), True),
        (LineKind.OVERHANG_WALL, (-5, 5), True),
    ],
)
def test_a_seam_is_reported_when_it_starts_away_from_the_paint(
    kind: LineKind, start: tuple[float, float], warned: bool
):
    # Painted up the front left edge of a block from (-5, -5) to (5, 5), which lies turned and moved on the plate.
    edge = np.array([(-5.0, -5, 0), (-5, -5, 2)])

    def paint(vertices: np.ndarray, triangles: np.ndarray) -> list[SeamStroke]:
        return [SeamStroke(np.ones(len(triangles), dtype=bool), edge)]

    mesh = mesh_part(Part("block", Pos(0, 0, 1) * Box(10, 10, 2), seam=paint))
    quarter_turn = trimesh.transformations.rotation_matrix(math.pi / 2, (0, 0, 1))
    to_plate = trimesh.transformations.translation_matrix((100, 50, 0)) @ quarter_turn
    x, y = start
    corners = [(x, y, 0), (x, -y, 0), (-x, -y, 0), (-x, y, 0), (x, y, 0)]
    wall = line(kind, *trimesh.transform_points(corners, to_plate)[:, :2].tolist())
    # Another loop of the layer, far from the paint.
    elsewhere = square(120, 70, 5)

    results = seam_results(mesh, SlicedPart(stack([wall, elsewhere]), to_plate))

    assert bool(results) == warned
