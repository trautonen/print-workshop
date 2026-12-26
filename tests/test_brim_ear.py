import numpy as np
import pytest
from build123d import Axis, Box, Cylinder, Polygon, Pos, RectangleRounded, chamfer, extrude, fillet

from workshop.error import WorkshopError
from workshop.mesh import mesh_part
from workshop.model import BrimEars, Part

EARS = BrimEars(10)
type Point = tuple[float, float]


def assert_ears_at(part: Part, expected: list[Point]) -> None:
    centres = mesh_part(part).ear_centres
    assert len(centres) == len(expected)
    distances = np.linalg.norm(centres[:, None] - np.array(expected), axis=2)
    # Every expected position has its own ear.
    assert sorted(distances.argmin(axis=0)) == list(range(len(expected)))
    assert distances.min(axis=0).max() < 0.3


def four_corners(x: float, y: float) -> list[Point]:
    return [(-x, -y), (-x, y), (x, -y), (x, y)]


@pytest.mark.parametrize(("diameter", "gap"), [(100, None), (10, 10)])
def test_values_that_bambu_studio_cannot_take_are_refused(diameter: float, gap: float | None):
    with pytest.raises(WorkshopError, match="part block:"):
        Part("block", Box(20, 10, 5), brim_ears=BrimEars(diameter, gap))


def test_each_rounded_corner_gets_one_ear():
    block = extrude(RectangleRounded(40, 20, 4), 5)

    # The middle of each arc.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(18.83, 8.83))


def test_each_chamfer_of_a_box_gets_one_ear():
    box = Box(40, 20, 5)
    block = chamfer(box.edges().filter_by(Axis.Z), 1)

    # The middle of each chamfer.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(19.5, 9.5))


def test_a_slanted_end_gets_an_ear_at_each_corner():
    outline = Polygon((0, 0), (40, 0), (30, 10), (0, 10), align=None)

    assert_ears_at(Part("wedge", extrude(outline, 5), brim_ears=EARS), [(0, 0), (40, 0), (30, 10), (0, 10)])


def test_a_turned_and_scaled_part_has_its_ears_where_it_prints():
    part = Part("block", Box(40, 20, 5), print_rotation=(0, 0, 90), xy_scale=1.05, brim_ears=EARS)

    assert_ears_at(part, four_corners(10.5, 21))


def test_a_box_on_feet_gets_ears_on_its_outermost_corners_only():
    box = Pos(0, 0, 4) * Box(45, 25, 4)
    for x in (-20, 0, 20):
        for y in (-10, 10):
            box += Pos(x, y, 1) * Box(5, 5, 2)

    assert_ears_at(Part("box", box, brim_ears=EARS), four_corners(22.5, 12.5))


def test_a_round_part_gets_four_ears():
    assert_ears_at(Part("disc", Cylinder(10, 5), brim_ears=EARS), four_corners(7.07, 7.07))


def test_rounded_bottom_edges_do_not_hide_the_flat_face():
    box = Box(40, 20, 10)
    block = fillet(box.edges().group_by(Axis.Z)[0], 2)

    # The corners of the flat face.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(18, 8))


def test_a_part_without_a_flat_face_on_the_plate_is_refused():
    part = Part("wedge", Box(20, 10, 5), print_rotation=(45, 0, 0), brim_ears=EARS)

    with pytest.raises(WorkshopError, match="part wedge:"):
        mesh_part(part)


def test_an_inlay_that_reaches_further_on_the_plate_counts_towards_the_outline():
    body = Pos(0, 0, 1) * Box(20, 10, 2)
    tab = Pos(12, 0, 0.5) * Box(4, 10, 1)

    part = Part("block", body, inlays={"tab": tab}, brim_ears=EARS)

    assert_ears_at(part, [(-10, -5), (-10, 5), (14, -5), (14, 5)])
