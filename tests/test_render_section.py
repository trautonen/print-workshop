import math
from typing import TYPE_CHECKING

import pytest
from build123d import Align, Box, Cylinder, Polyline, Pos, extrude, make_face
from build123d.topology import Shape
from conftest import import_render

from workshop.model import Model, Part

if TYPE_CHECKING:
    from workshop.render.section import Contact, Cut

section_module = import_render("section")


def cut_two(first: Shape, second: Shape, plane: str) -> "Cut":
    model = Model(parts=[Part("first", first), Part("second", second)])
    return section_module.cut_model(model, section_module.parse_plane(plane))


def prism(*corners: tuple[float, float]) -> Shape:
    """A body 10 mm long in Y with the outline through the corners in X and Z."""
    outline = Polyline(*((x, 0, z) for x, z in corners), close=True)
    return extrude(make_face(outline), 10, dir=(0, 1, 0))


def test_the_gap_between_sloped_faces_is_the_perpendicular_distance_at_its_place():
    # Both faces slope at 45 degrees, and the second one lies 0.4 mm to the left of the first one.
    below = prism((0, 0), (10, 0), (10, 10))
    above = prism((-0.4, 0), (9.6, 10), (-0.4, 10))

    [gap] = cut_two(below, above, "y=3").gaps

    assert gap.contact == section_module.Contact.APART
    assert gap.distance == pytest.approx(0.4 * math.cos(math.radians(45)))
    x, y, z = gap.first_point
    assert y == pytest.approx(3)
    assert x == pytest.approx(z)
    assert gap.second_point == pytest.approx((x - 0.2, 3, z + 0.2))


def test_parts_with_a_third_part_between_them_are_not_neighbours():
    # The three blocks in a row stand on one base, so their corners line up with each other and with its top.
    block = Box(10, 10, 10, align=Align.MIN)
    parts = [Part(name, Pos(11 * index, 0, 2) * block) for index, name in enumerate(("left", "middle", "right"))]
    model = Model(parts=[*parts, Part("base", Box(32, 10, 2, align=Align.MIN))])

    gaps = section_module.cut_model(model, section_module.parse_plane("y=5")).gaps

    assert [(gap.first, gap.second) for gap in gaps] == [
        ("left", "middle"),
        ("left", "base"),
        ("middle", "right"),
        ("middle", "base"),
        ("right", "base"),
    ]


def test_parts_stay_neighbours_when_a_third_part_blocks_only_some_of_the_shortest_lines():
    cube = Box(10, 10, 10, align=Align.MIN)
    block = Pos(11, 0, 5) * Box(8, 10, 5, align=Align.MIN)
    model = Model(parts=[Part("left", cube), Part("right", Pos(20, 0, 0) * cube), Part("block", block)])

    gaps = section_module.cut_model(model, section_module.parse_plane("y=5")).gaps

    [gap] = [gap for gap in gaps if (gap.first, gap.second) == ("left", "right")]
    assert gap.distance == pytest.approx(10)
    assert gap.first_point[2] < 5


def test_a_pin_stays_a_neighbour_of_its_sleeve_when_a_third_part_covers_one_side():
    pin = Cylinder(5, 10)
    sleeve = Cylinder(7, 10) - Cylinder(6, 10)
    # Only on the side of positive y.
    half_ring = (Cylinder(5.7, 10) - Cylinder(5.3, 10)) - Pos(0, -10, 0) * Box(20, 20, 10)
    model = Model(parts=[Part("pin", pin), Part("sleeve", sleeve), Part("half_ring", half_ring)])

    gaps = section_module.cut_model(model, section_module.parse_plane("z=0")).gaps

    [gap] = [gap for gap in gaps if (gap.first, gap.second) == ("pin", "sleeve")]
    assert gap.distance == pytest.approx(1)
    assert gap.first_point[1] < 0
    assert gap.second_point[1] < 0


@pytest.mark.parametrize(
    ("second_x", "contact"),
    [(10, section_module.Contact.TOUCHING), (8, section_module.Contact.OVERLAPPING)],
    ids=["a shared face in the plane", "a shared volume"],
)
def test_parts_overlap_only_when_they_share_volume(second_x: float, contact: "Contact"):
    block = Box(10, 10, 10, align=Align.MIN)

    cut = cut_two(block, Pos(second_x, 0, 0) * block, "x=10")

    assert [gap.contact for gap in cut.gaps] == [contact]
    assert bool(cut.shared) == (contact == section_module.Contact.OVERLAPPING)


def test_a_cut_in_a_contact_face_shows_only_the_area_where_a_pin_reaches_into_the_other_part():
    plate = Box(40, 40, 5, align=Align.MIN)
    pin = Pos(30, 30, 4) * Box(2, 2, 1, align=Align.MIN)

    cut = cut_two(plate, Pos(0, 0, 5) * plate + pin, "z=5")

    [gap] = cut.gaps
    assert gap.contact == section_module.Contact.OVERLAPPING
    assert sum(polygon.area for body in cut.shared for polygon in body.polygons) == pytest.approx(4)
    x, y, _ = gap.first_point
    assert 30 < x < 32
    assert 30 < y < 32
