"""Writes STEP, STL and 3MF files."""

import copy
import zipfile
from collections.abc import Sequence
from pathlib import Path
from xml.sax.saxutils import escape

import trimesh
from build123d import Compound, export_step
from build123d.topology import Shape

from workshop.error import WorkshopError
from workshop.mesh import PartMesh
from workshop.model import ASSEMBLY_NAME, BrimEars, Model, Part, inlay_file_name

XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n'
EAR_DEPTH_BELOW_PLATE = 0.0001  # In mm. Bambu Studio skips an ear point above the plate.
CONTENT_TYPES = (
    f"{XML_HEADER}"
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
)
RELATIONSHIPS = (
    f"{XML_HEADER}"
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)


def write_part(mesh: PartMesh, folder: Path) -> list[Path]:
    """Writes STEP as modelled, and STL and 3MF as printed, and returns their paths.

    Overwrites these files and touches no others.
    """
    part = mesh.part
    step, stl, project = (folder / f"{part.name}.{suffix}" for suffix in ("step", "stl", "3mf"))
    write_step(part_shapes(part), part.name, step)
    write_stl(mesh.body, stl)
    inlay_files = []
    for inlay_name, inlay in mesh.inlays.items():
        path = folder / f"{inlay_file_name(part.name, inlay_name)}.stl"
        write_stl(inlay, path)
        inlay_files.append(path)
    write_3mf(mesh, project)
    return [step, stl, *inlay_files, project]


def write_assembly(model: Model, folder: Path) -> Path:
    """Writes one STEP file of the parts and the hardware, and returns its path."""
    shapes = [shape for part in model.parts for shape in part_shapes(part)]
    hardware = [*model.hardware, *(item for joint in model.joints for item in joint.hardware())]
    shapes += [labelled(item.shape, item.name) for item in hardware]
    path = folder / f"{ASSEMBLY_NAME}.step"
    write_step(shapes, ASSEMBLY_NAME, path)
    return path


def part_shapes(part: Part) -> list[Shape]:
    """Labelled copies of the part's shape and then of its inlays."""
    return [
        labelled(part.shape, part.name),
        *(labelled(shape, inlay_name) for inlay_name, shape in part.inlays.items()),
    ]


def labelled(shape: Shape, label: str) -> Shape:
    """A deep copy with the label, so that the project's own shape keeps its label and its place in any assembly.

    A STEP file stores one name per underlying shape, so copies that share it would all get the last name.
    """
    labelled_shape = copy.deepcopy(shape)
    labelled_shape.label = label
    return labelled_shape


def write_step(shapes: Sequence[Shape], label: str, path: Path) -> None:
    """Writes the shapes into one STEP file, as an assembly with the label."""
    if not export_step(Compound(children=shapes, label=label), path):
        raise WorkshopError(f"{path.name}: the file could not be written. Check that build/ is writable and has room")


def write_stl(mesh: trimesh.Trimesh, path: Path) -> None:
    """Writes the mesh into an STL file."""
    mesh.export(path)


def write_3mf(mesh: PartMesh, path: Path) -> None:
    """Writes one object whose bodies can each get their own filament.

    Besides geometry, names and seam painting, the file holds the painted brim ears and the object settings described
    in docs/modeling-rules.md. Bambu Studio reads the names of the bodies from Metadata/model_settings.config and
    otherwise names them after the object.
    """
    part = mesh.part
    object_name = attribute(part.object_name or part.name)
    bodies = [(part.body_name or part.name, mesh.body, mesh.seam_codes)]
    bodies += [(inlay_name, inlay, [""] * len(inlay.faces)) for inlay_name, inlay in mesh.inlays.items()]
    assembly_id = len(bodies) + 1
    objects = "".join(
        object_xml(number, name, body, seam_codes) for number, (name, body, seam_codes) in enumerate(bodies, start=1)
    )
    components = "".join(f'<component objectid="{number}"/>' for number in range(1, assembly_id))
    model = (
        f"{XML_HEADER}"
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        f"<resources>{objects}"
        f'<object id="{assembly_id}" name="{object_name}" type="model"><components>{components}</components></object>'
        f'</resources><build><item objectid="{assembly_id}"/></build></model>'
    )
    names = "".join(
        f'<part id="{number}" subtype="normal_part"><metadata key="name" value="{attribute(name)}"/></part>'
        for number, (name, _, _) in enumerate(bodies, start=1)
    )
    metadata = f'<metadata key="name" value="{object_name}"/>' + "".join(
        f'<metadata key="{key}" value="{value}"/>' for key, value in object_settings(part).items()
    )
    settings = f'{XML_HEADER}<config><object id="{assembly_id}">{metadata}{names}</object></config>'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", RELATIONSHIPS)
        archive.writestr("3D/3dmodel.model", model)
        archive.writestr("Metadata/model_settings.config", settings)
        if part.brim_ears is not None:
            archive.writestr("Metadata/brim_ear_points.txt", brim_ear_points(mesh, part.brim_ears))


def object_settings(part: Part) -> dict[str, str]:
    """The slicer settings of the part's object, by the key that Bambu Studio reads."""
    settings: dict[str, str] = {}
    if part.brim_ears is not None:
        settings["brim_type"] = "brim_ears"
        if part.brim_ears.gap is not None:
            settings["brim_object_gap"] = f"{part.brim_ears.gap:g}"
    if part.bridge_direction is not None:
        settings["bridge_angle"] = f"{part.bridge_direction:g}"
    if part.wall_generator is not None:
        settings["wall_generator"] = part.wall_generator
    return settings


def brim_ear_points(mesh: PartMesh, brim_ears: BrimEars) -> str:
    """The text of Bambu Studio's brim ear file for the one object of a part."""
    # Bambu Studio centres each volume on its bounding box when it loads the file and does not move the ear points.
    # They are therefore relative to the centre of the body, which is volume 0.
    centre_x, centre_y, centre_z = mesh.body.bounds.mean(axis=0)
    z = -centre_z - EAR_DEPTH_BELOW_PLATE
    radius = brim_ears.diameter / 2
    points = " ".join(f"{x - centre_x:.6f} {y - centre_y:.6f} {z:.6f} {radius:.6f} 0" for x, y in mesh.ear_centres)
    return f"brim_points_format_version=1\nobject_id=1|{points}\n"


def object_xml(number: int, name: str, body: trimesh.Trimesh, seam_codes: Sequence[str]) -> str:
    """The 3MF element of one object, with the seam painted on its triangles."""
    vertices = "".join(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in body.vertices)
    triangles = "".join(
        f'<triangle v1="{a}" v2="{b}" v3="{c}"' + (f' paint_seam="{code}"/>' if code else "/>")
        for (a, b, c), code in zip(body.faces, seam_codes, strict=True)
    )
    return (
        f'<object id="{number}" name="{attribute(name)}" type="model"><mesh>'
        f"<vertices>{vertices}</vertices><triangles>{triangles}</triangles></mesh></object>"
    )


def attribute(text: str) -> str:
    """The text escaped for an XML attribute in double quotes."""
    return escape(text, {'"': "&quot;"})
