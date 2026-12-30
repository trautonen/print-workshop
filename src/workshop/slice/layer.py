"""The sliced layers of a part, described in the same way for every slicer.

X and Y are in millimetres on the plate, from its front left corner, and Z is the height above the plate.
"""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry


class LineKind(StrEnum):
    """What a slicer prints a line as."""

    OUTER_WALL = "outer wall"
    INNER_WALL = "inner wall"
    OVERHANG_WALL = "overhang wall"
    BRIDGE = "bridge"
    INTERNAL_BRIDGE = "internal bridge"
    INTERNAL_SOLID_INFILL = "internal solid infill"
    FLOATING_VERTICAL_SHELL = "floating vertical shell"
    SPARSE_INFILL = "sparse infill"
    TOP_SURFACE = "top surface"
    BOTTOM_SURFACE = "bottom surface"
    GAP_INFILL = "gap infill"
    IRONING = "ironing"
    BRIM = "brim"
    SKIRT = "skirt"
    SUPPORT = "support"
    SUPPORT_INTERFACE = "support interface"
    SUPPORT_TRANSITION = "support transition"
    SUPPORT_IRONING = "support ironing"
    PRIME_TOWER = "prime tower"
    CUSTOM = "custom"


WALL_KINDS = frozenset({LineKind.OUTER_WALL, LineKind.INNER_WALL, LineKind.OVERHANG_WALL})
INFILL_AND_SURFACE_KINDS = frozenset(
    {
        LineKind.BRIDGE,
        LineKind.INTERNAL_BRIDGE,
        LineKind.INTERNAL_SOLID_INFILL,
        LineKind.FLOATING_VERTICAL_SHELL,
        LineKind.SPARSE_INFILL,
        LineKind.TOP_SURFACE,
        LineKind.BOTTOM_SURFACE,
        LineKind.GAP_INFILL,
    }
)
NON_SUPPORTING_KINDS = frozenset({LineKind.CUSTOM, LineKind.SKIRT, LineKind.BRIM})
# A gap beside a line is half the line's width from it, apart from the rounding of the computed area.
BORDER_TOLERANCE = 0.001

type LineStrings = tuple[NDArray[np.object_], NDArray[np.float64]]
"""The line string of each of a number of lines, and half of the width of each, in the same order."""
type SupportingLines = LineStrings
"""The line string of each line that something can rest on, and half of the width of each."""


@dataclass(frozen=True)
class Extrusion:
    """A line of plastic of one kind and width, printed without a travel."""

    kind: LineKind
    width: float
    points: NDArray[np.float64]
    """X and Y (n, 2) in print order, at least two."""
    continues: bool
    """Whether it starts where the extrusion before it in the layer ends, without a travel."""


@dataclass(frozen=True)
class WallLoop:
    """A wall that ends where it starts."""

    points: NDArray[np.float64]
    """X and Y (n, 2) in print order. The first is where the printing of the loop starts."""
    width: float
    """The line width at the start."""

    @cached_property
    def ring(self) -> shapely.LinearRing:
        return shapely.LinearRing(self.points)


@dataclass(frozen=True)
class Layer:
    """One layer of a sliced part."""

    top_z: float
    height: float
    extrusions: Sequence[Extrusion]
    """In print order."""

    @cached_property
    def wall_loops(self) -> list[WallLoop]:
        return closed_wall_loops(self.extrusions)

    @cached_property
    def supporting_lines(self) -> SupportingLines:
        return supporting_lines(self.extrusions)

    @cached_property
    def plastic(self) -> BaseGeometry:
        return plastic_area(self)


@dataclass(frozen=True)
class SlicedPart:
    """The layers of a sliced file, and where its object lies on the plate."""

    layers: Sequence[Layer]
    """From the plate upwards."""
    to_plate: NDArray[np.float64]
    """The 4x4 matrix that moves a point of the object's first body from its 3MF coordinates onto the plate."""


def layer_at(layers: Sequence[Layer], z: float) -> Layer | None:
    """The layer that contains a height above the plate, or None above the part.

    The layers go from the plate upwards. A height at the top of a layer is in that layer.
    """
    index = bisect_left(layers, z, key=lambda layer: layer.top_z)
    return layers[index] if index < len(layers) else None


def closed_wall_loops(extrusions: Sequence[Extrusion]) -> list[WallLoop]:
    """The closed wall loops among the extrusions of a layer.

    Wall extrusions that continue each other are one loop, also where an outer or inner wall changes to overhang wall
    and back. An outer wall and an inner wall are never in one loop. An inner wall that continues an outer wall starts
    a loop of its own. A loop is closed when its ends are less than a line width apart.
    """
    walls: list[list[Extrusion]] = []
    wall: list[Extrusion] = []
    for extrusion in extrusions:
        if extrusion.kind not in WALL_KINDS:
            wall = []
            continue
        kinds = ({extrusion.kind} | {extrusion.kind for extrusion in wall}) - {LineKind.OVERHANG_WALL}
        if wall and extrusion.continues and len(kinds) <= 1:
            wall.append(extrusion)
        else:
            wall = [extrusion]
            walls.append(wall)

    loops = []
    for wall in walls:
        points = joined_points(wall)
        width = wall[0].width
        if len(points) > 2 and np.linalg.norm(points[-1] - points[0]) < width:
            loops.append(WallLoop(points, width))
    return loops


def joined_points(extrusions: Sequence[Extrusion]) -> NDArray[np.float64]:
    """X and Y (n, 2) of extrusions that continue each other, with each point where two meet given once."""
    return np.concatenate([extrusions[0].points, *(extrusion.points[1:] for extrusion in extrusions[1:])])


def plastic_area(layer: Layer) -> BaseGeometry:
    """The area that the plastic of a layer covers.

    It is the area of the lines at their width, except custom, skirt and brim lines, together with each gap enclosed by
    that area that a line of infill or surface borders. A gap that only walls or support border stays open, because it
    is a hole, the middle of a tube or open air. A region that walls enclose without any infill therefore counts as
    open.
    """
    lines, half_widths = layer.supporting_lines
    pieces = shapely.get_parts(shapely.union_all(shapely.buffer(lines, half_widths)))
    gaps = enclosed_gaps(pieces)
    infill, infill_half_widths = supporting_lines(
        [extrusion for extrusion in layer.extrusions if extrusion.kind in INFILL_AND_SURFACE_KINDS]
    )
    reach = infill_half_widths + BORDER_TOLERANCE
    _, bordered = shapely.STRtree(gaps).query(infill, predicate="dwithin", distance=reach)
    return shapely.coverage_union_all([*pieces, *gaps[np.unique(bordered)]])


def enclosed_gaps(pieces: NDArray[np.object_]) -> NDArray[np.object_]:
    """The open regions that the separate polygons of an area enclose.

    A polygon inside a ring of another one is cut out of that ring together with all that it encloses, so that its own
    gaps are not part of the gap around it.
    """
    rings, polygon_of_ring = shapely.get_rings(pieces, return_index=True)
    # The rings of each polygon follow each other, with its exterior first.
    is_exterior = np.diff(polygon_of_ring, prepend=-1) != 0
    # The types of shapely.polygons also allow a single polygon as the result, and asarray gives the type of an array.
    outlines = np.asarray(shapely.polygons(rings[is_exterior]))
    gaps = np.asarray(shapely.polygons(rings[~is_exterior]))
    around, inside = shapely.STRtree(outlines).query(gaps, predicate="contains")
    for index in np.unique(around):
        gaps[index] = shapely.difference(gaps[index], shapely.union_all(outlines[inside[around == index]]))
    return shapely.get_parts(gaps)


def supporting_lines(extrusions: Sequence[Extrusion]) -> SupportingLines:
    """The line string of each extrusion that something can rest on, and half of its width."""
    return line_strings([extrusion for extrusion in extrusions if extrusion.kind not in NON_SUPPORTING_KINDS])


def line_strings(extrusions: Sequence[Extrusion]) -> LineStrings:
    """The line string of each extrusion, and half of the width of each, in the order of the extrusions."""
    lines = np.array([shapely.LineString(extrusion.points) for extrusion in extrusions], dtype=object)
    return lines, np.array([extrusion.width / 2 for extrusion in extrusions])
