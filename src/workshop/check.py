"""Checks the meshes that are printed."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

import numpy as np

from workshop.mesh import PartMesh
from workshop.printer import Printer

ROUNDING = 0.001  # In mm, so that a part of exactly the printer's size fits.


class Level(StrEnum):
    """How serious a check result is."""

    INFORMATION = "information"
    WARNING = "warning"
    PROBLEM = "problem"


@dataclass(frozen=True)
class CheckResult:
    """A problem, warning or fact that a check found in a part or joint."""

    kind: Literal["part", "joint"]
    name: str
    level: Level
    message: str

    def __str__(self) -> str:
        return f"{self.kind} {self.name}: {self.level}: {self.message}"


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
