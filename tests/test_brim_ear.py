import math
from dataclasses import dataclass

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


def turned(points: list[Point], angle: float) -> list[Point]:
    cosine, sine = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [(x * cosine - y * sine, x * sine + y * cosine) for x, y in points]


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


def test_each_chamfer_of_a_box_gets_one_ear():
    box = Box(40, 20, 5)
    block = chamfer(box.edges().filter_by(Axis.Z), 1)

    # The middle of each chamfer.
    assert_ears_at(Part("block", block, brim_ears=EARS), four_corners(19.5, 9.5))


@dataclass(frozen=True)
class TreatedPolygon:
    """An anticlockwise polygon with some of its corners chamfered or rounded."""

    corners: list[Point]
    treated: tuple[int, ...] = ()
    chamfer_size: float = 0
    radius: float = 0
    min_expected_turn: float = 25
    """A vertex or arc that turns at least this many degrees needs an ear."""


def towards(start: Point, end: Point, distance: float) -> Point:
    share = distance / math.dist(start, end)
    return (start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share)


def draw(polygon: TreatedPolygon) -> tuple[Sketch, list[Point]]:
    """The outline of a polygon and the corners that need an ear: sharp vertices and the middles of arcs."""
    points: list[Point] = []
    for index, corner in enumerate(polygon.corners):
        if polygon.chamfer_size and index in polygon.treated:
            neighbours = (polygon.corners[index - 1], polygon.corners[(index + 1) % len(polygon.corners)])
            points += [towards(corner, neighbour, polygon.chamfer_size) for neighbour in neighbours]
        else:
            points.append(corner)
    outline = make_face(Polyline(*points, close=True))
    rounded = [polygon.corners[index] for index in polygon.treated] if polygon.radius else []
    if rounded:
        vertices = [
            vertex
            for vertex in outline.vertices()
            if any(math.dist((vertex.X, vertex.Y), corner) < 0.001 for corner in rounded)
        ]
        outline = Sketch(fillet(vertices, polygon.radius).faces())
    expected = []
    for index, point in enumerate(points):
        previous, following = points[index - 1], points[(index + 1) % len(points)]
        first, second = towards(point, previous, 1), towards(point, following, 1)
        inside_angle = 2 * math.asin(math.dist(first, second) / 2)
        if 180 - math.degrees(inside_angle) < polygon.min_expected_turn:
            continue
        if point in rounded:
            middle = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
            point = towards(point, middle, polygon.radius * (1 / math.sin(inside_angle / 2) - 1))
        expected.append(point)
    return outline, expected


def strap_polygons() -> dict[str, TreatedPolygon]:
    polygons = {}
    for width in (0.5, 0.9, 1.5, 2, 2.5, 3, 4.5, 8, 20):
        # How far the upper corner of one end is set back from the lower one, as a share of the width.
        for slant in (0, 0.5, 1.5):
            corners = [(0, 0), (60, 0), (60 - slant * width, width), (0, width)]
            name = f"{width} mm strap slanted {slant}"
            treated = (0, 1, 2, 3)
            polygons[f"{name}, sharp"] = TreatedPolygon(corners)
            polygons[f"{name}, small chamfers"] = TreatedPolygon(corners, treated, chamfer_size=0.15 * width)
            polygons[f"{name}, large chamfers"] = TreatedPolygon(corners, treated, chamfer_size=0.4 * width)
            polygons[f"{name}, rounded"] = TreatedPolygon(corners, treated, radius=0.2 * width)
        point = (60 + width / 2, width / 2)
        polygons[f"{width} mm strap with a point"] = TreatedPolygon([(0, 0), (60, 0), point, (60, width), (0, width)])
    return polygons


def tip_polygons() -> dict[str, TreatedPolygon]:
    polygons = {}
    for angle in (2, 3, 4, 5, 10, 20, 30):
        half_width = 60 * math.tan(math.radians(angle / 2))
        corners = [(0, -half_width), (60, 0), (0, half_width)]
        name = f"{angle} degree tip"
        polygons[f"{name}, sharp"] = TreatedPolygon(corners)
        polygons[f"{name}, small chamfer"] = TreatedPolygon(corners, (1,), chamfer_size=3)
        polygons[f"{name}, large chamfer"] = TreatedPolygon(corners, (1,), chamfer_size=20)
        polygons[f"{name}, rounded"] = TreatedPolygon(corners, (1,), radius=0.3)
    return polygons


def faceted_corner() -> TreatedPolygon:
    """A rectangle with one corner cut into facets 0.8 mm long, between five vertices that turn 18 degrees each."""
    corners: list[Point] = [(0, 0), (30, 0)]
    for heading in (18, 36, 54, 72):
        x, y = corners[-1]
        corners.append((x + 0.8 * math.cos(math.radians(heading)), y + 0.8 * math.sin(math.radians(heading))))
    corners += [(corners[-1][0], 20), (0, 20)]
    return TreatedPolygon(corners, min_expected_turn=0)


POLYGONS = {
    **strap_polygons(),
    **tip_polygons(),
    "small square with chamfers": TreatedPolygon([(0, 0), (3, 0), (3, 3), (0, 3)], (0, 1, 2, 3), chamfer_size=0.8),
    "faceted corner": faceted_corner(),
    "small twelve-sided polygon": TreatedPolygon(
        [(3 * math.cos(math.radians(30 * i)), 3 * math.sin(math.radians(30 * i))) for i in range(12)]
    ),
}


@pytest.mark.parametrize("angle", [0, 10, 45])
@pytest.mark.parametrize("polygon", POLYGONS.values(), ids=POLYGONS.keys())
def test_every_corner_has_an_ear_nearby_and_distant_corners_have_their_own(polygon: TreatedPolygon, angle: float):
    outline, expected = draw(polygon)

    centres = mesh_part(Part("plate", extrude(outline, 5), print_rotation=(0, 0, angle), brim_ears=EARS)).ear_centres

    corners = np.array(turned(expected, angle))
    distances = np.linalg.norm(corners[:, None] - centres, axis=2)
    assert distances.min(axis=1).max() <= 2.5
    nearest = distances.argmin(axis=1)
    apart = np.linalg.norm(corners[:, None] - corners, axis=2) > 2.5
    assert not np.any(apart & (nearest[:, None] == nearest))


def test_an_edge_of_exactly_2_mm_gives_the_same_ears_at_every_rotation():
    outline = make_face(Polyline((0, 0), (40, 0), (45, 4), (45, 6), (40, 10), (0, 10), close=True))

    counts = [
        len(mesh_part(Part("plate", extrude(outline, 5), print_rotation=(0, 0, angle), brim_ears=EARS)).ear_centres)
        for angle in (0, 10, 30, 45, 90, 137)
    ]

    assert len(set(counts)) == 1, counts


def test_each_rounded_corner_and_the_bulging_side_of_a_sector_get_one_ear():
    outline = make_face(
        [Line((0, 0), (40, 0)), CenterArc((0, 0), 40, 0, 90), Line((0, 40), (0, 0))],
    )
    sector = extrude(Sketch(fillet(outline.vertices(), 2).faces()), 5)

    # The middle of each arc.
    assert_ears_at(Part("sector", sector, brim_ears=EARS), [(0.59, 0.59), (39.4, 0.62), (0.62, 39.4), (28.28, 28.28)])


def test_a_narrow_end_with_rounded_corners_gets_two_ears():
    strap = Rectangle(40, 3)
    outline = fillet(strap.vertices().group_by(Axis.X)[-1], 0.5)

    part = Part("strap", extrude(Sketch(outline.faces()), 5), brim_ears=EARS)

    assert_ears_at(part, [(-20, -1.5), (-20, 1.5), (19.85, -1.35), (19.85, 1.35)])


@pytest.mark.parametrize(("lower", "upper", "angle"), [(5, 10, 0), (12, 3, 0), (5, 6, 0), (5, 10, 30)])
def test_touching_rounded_corners_of_different_radii_get_an_ear_each(lower: float, upper: float, angle: float):
    width = lower + upper
    outline = make_face(
        [
            Line((-20, 0), (20 - lower, 0)),
            CenterArc((20 - lower, lower), lower, 270, 90),
            CenterArc((20 - upper, width - upper), upper, 0, 90),
            Line((20 - upper, width), (-20, width)),
            Line((-20, width), (-20, 0)),
        ]
    )

    part = Part("strap", extrude(outline, 5), print_rotation=(0, 0, angle), brim_ears=EARS)

    # The sharp corners and the middle of each arc.
    inset = 1 - math.sqrt(0.5)
    corners = [(-20, 0), (-20, width), (20 - lower * inset, lower * inset), (20 - upper * inset, width - upper * inset)]
    assert_ears_at(part, turned(corners, angle))


def test_a_rounded_corner_that_ends_at_a_sharp_one_gets_an_ear():
    outline = make_face(
        [
            Line((-20, 0), (20, 0)),
            CenterArc((10, 0), 10, 0, 90),
            Line((10, 10), (-20, 10)),
            Line((-20, 10), (-20, 0)),
        ]
    )

    part = Part("plate", extrude(outline, 5), brim_ears=EARS)

    # The last one is the middle of the arc.
    assert_ears_at(part, [(-20, 0), (-20, 10), (20, 0), (17.07, 7.07)])


@dataclass(frozen=True)
class Vertex:
    """A vertex where the outline turns by an angle in degrees."""

    turn: float


@dataclass(frozen=True)
class Edge:
    """A straight piece of the outline."""

    length: float


@dataclass(frozen=True)
class Arc:
    """A round piece of the outline, which turns by an angle in degrees."""

    radius: float
    turn: float


type CornerPiece = Vertex | Edge | Arc


def plate_with_corner(pieces: list[CornerPiece]) -> tuple[Sketch, list[Point]]:
    """A plate whose lower right corner is drawn from the pieces, and the corners that need an ear.

    The lower right one of those corners is the middle of the arc that turns furthest.
    """
    curves: list[Line | CenterArc] = [Line((0, 0), (30, 0))]
    point, heading = (30.0, 0.0), 0.0
    arc_middles = {}
    for piece in [*pieces, Edge(30)]:
        if isinstance(piece, Vertex):
            heading += piece.turn
            continue
        direction = math.radians(heading)
        if isinstance(piece, Edge):
            end = (point[0] + piece.length * math.cos(direction), point[1] + piece.length * math.sin(direction))
            curve = Line(point, end)
        else:
            centre = (point[0] - piece.radius * math.sin(direction), point[1] + piece.radius * math.cos(direction))
            curve = CenterArc(centre, piece.radius, heading - 90, piece.turn)
            arc_middles[piece.turn] = ((curve @ 0.5).X, (curve @ 0.5).Y)
            heading += piece.turn
        curves.append(curve)
        point = ((curve @ 1).X, (curve @ 1).Y)
    curves += [Line(point, (0, point[1])), Line((0, point[1]), (0, 0))]
    return make_face(curves), [(0, 0), (0, point[1]), point, arc_middles[max(arc_middles)]]


@pytest.mark.parametrize(
    "pieces",
    [
        [Arc(5, 20), Arc(20, 50), Arc(5, 20)],
        [Arc(200, 5), Vertex(10), Arc(20, 60), Vertex(10), Arc(200, 5)],
    ],
    ids=["between tighter arcs", "between small turns and wide arcs"],
)
def test_a_rounded_corner_gets_its_ear_whatever_lies_beside_it(pieces: list[CornerPiece]):
    outline, expected = plate_with_corner(pieces)

    assert_ears_at(Part("plate", extrude(outline, 5), brim_ears=EARS), expected)


def test_sharp_turns_with_a_short_arc_between_them_share_one_ear():
    outline, expected = plate_with_corner([Vertex(24), Arc(4, 24), Vertex(24)])

    assert_ears_at(Part("plate", extrude(outline, 5), brim_ears=EARS), expected)


def test_every_rounded_corner_of_a_fourteen_sided_part_gets_an_ear():
    outline = Sketch(fillet(RegularPolygon(40, 14).vertices(), 2).faces())

    part = Part("plate", extrude(outline, 5), brim_ears=EARS)

    # The middle of each arc.
    distance = 40 - 2 * (1 / math.cos(math.pi / 14) - 1)
    angles = [2 * math.pi * i / 14 for i in range(14)]
    assert_ears_at(part, [(distance * math.cos(angle), distance * math.sin(angle)) for angle in angles])


@pytest.mark.parametrize(
    ("width", "length", "radius", "angle"),
    [(200, 100, 0.1, 0), (200, 100, 0.1, 10), (250, 250, 0.2, 10), (250, 250, 0.15, 40)],
)
def test_each_very_small_rounded_corner_of_a_large_plate_gets_one_ear(
    width: float, length: float, radius: float, angle: float
):
    outline = Sketch(fillet(Rectangle(width, length).vertices(), radius).faces())

    part = Part("plate", extrude(outline, 5), print_rotation=(0, 0, angle), brim_ears=EARS)

    assert_ears_at(part, turned(four_corners(width / 2, length / 2), angle))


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
