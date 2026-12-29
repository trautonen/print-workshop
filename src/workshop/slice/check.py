"""Finds lines and seams in the layers of a sliced part that will print badly."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
import shapely
import trimesh
from numpy.typing import NDArray

from workshop.check import CheckResult, Level
from workshop.mesh import PartMesh
from workshop.seam import painted_pieces
from workshop.slice.layer import (
    Extrusion,
    Layer,
    LineKind,
    SlicedPart,
    SupportingLines,
    joined_points,
    supporting_lines,
)

BRIDGE_KINDS = frozenset({LineKind.BRIDGE, LineKind.INTERNAL_BRIDGE})
COLLINEAR_TOLERANCE = 0.01  # G-code rounds coordinates, so the pieces of one straight line are not exactly on it.
# A loop passes the paint when it comes within half its line width and this of it. An inner wall lies about a line width
# further in, so it does not come that near.
PAINT_MARGIN = 0.1
# Every seam of the painted Gridfinity and storage grid examples starts within 0.75 mm of its paint.
MAX_SEAM_DISTANCE = 1.0


@dataclass(frozen=True)
class BridgeLine:
    """A straight line that the slicer labels as bridge."""

    first_extrusion: int
    """The index in the layer of the first extrusion of the continuous bridge that the line belongs to."""
    width: float
    start: NDArray[np.float64]
    end: NDArray[np.float64]


@dataclass(frozen=True)
class MeasuredPlace:
    """A place on a layer where a check measured something."""

    severity: float
    """How bad it is, in millimetres.

    The bridge check stores the length of a stretch over air. The wall check stores the distance of a loop's start from
    the plastic below, and the seam check its distance from the paint.
    """
    z: float
    point: NDArray[np.float64]
    """X and Y on the plate."""

    def __str__(self) -> str:
        return f"at z {self.z:g}, x {self.point[0]:.1f} y {self.point[1]:.1f}"


@dataclass(frozen=True)
class MeasuredResult(CheckResult):
    """A result of a slice check, with the places that it is about."""

    places: Sequence[MeasuredPlace]
    title: str
    """What an image calls a single one of the places."""


@dataclass(frozen=True)
class Wording:
    """How the result about one kind of finding is worded."""

    title: str
    """What an image calls a single one of the places."""
    message: str
    """A format string. Its field `worst` is the worst place. Its field `counted` is the number of places with the
    first of the `subjects` after one and the second after more.
    """
    subjects: tuple[str, str] = ("", "")


def bridge_results(part_name: str, layers: Sequence[Layer]) -> list[MeasuredResult]:
    """A warning about bridge lines that end over air, and the longest stretch of a bridge over air as information."""
    unsupported: list[MeasuredPlace] = []
    longest: list[MeasuredPlace] = []
    for below, layer in pairwise(layers):
        for line in bridge_lines(layer.extrusions):
            stretches = stretches_over_air(line, below)
            if not len(stretches):
                continue
            longest_stretch = max(stretches, key=lambda stretch: stretch.length)
            if longest_stretch.length > line.width:
                centre = shapely.get_coordinates(longest_stretch.centroid)[0]
                longest.append(MeasuredPlace(longest_stretch.length, layer.top_z, centre))
            loose_ends = [
                MeasuredPlace(
                    stretches[np.argmin(shapely.distance(stretches, shapely.Point(end)))].length, layer.top_z, end
                )
                for end in (line.start, line.end)
                if not is_supported(end, line, layer, below)
            ]
            if loose_ends:
                unsupported.append(max(loose_ends, key=lambda place: place.severity))

    warnings = worst_results(
        part_name,
        Level.WARNING,
        unsupported,
        Wording(
            "bridge line ends over air",
            "{counted} over air, the worst with {worst.severity:.1f} mm over air {worst}. "
            "Check the sliced file or support the ends in the shape",
            ("bridge line ends", "bridge lines end"),
        ),
    )
    return warnings + worst_results(
        part_name,
        Level.INFORMATION,
        longest,
        Wording(
            "bridge over air",
            "the longest stretch of a bridge over air is {worst.severity:.1f} mm {worst}. "
            "Check that the filament bridges that far",
        ),
    )


def wall_results(part_name: str, layers: Sequence[Layer]) -> list[MeasuredResult]:
    """A warning about wall loops whose printing starts over air."""
    places = []
    for below, layer in pairwise(layers):
        for loop in layer.wall_loops:
            start = shapely.Point(loop.points[0])
            if not is_near_plastic(start, below, loop.width / 2):
                places.append(MeasuredPlace(below.plastic.distance(start), layer.top_z, loop.points[0]))
    return worst_results(
        part_name,
        Level.WARNING,
        places,
        Wording(
            "wall loop starts over air",
            "{counted} over air, the worst {worst.severity:.1f} mm from the plastic below {worst}. "
            "Check the sliced file or support the wall in the shape",
            ("wall loop starts", "wall loops start"),
        ),
    )


def seam_results(mesh: PartMesh, sliced_part: SlicedPart) -> list[MeasuredResult]:
    """A warning about wall loops that pass the painted seam and start away from it."""
    pieces = painted_pieces(mesh.body.vertices, mesh.body.faces, mesh.seam_codes)
    if not len(pieces):
        return []
    pieces = trimesh.transform_points(pieces.reshape(-1, 3), sliced_part.to_plate).reshape(-1, 3, 3)
    painted_mesh = trimesh.Trimesh(**trimesh.triangles.to_kwargs(pieces))
    places = []
    for layer in sliced_part.layers:
        paint = cut_at(painted_mesh, layer.top_z - layer.height / 2)
        if paint.is_empty:
            continue
        for loop in layer.wall_loops:
            if not shapely.dwithin(loop.ring, paint, loop.width / 2 + PAINT_MARGIN):
                continue
            distance = paint.distance(shapely.Point(loop.points[0]))
            if distance > MAX_SEAM_DISTANCE:
                places.append(MeasuredPlace(distance, layer.top_z, loop.points[0]))
    return worst_results(
        mesh.part.name,
        Level.WARNING,
        places,
        Wording(
            "seam away from the paint",
            "{counted} away from the painted seam, the worst {worst.severity:.1f} mm {worst}. "
            "Check the sliced file or move the painted seam",
            ("seam is", "seams are"),
        ),
    )


def worst_results(
    part_name: str, level: Level, places: Sequence[MeasuredPlace], wording: Wording
) -> list[MeasuredResult]:
    """The result about the worst of the measured places of a part, or no result without places."""
    if not places:
        return []
    worst = max(places, key=lambda place: place.severity)
    one, several = wording.subjects
    counted = f"{len(places)} {one if len(places) == 1 else several}"
    message = wording.message.format(counted=counted, worst=worst)
    return [MeasuredResult("part", part_name, level, message, places, wording.title)]


def bridge_lines(extrusions: Sequence[Extrusion]) -> Iterator[BridgeLine]:
    """The straight lines that the slicer labels as bridge in a layer, also those that span several extrusions.

    Bambu Studio gives bridges over sparse infill the same label. stretches_over_air tells them apart by the plastic
    below.
    """
    bridges: list[tuple[int, list[Extrusion]]] = []
    bridge: list[Extrusion] = []
    for index, extrusion in enumerate(extrusions):
        if extrusion.kind != LineKind.BRIDGE:
            bridge = []
        elif bridge and extrusion.continues:
            bridge.append(extrusion)
        else:
            bridge = [extrusion]
            bridges.append((index, bridge))
    for first, bridge in bridges:
        # Joins the pieces of a straight line, and splits it at a corner and where it turns back.
        line = shapely.LineString(joined_points(bridge)).simplify(COLLINEAR_TOLERANCE, preserve_topology=False)
        for start, end in pairwise(shapely.get_coordinates(line)):
            yield BridgeLine(first, bridge[0].width, start, end)


def stretches_over_air(line: BridgeLine, below: Layer) -> NDArray[np.object_]:
    """The stretches of the line outside the plastic below, as line strings.

    Empty for a line of at most two line widths, or with at most one line width over air. That leaves out the short
    steps between two bridge lines.
    """
    whole = shapely.LineString([line.start, line.end])
    if whole.length > 2 * line.width:
        outside = whole.difference(below.plastic)
        if outside.length > line.width:
            return shapely.get_parts(outside)
    return np.array([], dtype=object)


def is_supported(end: NDArray[np.float64], line: BridgeLine, layer: Layer, below: Layer) -> bool:
    """Whether this end of the bridge line rests on the plastic below or on an earlier line of its own layer."""
    point = shapely.Point(end)
    if is_near_plastic(point, below, line.width / 2):
        return True
    # Other bridge lines do not count, or lines that all end in air would hold each other up.
    earlier = [
        extrusion for extrusion in layer.extrusions[: line.first_extrusion] if extrusion.kind not in BRIDGE_KINDS
    ]
    return is_near_lines(point, supporting_lines(earlier), line.width / 2)


def is_near_plastic(point: shapely.Point, layer: Layer, reach: float) -> bool:
    """Whether the point is at most `reach` from the plastic of the layer."""
    # The lines answer for most points, and the area takes much longer to build.
    return is_near_lines(point, layer.supporting_lines, reach) or bool(shapely.dwithin(layer.plastic, point, reach))


def is_near_lines(point: shapely.Point, supporting_lines: SupportingLines, reach: float) -> bool:
    """Whether the point is at most `reach` from a line at its width."""
    lines, half_widths = supporting_lines
    return bool(np.any(shapely.distance(lines, point) <= reach + half_widths))


def cut_at(mesh: trimesh.Trimesh, z: float) -> shapely.MultiLineString:
    """The lines along which the plane at height z cuts the mesh, in X and Y."""
    segments = np.asarray(trimesh.intersections.mesh_plane(mesh, (0, 0, 1), (0, 0, z)))
    return shapely.MultiLineString(list(segments[:, :, :2]))
