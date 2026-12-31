"""Cuts a model with a plane and measures the gaps in the cut.

The plane and the window of a cut are in the coordinates of the assembly, where the parts are as modelled, before
print_rotation and xy_scale.
"""

import functools
import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import manifold3d
import numpy as np
import shapely
from build123d import Plane, Vector
from build123d.topology import Compound, Face, Shape
from numpy.typing import NDArray
from PIL import ImageColor
from scipy.spatial import KDTree

from workshop.brim_ear import cyclic_runs
from workshop.error import WorkshopError
from workshop.export import part_shapes
from workshop.image import style
from workshop.joint_check import MAX_SHARED_VOLUME
from workshop.measure.overhang import closest_point_on_edges, outline_polygon_edges, sample_edges
from workshop.mesh import TOLERANCE, mesh_shape
from workshop.model import Model
from workshop.render.drawing import AXES, VIEWS, View
from workshop.render.scene import Bounds, body_colours, enclosing_bounds, shared_solids

# The view that looks along the normal of a plane, by the axis of that normal.
CUT_VIEWS = {"x": "right", "y": "front", "z": "top"}
KERNEL_TOLERANCE = 1e-5  # In mm, for rounding in the CAD kernel.
MIN_CUT_AREA = 1e-6  # In mm2. A smaller face is rounding in the CAD kernel.
SAMPLE_SPACING = 0.05
WINDOW_HEIGHT_RATIO = 3 / 4  # Of the width of a window.
# Red, green and blue levels of the colours of the parts beyond style.PART_FILLS.
COLOUR_LEVELS = range(96, 241, 8)  # No darker, so that an ink outline shows.
MAX_CHANNEL_SPREAD = 96  # Between the highest and lowest of red, green and blue. A wider spread is not muted.
MIN_ACCENT_DISTANCE = 128  # Between RGB values. The accent colour marks overlaps, so no part is close to it.

type Point = tuple[float, float, float]


@dataclass(frozen=True)
class CutPlane:
    """A plane at a position on one axis."""

    axis: str
    """x, y or z, the axis that the plane is square to."""
    position: float
    """Where the plane crosses that axis, in mm."""

    @property
    def view(self) -> View:
        return VIEWS[CUT_VIEWS[self.axis]]

    @property
    def drawing_axes(self) -> tuple[int, int]:
        """The indices of the axes that run to the right and up in the drawing."""
        first, second = (index for index, axis in enumerate(AXES) if axis != self.axis)
        return first, second

    def point(self, right: float, up: float) -> Point:
        """The point of the plane at these coordinates in the drawing."""
        coordinates = [self.position] * 3
        coordinates[self.drawing_axes[0]] = right
        coordinates[self.drawing_axes[1]] = up
        return coordinates[0], coordinates[1], coordinates[2]


@dataclass(frozen=True)
class Window:
    """A rectangle in a cut that is four wide for three high."""

    centre: tuple[float, float]
    """In the two axes of the drawing."""
    width: float

    @property
    def height(self) -> float:
        return self.width * WINDOW_HEIGHT_RATIO


class Contact(StrEnum):
    """How two parts meet in a cut."""

    APART = "apart"
    TOUCHING = "touching"
    OVERLAPPING = "overlapping"


@dataclass(frozen=True)
class Gap:
    """The shortest distance in a cut between two neighbouring parts."""

    first: str
    second: str
    contact: Contact
    distance: float
    """In mm, and 0 unless the parts are apart."""
    first_point: Point
    """A point of the first part.

    For parts that are apart, it is the end of a shortest line that runs through no third part, and it can lie slightly
    beside the exact closest point. For overlapping parts, a point inside the area that they share.
    """
    second_point: Point
    """A point of the second part.

    For parts that are apart, it is the other end of that line, and it can lie slightly beside the exact closest point.
    For overlapping parts, the same as the first point.
    """


@dataclass(frozen=True)
class CutBody:
    """The area that one body has in a cut, with its colour."""

    polygons: list[shapely.Polygon]
    """In mm in the two axes of the drawing, at least one for each face that the plane cuts from the body."""
    colour: str


@dataclass(frozen=True)
class Cut:
    """The areas that a plane cuts from a model, and the gaps between its parts."""

    parts: dict[str, list[CutBody]]
    """The bodies that the plane meets, by the name of their part. The main body comes first, before the inlays."""
    hardware: list[CutBody]
    shared: list[CutBody]
    """The area that overlapping parts share."""
    gaps: list[Gap]


def parse_plane(text: str) -> CutPlane:
    """The plane that the text of --section gives, such as y=25.3."""
    axis, _, position = text.partition("=")
    number = parse_number(position)
    if axis.strip() not in CUT_VIEWS or number is None:
        raise WorkshopError(
            f'option --section: "{text}" is not an axis and a position. Give x, y or z and a number, such as y=25.3'
        )
    return CutPlane(axis.strip(), number)


def parse_window(text: str) -> Window:
    """The window that the text of --close-up gives, such as 50,3,12."""
    numbers = [parse_number(item) for item in text.split(",")]
    match numbers:
        case [float(right), float(up), float(width)] if width > 0:
            return Window((right, up), width)
        case _:
            raise WorkshopError(
                f'option --close-up: "{text}" is not a centre and a width. '
                "Give three numbers with a width above 0, such as 50,3,12"
            )


def parse_number(text: str) -> float | None:
    """The finite number that the text gives, or None."""
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def cut_model(model: Model, plane: CutPlane, window: Window | None = None) -> Cut:
    """The cut of the model, limited to the window when there is one.

    Stops with a message when the plane or the window meets no part.
    """
    cut_plane = Plane(
        origin=plane.point(0, 0),
        x_dir=tuple(float(index == plane.drawing_axes[0]) for index in range(3)),
        z_dir=plane.view.direction,
    )
    shapes = {part.name: part_shapes(part) for part in model.parts}
    faces = {name: [cut_faces(shape, cut_plane) for shape in bodies] for name, bodies in shapes.items()}
    if not any(itertools.chain.from_iterable(faces.values())):
        raise WorkshopError(missed_plane_message(model, plane))
    hardware = [*model.hardware, *(item for joint in model.joints for item in joint.hardware())]
    hardware_faces = [cut_faces(item.shape, cut_plane) for item in hardware]
    if window is not None:
        right, up = window.centre
        frame = Face.make_rect(
            window.width,
            window.height,
            Plane(origin=plane.point(right, up), x_dir=cut_plane.x_dir, z_dir=cut_plane.z_dir),
        )
        inside = {name: [common_faces(body, [frame]) for body in bodies] for name, bodies in faces.items()}
        if not any(itertools.chain.from_iterable(inside.values())):
            raise WorkshopError(missed_window_message(faces, plane))
        faces = inside
        hardware_faces = [common_faces(body, [frame]) for body in hardware_faces]

    parts: dict[str, list[CutBody]] = {}
    for (name, bodies), part_colour in zip(faces.items(), part_colours(len(faces)), strict=True):
        colours = body_colours(part_colour, len(bodies) - 1)
        drawn = [
            cut_body(body, plane.drawing_axes, colour) for body, colour in zip(bodies, colours, strict=True) if body
        ]
        if drawn:
            parts[name] = drawn

    gaps, shared = find_gaps({name: faces[name] for name in parts}, shapes, plane, cut_plane)
    return Cut(
        parts,
        [cut_body(body, plane.drawing_axes, style.HARDWARE) for body in hardware_faces if body],
        [cut_body(shared, plane.drawing_axes, style.ACCENT)] if shared else [],
        gaps,
    )


def part_colours(count: int) -> list[str]:
    """A colour for each of `count` parts in a cut, no two the same. The first ones are style.PART_FILLS.

    Each further colour is the muted one that is farthest from the colours before it and from the other colours of a
    drawing, and none is close to the colour of overlaps. A colour does not depend on `count`.
    """
    colours: list[str] = list(style.PART_FILLS[:count])
    if len(colours) == count:
        return colours
    candidates = np.array(list(itertools.product(COLOUR_LEVELS, repeat=3)))
    candidates = candidates[np.ptp(candidates, axis=1) <= MAX_CHANNEL_SPREAD]
    accent_distances = np.linalg.norm(candidates - ImageColor.getrgb(style.ACCENT), axis=1)
    candidates = candidates[accent_distances > MIN_ACCENT_DISTANCE]
    taken = [*colours, *style.INLAYS, style.HARDWARE, style.ACCENT, style.PAPER, style.INK]
    distances = np.min([np.linalg.norm(candidates - ImageColor.getrgb(colour), axis=1) for colour in taken], axis=0)
    while len(colours) < count:
        chosen = candidates[distances.argmax()]
        colours.append("#" + bytes(chosen.tolist()).hex())
        distances = np.minimum(distances, np.linalg.norm(candidates - chosen, axis=1))
    return colours


def find_gaps(
    body_faces: Mapping[str, Sequence[Sequence[Face]]],
    shapes: Mapping[str, Sequence[Shape]],
    plane: CutPlane,
    cut_plane: Plane,
) -> tuple[list[Gap], list[Face]]:
    """The gap of each pair of neighbouring parts, and the faces that overlapping parts share.

    Two parts are neighbours when at least one shortest line between them runs through no third part. The points of
    their gap lie on such a line. A line counts as shortest when it is at most three times TOLERANCE longer than the
    distance between the parts. So opposite a curve, the points of a gap can lie slightly beside the closest points, and
    a narrow third part that covers only the closest points does not separate the two parts. The lines are measured
    between the meshes of the parts, so close to the limit the deviation of the meshes decides whether a line counts.
    `body_faces` are the faces that `cut_plane` cuts from each body in `shapes`.
    """
    faces = {name: list(itertools.chain.from_iterable(bodies)) for name, bodies in body_faces.items()}
    compounds = {name: Compound(part) for name, part in faces.items()}
    sections = {name: cross_section(part, plane.drawing_axes) for name, part in faces.items()}

    # Measuring a box takes long, so each body is measured once, and only when a pair needs it.
    @functools.cache
    def boxed_body(name: str, index: int) -> tuple[Shape, Bounds]:
        return shapes[name][index], shape_bounds([shapes[name][index]])

    # Intersecting two solids takes long, and only a body with a face in the area can fill a part of it.
    def bodies_in(name: str, area: Sequence[Face]) -> list[tuple[Shape, Bounds]]:
        return [boxed_body(name, index) for index, body in enumerate(body_faces[name]) if common_faces(body, area)]

    gaps: list[Gap] = []
    shared: list[Face] = []
    for first, second in itertools.combinations(faces, 2):
        distance, first_point, second_point = compounds[first].distance_to_with_closest_points(compounds[second])
        contact = Contact.APART
        if distance <= KERNEL_TOLERANCE:
            contact, distance = Contact.TOUCHING, 0.0
            # A plane in a face that two parts share gives both of them that area, also where they only touch. They
            # overlap in this cut only where the plane also meets the volume that they share.
            area = common_faces(faces[first], faces[second])
            solids = list(shared_solids(bodies_in(first, area), bodies_in(second, area))) if area else []
            if sum(solid.volume for solid in solids) > MAX_SHARED_VOLUME:
                overlap = common_faces([face for solid in solids for face in cut_faces(solid, cut_plane)], area)
                if overlap:
                    contact = Contact.OVERLAPPING
                    shared += overlap
                    first_point = second_point = inner_point(overlap)
        else:
            others = [sections[third] for third in faces if third not in (first, second)]
            third_parts = manifold3d.CrossSection.batch_boolean(others, manifold3d.OpType.Add)
            middle = clear_line((sections[first], sections[second]), third_parts, distance)
            if middle is None:
                continue
            place = Vector(*plane.point(*middle))
            first_point, second_point = (compounds[name].closest_points(place)[0] for name in (first, second))
        gaps.append(
            Gap(
                first,
                second,
                contact,
                distance,
                (first_point.X, first_point.Y, first_point.Z),
                (second_point.X, second_point.Y, second_point.Z),
            )
        )
    return gaps, shared


def inner_point(faces: Sequence[Face]) -> Vector:
    """A point inside one of the faces: the centre of the largest triangle of their mesh."""
    mesh = mesh_shape(Compound(list(faces)))
    return Vector(*mesh.triangles_center[mesh.area_faces.argmax()].tolist())


def cross_section(faces: Sequence[Face], drawing_axes: tuple[int, int]) -> manifold3d.CrossSection:
    """The area of the faces in the two axes of the drawing."""
    triangles = mesh_shape(Compound(list(faces))).triangles[:, :, list(drawing_axes)]
    # A face can be meshed clockwise in these axes, and the non-zero rule fills it too.
    return manifold3d.CrossSection.non_zero(list(triangles))


def clear_line(
    sections: tuple[manifold3d.CrossSection, manifold3d.CrossSection],
    third_parts: manifold3d.CrossSection,
    distance: float,
) -> tuple[float, float] | None:
    """The middle of a shortest line between two parts that runs through no third part, or None without such a line.

    The parts are `distance` apart, and find_gaps says which lines count as shortest. The lines start on the outline of
    either part. The line in the middle of the longest run of clear lines is taken. A run follows one closed polygon of
    an outline, also across the first point of the polygon.
    """
    limit = distance + 3 * TOLERANCE  # The deviation of both meshes and the inset of sample_edges.
    wall = manifold3d.Manifold.extrude(third_parts, 1.0)
    first, second = (outline_polygon_edges(section) for section in sections)
    runs: list[tuple[float, NDArray[np.float64]]] = []
    for polygons, other_polygons in ((first, second), (second, first)):
        other_edges = np.concatenate(other_polygons)
        for edges in polygons:
            starts, ends = short_lines(edges, other_edges, limit)
            # A line crosses the outline of the third parts, or lies wholly inside them.
            crosses = [
                bool(wall.ray_cast((*start, 0.5), (*end, 0.5)))
                for start, end in zip(starts.tolist(), ends.tolist(), strict=True)
            ]
            clear = ~np.array(crosses, dtype=bool) & (np.array(third_parts.winding_number((starts + ends) / 2)) == 0)
            runs += line_runs(starts[clear], ends[clear])
    if not runs:
        return None
    # Equally long runs are told apart by their places, so that the order of the parts does not matter.
    _, middle = max(runs, key=lambda run: (round(run[0], 3), *run[1].round(3).tolist()))
    return float(middle[0]), float(middle[1])


def short_lines(
    edges: NDArray[np.float64], other_edges: NDArray[np.float64], limit: float
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """The starts and ends of the lines of at most `limit` from the edges to their closest points on the other edges."""
    points, _ = sample_edges(edges, SAMPLE_SPACING)
    other_points, _ = sample_edges(other_edges, SAMPLE_SPACING)
    # The nearest sample is at most half a spacing farther away than the outline, so most points need no exact search.
    distances, _ = KDTree(other_points).query(points)
    points = points[distances <= limit + SAMPLE_SPACING / 2]
    ends = np.array([closest_point_on_edges(point, other_edges) for point in points]).reshape(-1, 2)
    is_short = np.linalg.norm(ends - points, axis=1) <= limit
    return points[is_short], ends[is_short]


def line_runs(starts: NDArray[np.float64], ends: NDArray[np.float64]) -> list[tuple[float, NDArray[np.float64]]]:
    """For each run of lines with close starts, its length and the middle of its middle line.

    The lines are in the order of their starts round one closed polygon of an outline, so a run can go on from the last
    line to the first one.
    """
    joins_previous = np.linalg.norm(starts - np.roll(starts, 1, axis=0), axis=1) <= 2 * SAMPLE_SPACING
    runs: list[tuple[float, NDArray[np.float64]]] = []
    for run in cyclic_runs(joins_previous):
        if len(run):
            run_starts, run_ends = starts[run], ends[run]
            lengths = np.append(0.0, np.cumsum(np.linalg.norm(np.diff(run_starts, axis=0), axis=1)))
            middle = np.searchsorted(lengths, lengths[-1] / 2)
            runs.append((float(lengths[-1]), (run_starts[middle] + run_ends[middle]) / 2))
    return runs


def cut_faces(shape: Shape, plane: Plane) -> list[Face]:
    """The faces that the plane cuts from the shape."""
    return [item for item in shape.intersect(plane) or [] if isinstance(item, Face) and item.area > MIN_CUT_AREA]


def common_faces(first: Sequence[Face], second: Sequence[Face]) -> list[Face]:
    """The area that faces of one plane have in common."""
    return [
        item
        for face in first
        for other in second
        for item in face.intersect(other) or []
        if isinstance(item, Face) and item.area > MIN_CUT_AREA
    ]


def cut_body(faces: Sequence[Face], drawing_axes: tuple[int, int], colour: str) -> CutBody:
    """The faces as one body of a cut.

    Each face is outlined on its own, so that an edge between two faces of a body stays.
    """
    return CutBody([polygon for face in faces for polygon in face_polygons(face, drawing_axes)], colour)


def face_polygons(face: Face, drawing_axes: tuple[int, int]) -> list[shapely.Polygon]:
    """The area of the face in the two axes of the drawing, in mm."""
    polygons = []
    for piece in cross_section([face], drawing_axes).decompose():
        rings = [shapely.LinearRing(contour) for contour in piece.to_polygons()]
        # A piece has one outline, which runs counterclockwise, and its holes.
        outline, *holes = sorted(rings, key=lambda ring: ring.is_ccw, reverse=True)
        polygons.append(shapely.Polygon(outline, holes))
    return polygons


def format_number(number: float) -> str:
    """The number with all its digits, and a whole number without a decimal part."""
    return str(number).removesuffix(".0")


def missed_plane_message(model: Model, plane: CutPlane) -> str:
    """What to say when the plane meets no part."""
    index = AXES.index(plane.axis)
    bounds = shape_bounds([shape for part in model.parts for shape in part_shapes(part)])
    return (
        f"option --section: the plane {plane.axis} = {format_number(plane.position)} meets no part. "
        f"The parts lie from {plane.axis} = {bounds[0][index]:z.2f} to {bounds[1][index]:z.2f}. "
        "Change the position in --section"
    )


def missed_window_message(faces: Mapping[str, Sequence[Sequence[Face]]], plane: CutPlane) -> str:
    """What to say when the window holds no part of the cut."""
    bounds = shape_bounds([face for bodies in faces.values() for body in bodies for face in body])
    ranges = " and ".join(
        f"from {AXES[index]} = {bounds[0][index]:z.2f} to {bounds[1][index]:z.2f}" for index in plane.drawing_axes
    )
    return f"option --close-up: the window holds no part. In this cut the parts lie {ranges}. Change --close-up"


def shape_bounds(shapes: Sequence[Shape]) -> Bounds:
    """The smallest box that encloses the shapes."""
    boxes = [shape.bounding_box() for shape in shapes]
    return enclosing_bounds([np.array([tuple(box.min), tuple(box.max)]) for box in boxes])
