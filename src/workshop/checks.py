"""Checks the meshes that are printed."""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from workshop.meshes import PartMesh
from workshop.printers import Printer

ROUNDING = 0.001  # In mm, so that a part of exactly the printer's size fits.


class Level(StrEnum):
    WARNING = "warning"
    PROBLEM = "problem"


@dataclass(frozen=True)
class CheckResult:
    part: str
    level: Level
    message: str

    def __str__(self) -> str:
        return f"{self.part}: {self.level}: {self.message}"


def check_part(mesh: PartMesh, printer: Printer) -> list[CheckResult]:
    part = mesh.part
    results = []

    def report(level: Level, message: str) -> None:
        results.append(CheckResult(part.name, level, message))

    for name, body in {"body": mesh.body, **mesh.inlays}.items():
        if not body.is_volume:
            report(Level.PROBLEM, f"the mesh of {name} is not closed")
    if mesh.body.body_count != part.bodies:
        report(Level.PROBLEM, f"the mesh has {mesh.body.body_count} separate bodies, expected {part.bodies}")

    bounds = np.array([body.bounds for body in (mesh.body, *mesh.inlays.values())])
    size = bounds[:, 1].max(axis=0) - bounds[:, 0].min(axis=0)
    width, length, height = (float(value) - ROUNDING for value in size)
    size_text = " x ".join(f"{value:.1f}" for value in size)
    fitting = [nozzle.name for nozzle in printer.nozzles if nozzle.fits(width, length, height)]
    if not fitting:
        report(Level.PROBLEM, f"{size_text} mm does not fit the {printer.name}")
    elif len(fitting) < len(printer.nozzles):
        report(Level.WARNING, f"{size_text} mm fits only the {' and '.join(fitting)} nozzle of the {printer.name}")
    return results
