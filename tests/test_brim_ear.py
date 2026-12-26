import math

import numpy as np
import pytest
from build123d import (
    Axis,
    Box,
    CenterArc,
    Cylinder,
    Line,
    Polyline,
    Pos,
    Rectangle,
    RectangleRounded,
    RegularPolygon,
    Rot,
    Sketch,
    SlotOverall,
    ThreePointArc,
    Torus,
    chamfer,
    extrude,
    fillet,
    make_face,
)
from build123d.topology import Shape

from workshop.error import WorkshopError
from workshop.mesh import mesh_part
from workshop.model import BrimEars, Part

EARS = BrimEars(10)


def assert_ears_at(part: Part, expected: list[tuple[float, float]]) -> None:
    centres = mesh_part(part).ear_centres
    assert len(centres) == len(expected)
    distances = np.linalg.norm(centres[:, None] - np.array(expected), axis=2)
    # Every expected position has its own ear.
    assert sorted(distances.argmin(axis=0)) == list(range(len(expected)))
    assert distances.min(axis=0).max() < 0.3


def four_corners(x: float, y: float) -> list[tuple[float, float]]:
    return [(-x, -y), (-x, y), (x, -y), (x, y)]


@pytest.mark.parametrize(
    ("diameter", "gap", "allowed_range"),
    [
        (4.9, None, "5 to 20"),
        (20.1, None, "5 to 20"),
        (float("nan"), None, "5 to 20"),
        (10, -0.1, "0 to 2"),
        (10, 2.1, "0 to 2"),
        (10, float("nan"), "0 to 2"),
    ],
)
def test_values_that_bambu_studio_cannot_take_are_refused(diameter: float, gap: float | None, allowed_range: str):
    with pytest.raises(WorkshopError, match=f"part block: .*{allowed_range}"):
        Part("block", Box(20, 10, 5), brim_ears=BrimEars(diameter, gap))


def test_the_limits_themselves_are_accepted():
    Part("block", Box(20, 10, 5), brim_ears=BrimEars(5, 0))
    Part("block", Box(20, 10, 5), brim_ears=BrimEars(20, 2))


def test_each_rounded_corner_gets_one_ear():
    block = extrude(RectangleRounded(40, 20, 4), 5)

    # The middle of each arc.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(18.83, 8.83))


def triangle() -> Sketch:
    return make_face(Polyline((0, 0), (40, 0), (0, 10), close=True))


def test_a_rounded_tip_sharper_than_30_degrees_gets_one_ear():
    outline = Sketch(fillet(triangle().vertices(), 1).faces())

    part = Part("wing", extrude(outline, 5), brim_ears=EARS)

    # The middle of each arc.
    assert_ears_at(part, [(0.29, 0.29), (32.87, 0.88), (0.38, 9.51)])


def test_a_sharp_tip_gets_an_ear():
    assert_ears_at(Part("wing", extrude(triangle(), 5), brim_ears=EARS), [(0, 0), (40, 0), (0, 10)])


@pytest.mark.parametrize("angle", [0, 10])
def test_every_corner_of_a_twelve_sided_part_gets_an_ear(angle: float):
    plate = extrude(RegularPolygon(20, 12), 5)
    corners = [
        (20 * math.cos(math.radians(angle + 30 * i)), 20 * math.sin(math.radians(angle + 30 * i))) for i in range(12)
    ]

    assert_ears_at(Part("plate", plate, print_rotation=(0, 0, angle), brim_ears=EARS), corners)


def test_a_half_round_end_is_not_one_corner():
    slot = extrude(SlotOverall(40, 20), 5)

    # The diagonal directions.
    assert_ears_at(Part("slot", slot, brim_ears=EARS), four_corners(17.07, 7.07))


def test_a_small_chamfer_gets_one_ear_in_its_middle():
    box = Box(40, 20, 5)
    block = chamfer(box.edges().filter_by(Axis.Z), 1)

    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(19.5, 9.5))


def test_a_thin_upright_wall_gets_ears():
    assert_ears_at(Part("wall", Box(40, 0.45, 20), brim_ears=EARS), four_corners(20, 0.225))


def test_both_corners_of_a_narrow_end_get_an_ear():
    outline = make_face(Polyline((0, 0), (40, 0), (30, 1.5), (0, 1.5), close=True))

    part = Part("wall", extrude(outline, 5), brim_ears=EARS)

    assert_ears_at(part, [(0, 0), (0, 1.5), (40, 0)])


def test_each_rounded_corner_of_a_sector_gets_one_ear():
    outline = make_face(
        [Line((0, 0), (40, 0)), CenterArc((0, 0), 40, 0, 90), Line((0, 40), (0, 0))],
    )
    sector = extrude(Sketch(fillet(outline.vertices(), 2).faces()), 5)

    # The middle of each arc.
    assert_ears_at(Part("sector", sector, brim_ears=EARS), [(0.59, 0.59), (39.4, 0.62), (0.62, 39.4)])


def test_a_gently_curved_side_gets_no_ear_of_its_own():
    outline = make_face(
        [
            Line((-20, 0), (20, 0)),
            Line((20, 0), (18, 30)),
            ThreePointArc((18, 30), (0, 33), (-18, 30)),
            Line((-18, 30), (-20, 0)),
        ]
    )

    part = Part("plate", extrude(outline, 5), brim_ears=EARS)

    assert_ears_at(part, [(-20, 0), (20, 0), (18, 30), (-18, 30)])


def test_a_narrow_end_with_rounded_corners_gets_two_ears():
    strap = Rectangle(40, 3)
    outline = fillet(strap.vertices().group_by(Axis.X)[-1], 0.5)

    part = Part("strap", extrude(Sketch(outline.faces()), 5), brim_ears=EARS)

    assert_ears_at(part, [(-20, -1.5), (-20, 1.5), (19.85, -1.35), (19.85, 1.35)])


def test_a_box_on_feet_gets_ears_on_its_outermost_corners_only():
    box = Pos(0, 0, 4) * Box(45, 25, 4)
    for x in (-20, 0, 20):
        for y in (-10, 10):
            box += Pos(x, y, 1) * Box(5, 5, 2)

    assert_ears_at(Part("box", box, brim_ears=EARS), four_corners(22.5, 12.5))


def test_a_round_part_gets_four_ears():
    assert_ears_at(Part("disc", Cylinder(10, 5), brim_ears=EARS), four_corners(7.07, 7.07))


def box_on_two_rods() -> Shape:
    box = Pos(0, 0, 5) * Box(40, 30, 5)
    rod = Rot(0, 90, 0) * Cylinder(3, 40)
    return box + Pos(0, -10, 0) * rod + Pos(0, 10, 0) * rod


def test_rounded_bottom_edges_do_not_hide_the_flat_face():
    box = Box(40, 20, 10)
    block = fillet(box.edges().group_by(Axis.Z)[0], 2)

    # The corners of the flat face.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(18, 8))


@pytest.mark.parametrize(
    "part",
    [
        Part("wedge", Box(20, 10, 5), print_rotation=(45, 0, 0), brim_ears=EARS),
        Part("rod", Cylinder(5, 30), print_rotation=(90, 0, 0), brim_ears=EARS),
        Part("roller", Cylinder(100, 30), print_rotation=(90, 0, 0), brim_ears=EARS),
        Part("cradle", box_on_two_rods(), brim_ears=EARS),
        Part("ring", Torus(20, 2), brim_ears=EARS),
    ],
    ids=["on an edge", "cylinder on its side", "large cylinder on its side", "on two cylinders", "torus lying flat"],
)
def test_a_part_without_a_flat_face_on_the_plate_is_refused(part: Part):
    with pytest.raises(WorkshopError, match=f"part {part.name}:"):
        mesh_part(part)


def test_an_inlay_that_reaches_further_on_the_plate_counts_towards_the_outline():
    body = Pos(0, 0, 1) * Box(20, 10, 2)
    tab = Pos(12, 0, 0.5) * Box(4, 10, 1)

    part = Part("block", body, inlays={"tab": tab}, brim_ears=EARS)

    assert_ears_at(part, [(-10, -5), (-10, 5), (14, -5), (14, 5)])
