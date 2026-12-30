"""Reads a sliced 3MF file of Bambu Studio or OrcaSlicer into the layers that it prints."""

import math
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import NoReturn
from xml.etree import ElementTree

import numpy as np
import trimesh
from numpy.typing import NDArray

from workshop.error import WorkshopError
from workshop.slice.image import Slicer
from workshop.slice.layer import Extrusion, Layer, LineKind, SlicedPart

GCODE_ENTRY = "Metadata/plate_1.gcode"
SETTINGS_ENTRY = "Metadata/model_settings.config"
MODEL_ENTRY = "3D/3dmodel.model"
MODEL_NAMESPACE = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
EXECUTABLE_BLOCK_START = "; EXECUTABLE_BLOCK_START"
ARC_TOLERANCE = 0.002  # How far a straight piece of an arc may be from the arc.

type Point = tuple[float, float]
"""X and Y."""


class Comment(StrEnum):
    """What a comment in the G-code tells."""

    FEATURE = "feature"
    TOP_Z = "top z"
    HEIGHT = "height"
    WIDTH = "width"


@dataclass(frozen=True)
class Adapter:
    """What the G-code of one slicer calls things."""

    comments: Mapping[str, Comment]
    """By the text of the comment before its colon."""
    features: Mapping[str, LineKind]


# The names of the features that both slicers print.
SHARED_FEATURES = {
    "Outer wall": LineKind.OUTER_WALL,
    "Inner wall": LineKind.INNER_WALL,
    "Overhang wall": LineKind.OVERHANG_WALL,
    "Bridge": LineKind.BRIDGE,
    "Internal solid infill": LineKind.INTERNAL_SOLID_INFILL,
    "Sparse infill": LineKind.SPARSE_INFILL,
    "Top surface": LineKind.TOP_SURFACE,
    "Bottom surface": LineKind.BOTTOM_SURFACE,
    "Gap infill": LineKind.GAP_INFILL,
    "Ironing": LineKind.IRONING,
    "Brim": LineKind.BRIM,
    "Skirt": LineKind.SKIRT,
    "Support": LineKind.SUPPORT,
    "Support interface": LineKind.SUPPORT_INTERFACE,
    "Support transition": LineKind.SUPPORT_TRANSITION,
    "Prime tower": LineKind.PRIME_TOWER,
    "Custom": LineKind.CUSTOM,
}
BAMBU_COMMENTS = {
    "; FEATURE": Comment.FEATURE,
    "; Z_HEIGHT": Comment.TOP_Z,
    "; LAYER_HEIGHT": Comment.HEIGHT,
    "; LINE_WIDTH": Comment.WIDTH,
}
ADAPTERS = {
    Slicer.BAMBU: Adapter(
        BAMBU_COMMENTS,
        {
            **SHARED_FEATURES,
            "Floating vertical shell": LineKind.FLOATING_VERTICAL_SHELL,
            "Support ironing": LineKind.SUPPORT_IRONING,
            "Flush": LineKind.CUSTOM,
        },
    ),
    # OrcaSlicer writes Bambu Studio's comments for Bambu Lab printers and its own for others.
    Slicer.ORCA: Adapter(
        {
            **BAMBU_COMMENTS,
            ";TYPE": Comment.FEATURE,
            ";Z": Comment.TOP_Z,
            ";HEIGHT": Comment.HEIGHT,
            ";WIDTH": Comment.WIDTH,
        },
        {**SHARED_FEATURES, "Internal Bridge": LineKind.INTERNAL_BRIDGE},
    ),
}


def read_sliced_file(path: Path, slicer: Slicer) -> SlicedPart:
    """The layers of the first plate of a sliced 3MF file, and where its object lies on the plate."""
    with zipfile.ZipFile(path) as archive:
        gcode = archive.read(GCODE_ENTRY).decode()
        to_plate = read_placement(archive)
    return SlicedPart(read_layers(gcode.splitlines(), slicer, path.name), to_plate)


def read_layers(gcode: Iterable[str], slicer: Slicer, file_name: str) -> list[Layer]:
    """The layers that the lines of a G-code file of the slicer print. Errors name the file `file_name`.

    Lines before the first layer, such as the purge lines of the start G-code, are left out.
    """
    lines = iter(gcode)
    if not any(line.startswith(EXECUTABLE_BLOCK_START) for line in lines):
        raise WorkshopError(f"file {file_name}: it has no executable block. Slice the file again")
    reader = LayerReader(slicer, file_name)
    for line in lines:
        reader.read(line.strip())
    reader.end_layer()
    if not reader.layers:
        raise WorkshopError(
            f"file {file_name}: it has no layers. Correct the comments of {slicer} in src/workshop/slice/gcode.py"
        )
    return reader.layers


def read_placement(archive: zipfile.ZipFile) -> NDArray[np.float64]:
    """The 4x4 matrix that moves a point of the first body from its 3MF coordinates onto the plate.

    The slicer centres a body when it loads it, by the body's source offset. It then places the body in its object by
    the matrix of the body, and the object on the plate by the transform of the build item.
    """
    settings = ElementTree.fromstring(archive.read(SETTINGS_ENTRY))
    values = {item.get("key"): item.get("value", "") for item in settings.findall("object/part[1]/metadata")}
    offset = np.array([float(values[f"source_offset_{axis}"]) for axis in "xyz"])
    body_matrix = np.array(values["matrix"].split(), dtype=float).reshape(4, 4)

    model = ElementTree.fromstring(archive.read(MODEL_ENTRY))
    item = model.findall("m:build/m:item", MODEL_NAMESPACE)[0]
    item_matrix = np.eye(4)
    # A 3MF transform lists the images of the X, Y and Z axes and then the translation.
    item_matrix[:3] = np.array(item.attrib["transform"].split(), dtype=float).reshape(4, 3).T
    return item_matrix @ body_matrix @ trimesh.transformations.translation_matrix(-offset)


@dataclass(frozen=True)
class CollectedExtrusion:
    """An extrusion of the layer that is being read."""

    kind: LineKind
    width: float
    points: list[Point]
    """Grows while the layer is read."""
    continues: bool
    """Whether it starts where the extrusion before it in the layer ends, without a travel."""


class LayerReader:
    """Collects layers from the lines of the executable block, one line at a time."""

    def __init__(self, slicer: Slicer, file_name: str) -> None:
        self.slicer = slicer
        self.adapter = ADAPTERS[slicer]
        self.file_name = file_name
        self.layers: list[Layer] = []
        self.is_relative = False
        self.position = (0.0, 0.0)
        self.kind = LineKind.CUSTOM
        self.line_width = 0.0
        self.top_z: float | None = None
        """None before the first layer."""
        self.height: float | None = None
        self.extrusions: list[CollectedExtrusion] = []
        """Those of the layer, in print order."""
        self.is_extruding = False
        """Whether the last move drew a line."""

    def read(self, line: str) -> None:
        """Takes in one line."""
        if line.startswith(";"):
            self.read_comment(line)
            return
        words = line.partition(";")[0].split()
        if not words:
            return
        command = words[0]
        if command == "M83":
            self.is_relative = True
        elif command == "M82":
            self.is_relative = False
            if self.top_z is not None:
                self.reject_absolute_extrusion()
        elif command in ("G0", "G1", "G2", "G3"):
            self.read_move(command, {word[0]: float(word[1:]) for word in words[1:]})

    def read_comment(self, line: str) -> None:
        """Takes in one comment line."""
        name, _, value = line.partition(":")
        comment = self.adapter.comments.get(name)
        value = value.strip()
        if comment == Comment.FEATURE:
            if value not in self.adapter.features:
                raise WorkshopError(
                    f'file {self.file_name}: the feature "{value}" is not known. '
                    f"Add it to the features of {self.slicer} in src/workshop/slice/gcode.py"
                )
            self.kind = self.adapter.features[value]
        elif comment == Comment.TOP_Z:
            if not self.is_relative:
                self.reject_absolute_extrusion()
            self.end_layer()
            self.top_z = float(value)
        elif comment == Comment.HEIGHT and self.height is None:
            # Only the first height of a layer is its own. Later ones are the heights of single lines, such as bridges.
            self.height = float(value)
        elif comment == Comment.WIDTH:
            self.line_width = float(value)

    def reject_absolute_extrusion(self) -> NoReturn:
        """Stops with a message about the extrusion mode."""
        raise WorkshopError(
            f"file {self.file_name}: it does not use relative extrusion. "
            "Turn on relative E distances in the machine profile of the printer"
        )

    def read_move(self, command: str, values: Mapping[str, float]) -> None:
        """Takes in a move, which draws a line when it moves in X or Y and extrudes."""
        start = self.position
        self.position = (values.get("X", start[0]), values.get("Y", start[1]))
        if not (("X" in values or "Y" in values) and values.get("E", 0.0) > 0):
            # A line with a feed rate alone is no move and does not interrupt an extrusion.
            if values.keys() & {"X", "Y", "Z", "E"}:
                self.is_extruding = False
            return
        if self.top_z is None:
            return
        if command in ("G2", "G3"):
            centre = (start[0] + values.get("I", 0.0), start[1] + values.get("J", 0.0))
            points = arc_points(start, self.position, centre, clockwise=command == "G2")
        else:
            points = [self.position]
        previous = self.extrusions[-1] if self.is_extruding else None
        if previous is not None and (previous.kind, previous.width) == (self.kind, self.line_width):
            previous.points.extend(points)
        else:
            self.extrusions.append(CollectedExtrusion(self.kind, self.line_width, [start, *points], self.is_extruding))
        self.is_extruding = True

    def end_layer(self) -> None:
        """Adds the layer that has been read, and starts an empty one."""
        if self.top_z is not None:
            extrusions = [
                Extrusion(extrusion.kind, extrusion.width, np.array(extrusion.points), extrusion.continues)
                for extrusion in self.extrusions
            ]
            self.layers.append(Layer(self.top_z, self.height or 0.0, extrusions))
        self.height = None
        self.extrusions = []
        self.is_extruding = False


def arc_points(start: Point, end: Point, centre: Point, *, clockwise: bool) -> list[Point]:
    """The ends of straight pieces that follow the arc from `start` to `end` around `centre`, within ARC_TOLERANCE.

    An arc that ends where it starts is a full circle.
    """
    # Angles are in radians.
    radius = math.dist(start, centre)
    start_angle = math.atan2(start[1] - centre[1], start[0] - centre[0])
    end_angle = math.atan2(end[1] - centre[1], end[0] - centre[0])
    turn = -1 if clockwise else 1
    sweep = turn * ((turn * (end_angle - start_angle)) % math.tau or math.tau)
    # The middle of a piece that turns by this angle is ARC_TOLERANCE inside the arc.
    max_piece_angle = 2 * math.acos(1 - ARC_TOLERANCE / max(radius, ARC_TOLERANCE))
    count = math.ceil(abs(sweep) / max_piece_angle)
    angles = [start_angle + sweep * number / count for number in range(1, count)]
    return [
        *((centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle)) for angle in angles),
        end,
    ]
