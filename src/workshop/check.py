"""Checks the meshes that are printed."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

import numpy as np

from workshop.error import WorkshopError
from workshop.measure.overhang import SAMPLING_ERROR, find_largest_overhang
from workshop.measure.solid import join_solid
from workshop.measure.wall import MAX_MEASURED_THICKNESS, find_thinnest_wall
from workshop.mesh import TOLERANCE, PartMesh
from workshop.model import Part
from workshop.printer import Printer

ROUNDING = 0.001  # In mm, so that a part of exactly the printer's size fits.


class Level(StrEnum):
    """How serious a check result is."""

    WARNING = "warning"
    PROBLEM = "problem"
    INFORMATION = "information"


@dataclass(frozen=True)
class CheckResult:
    """A warning, problem or piece of information that a check found in a part or joint."""

    kind: Literal["part", "joint"]
    name: str
    level: Level
    message: str

    def __str__(self) -> str:
        return f"{self.kind} {self.name}: {self.level}: {self.message}"


@dataclass(frozen=True)
class LayerHeights:
    """The layer heights that one part is measured or sliced with, in mm."""

    layer_height: float
    first_layer_height: float


def part_layer_heights(part: Part, layer_height: float | None = None) -> LayerHeights:
    """The layer heights of the part. A `layer_height`, the value of --layer-height, replaces both of them.

    Stops with a message when the layer height is smaller than TOLERANCE.
    """
    if layer_height is None:
        first_layer_height = part.layer_height if part.first_layer_height is None else part.first_layer_height
        heights = LayerHeights(part.layer_height, first_layer_height)
        height_source, advice = f"part {part.name}: layer_height", "Change layer_height or leave it out"
    else:
        heights = LayerHeights(layer_height, layer_height)
        height_source, advice = "option --layer-height:", "Change --layer-height"
    if heights.layer_height < TOLERANCE:
        raise WorkshopError(
            f"{height_source} {heights.layer_height:g} mm is smaller than the mesh accuracy of {TOLERANCE:g} mm. "
            f"{advice}"
        )
    return heights


def part_results(mesh: PartMesh, printer: Printer) -> list[CheckResult]:
    """The warnings and problems of a part's meshes on the printer."""
    part = mesh.part
    results = []

    def report(level: Level, message: str) -> None:
        results.append(CheckResult("part", part.name, level, message))

    for name, body in {"body": mesh.body, **mesh.inlays}.items():
        if not body.is_volume:
            report(
                Level.PROBLEM,
                f"the mesh of {name} is not closed. Remove edges and corners where the shape narrows to nothing",
            )
    if mesh.body.body_count != part.bodies:
        report(
            Level.PROBLEM,
            f"the mesh has {mesh.body.body_count} separate bodies instead of {part.bodies}. "
            f"Join the bodies or set bodies to {mesh.body.body_count}",
        )

    bounds = np.array([body.bounds for body in (mesh.body, *mesh.inlays.values())])
    size = bounds[:, 1].max(axis=0) - bounds[:, 0].min(axis=0)
    width, length, height = (float(value) - ROUNDING for value in size)
    size_text = " x ".join(f"{value:.1f}" for value in size)
    fitting = [nozzle.name for nozzle in printer.nozzles if nozzle.fits(width, length, height)]
    if not fitting:
        report(
            Level.PROBLEM,
            f"{size_text} mm does not fit the {printer.name}. Make the part smaller or turn it with print_rotation",
        )
    elif len(fitting) < len(printer.nozzles):
        report(
            Level.WARNING,
            f"{size_text} mm fits only the {' and '.join(fitting)} nozzle of the {printer.name}. "
            "Make the part smaller to print it with every nozzle",
        )
    return results


def measure_results(mesh: PartMesh, layer_height: float | None = None) -> list[CheckResult]:
    """The part's thinnest wall and largest overhang, as information. None of them for a mesh that is not closed.

    The overhang is measured with the part's layer heights. A `layer_height` replaces both of them. Stops with a
    message when the layer height of the measurement is smaller than TOLERANCE.
    """
    solid = join_solid(mesh)
    if solid is None:
        return []

    heights = part_layer_heights(mesh.part, layer_height)

    wall = find_thinnest_wall(solid)
    if wall is None:
        wall_message = f"no wall with nearly parallel sides is thinner than {MAX_MEASURED_THICKNESS:g} mm"
    else:
        x, y, z = wall.position
        wall_message = f"thinnest wall is {wall.thickness:.2f} mm at height {z:z.1f} mm, x {x:z.1f}, y {y:z.1f}"

    overhang = find_largest_overhang(solid, heights.layer_height, heights.first_layer_height)
    if overhang is None:
        overhang_message = f"no {heights.layer_height:g} mm layer overhangs by more than {SAMPLING_ERROR:g} mm"
    else:
        x, y, z = overhang.position
        overhang_message = (
            f"largest overhang in one {heights.layer_height:g} mm layer is {overhang.reach:.2f} mm "
            f"at height {z:z.1f} mm, x {x:z.1f}, y {y:z.1f}"
        )

    return [
        CheckResult("part", mesh.part.name, Level.INFORMATION, message) for message in (wall_message, overhang_message)
    ]
