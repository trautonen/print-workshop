import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
import trimesh
from build123d import Box, Compound, Pos, import_step
from conftest import PRINTER_SIZED_BLOCK, SIZED_BLOCK, AddDemo, RunWorkshop, write_wide_printer

import workshop.build
from workshop.check import CheckResult, Level, part_results
from workshop.error import WorkshopError
from workshop.export import write_assembly, write_part
from workshop.mesh import PartMesh, mesh_part
from workshop.model import BridgeDirection, BrimEars, Model, Part, SeamStroke
from workshop.printer import Nozzle, Plate, Printer

PRINTER = Printer(
    name="Test Printer",
    plate=Plate(width=200, length=200),
    nozzle=(Nozzle(name="only", reach_x=(0, 200), reach_y=(0, 200), max_height=200),),
)
NAMESPACE = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
BLOCK = """\
from build123d import Box, Cylinder
from workshop.model import Hardware, Model, Part

def build() -> Model:
    return Model(parts=[Part("block", Box(20, 10, 5))], hardware=[Hardware("screw", Cylinder(1, 8))])
"""


def model_file(path: Path) -> ElementTree.Element:
    with zipfile.ZipFile(path) as archive:
        return ElementTree.fromstring(archive.read("3D/3dmodel.model"))


def object_settings(path: Path) -> dict[str | None, str | None]:
    with zipfile.ZipFile(path) as archive:
        settings = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
    return {item.get("key"): item.get("value") for item in settings.findall("object/metadata")}


def painted_centres(path: Path) -> np.ndarray:
    """The centre (n, 3) of each painted piece of a 3MF file, read from the codes as Bambu Studio reads them."""
    model = model_file(path)
    vertices = np.array(
        [[float(vertex.attrib[axis]) for axis in "xyz"] for vertex in model.findall(".//m:vertex", NAMESPACE)]
    )
    centres = []

    def read(digits: Iterator[str], a: np.ndarray, b: np.ndarray, c: np.ndarray):
        digit = next(digits)
        if digit == "4":
            centres.append((a + b + c) / 3)
        if digit == "3":
            ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
            # Reading from the end gives the last piece first.
            for piece in ((ab, bc, ca), (bc, c, ca), (ab, b, bc), (a, ab, ca)):
                read(digits, *piece)

    for triangle in model.findall(".//m:triangle", NAMESPACE):
        corners = (vertices[int(triangle.attrib[key])] for key in ("v1", "v2", "v3"))
        read(reversed(triangle.get("paint_seam", "0")), *corners)
    return np.array(centres)


def mesh_elements(path: Path) -> list[dict[str, str]]:
    """The vertices and triangles of a 3MF file, without their painting."""
    elements = model_file(path).iterfind(".//m:mesh/*/*", NAMESPACE)
    return [{key: value for key, value in element.attrib.items() if key != "paint_seam"} for element in elements]


def problems(part: Part) -> list[CheckResult]:
    return [result for result in part_results(mesh_part(part), PRINTER) if result.level == Level.PROBLEM]


def test_build_writes_step_stl_and_3mf(repository: Path, add_demo: AddDemo, run: RunWorkshop):
    add_demo(BLOCK)

    result = run("build", "demo")

    assert result.exit_code == 0
    written = {path.name for path in (repository / "build/demo").iterdir()}
    assert written == {"block.step", "block.stl", "block.3mf", "assembly.step"}
    assert len(import_step(repository / "build/demo/assembly.step").solids()) == 2


def test_build_keeps_other_files(repository: Path, add_demo: AddDemo, run: RunWorkshop):
    add_demo(BLOCK)
    mine = repository / "build/demo/mine.3mf"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"saved by hand")

    run("build", "demo")

    assert mine.read_bytes() == b"saved by hand"


def test_parts_stand_on_the_plate():
    mesh = mesh_part(Part("block", Pos(0, 0, 12.5) * Box(20, 10, 5), print_rotation=(180, 0, 0)))

    assert mesh.body.bounds[:, 2] == pytest.approx([0, 5])


def test_an_inlay_moves_with_its_part():
    body = Pos(0, 0, 2.5) * Box(20, 10, 5)
    text = Pos(0, 0, 5.5) * Box(4, 4, 1)

    mesh = mesh_part(Part("block", body, print_rotation=(180, 0, 0), inlays={"text": text}))

    assert mesh.inlays["text"].bounds[:, 2] == pytest.approx([0, 1])
    assert mesh.body.bounds[:, 2] == pytest.approx([1, 6])


def test_a_part_and_its_inlay_are_one_object_with_two_named_bodies(tmp_path: Path):
    part = Part("block", Box(20, 10, 5), body_name="box (PLA)", inlays={"text (PLA)": Pos(0, 0, 3) * Box(4, 4, 1)})

    write_part(mesh_part(part), tmp_path)

    model = model_file(tmp_path / "block.3mf")
    assert len(model.findall("m:build/m:item", NAMESPACE)) == 1
    with zipfile.ZipFile(tmp_path / "block.3mf") as archive:
        settings = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
    names = [name.get("value") for name in settings.findall("object/part/metadata[@key='name']")]
    assert names == ["box (PLA)", "text (PLA)"]


def test_bodies_made_from_one_shape_object_keep_their_own_names_in_the_assembly(tmp_path: Path):
    box = Box(10, 10, 10)
    first = Part("first", box, inlays={"label": Pos(0, 0, 5.5) * Box(4, 4, 1)})
    second = Part("second", Pos(20, 0, 0) * box)

    path = write_assembly(Model(parts=[first, second]), tmp_path)

    assert [body.label for body in import_step(path).children] == ["first", "label", "second"]


def test_xy_scale_changes_only_x_and_y_of_the_mesh(tmp_path: Path):
    write_part(mesh_part(Part("block", Box(20, 10, 5), xy_scale=1.008)), tmp_path)

    assert trimesh.load_mesh(tmp_path / "block.stl").extents == pytest.approx([20.16, 10.08, 5], abs=1e-4)
    size = import_step(tmp_path / "block.step").bounding_box().size
    assert pytest.approx((20, 10, 5), abs=1e-4) == (size.X, size.Y, size.Z)


def test_painted_triangles_are_marked(tmp_path: Path):
    def paint_first(vertices: np.ndarray, triangles: np.ndarray) -> list[SeamStroke]:
        return [SeamStroke(np.arange(len(triangles)) == 0)]

    write_part(mesh_part(Part("block", Box(20, 10, 5), seam=paint_first)), tmp_path)

    triangles = model_file(tmp_path / "block.3mf").findall(".//m:triangle", NAMESPACE)
    assert sum("paint_seam" in triangle.attrib for triangle in triangles) == 1


def test_lines_paint_strips_along_them_and_leave_the_mesh_unchanged(tmp_path: Path):
    # Two slanted lines that cross on the top face.
    lines = [np.array([(-18.0, -12, 5), (17, 9, 5)]), np.array([(-15.0, 11, 5), (16, -10, 5)])]

    def paint_lines(vertices: np.ndarray, triangles: np.ndarray) -> list[SeamStroke]:
        return [SeamStroke(np.ones(len(triangles), dtype=bool), line) for line in lines]

    write_part(mesh_part(Part("plain", Box(40, 30, 5))), tmp_path)
    write_part(mesh_part(Part("painted", Box(40, 30, 5), seam=paint_lines)), tmp_path)

    assert mesh_elements(tmp_path / "painted.3mf") == mesh_elements(tmp_path / "plain.3mf")
    centres = painted_centres(tmp_path / "painted.3mf")
    along = np.linspace(0, 1, 500)[:, None]
    points = [start + along * (end - start) for start, end in lines]
    # Every painted piece is close to a line, and no stretch of either line is left out.
    distances = np.linalg.norm(centres[:, None] - np.concatenate(points), axis=2)
    assert distances.min(axis=1).max() < 0.3
    assert distances.min(axis=0).max() < 0.5


def test_a_mask_keeps_the_paint_of_a_line_on_one_face(tmp_path: Path):
    edge = np.array([(-10.0, -0.4, 5), (10, -0.4, 5)])  # Where the front of a thin wall meets its top.

    def paint_front(vertices: np.ndarray, triangles: np.ndarray) -> list[SeamStroke]:
        return [SeamStroke(np.all(vertices[triangles][:, :, 1] < 0, axis=1), edge)]

    write_part(mesh_part(Part("wall", Box(20, 0.8, 5), seam=paint_front)), tmp_path)

    centres = painted_centres(tmp_path / "wall.3mf")
    assert len(centres)
    assert centres[:, 1] == pytest.approx(-0.4)
    assert centres[:, 2].min() > 4.5


def test_a_part_without_brim_ears_gets_no_ears_and_no_brim_settings(tmp_path: Path):
    write_part(mesh_part(Part("block", Box(20, 10, 5))), tmp_path)

    with zipfile.ZipFile(tmp_path / "block.3mf") as archive:
        assert "Metadata/brim_ear_points.txt" not in archive.namelist()
    assert object_settings(tmp_path / "block.3mf").keys() == {"name"}


@pytest.mark.parametrize(("gap", "written"), [(None, None), (0, 0.0)])
def test_brim_ears_set_the_brim_type_and_a_given_gap(tmp_path: Path, gap: float | None, written: float | None):
    write_part(mesh_part(Part("block", Box(20, 10, 5), brim_ears=BrimEars(10, gap))), tmp_path)

    settings = object_settings(tmp_path / "block.3mf")
    assert settings["brim_type"] == "brim_ears"
    value = settings.get("brim_object_gap")
    assert (None if value is None else float(value)) == written


def test_a_bridge_direction_sets_the_bridge_angle_without_brim_ears(tmp_path: Path):
    write_part(mesh_part(Part("block", Box(20, 10, 5), bridge_direction=BridgeDirection.DIAGONAL)), tmp_path)

    settings = object_settings(tmp_path / "block.3mf")
    assert settings["bridge_angle"] == "45"
    assert "brim_type" not in settings


def test_ear_points_are_relative_to_the_centre_of_the_scaled_body(tmp_path: Path):
    body = Pos(100, 50, 2.5) * Box(20, 10, 5)
    tab = Pos(112, 50, 3.5) * Box(4, 10, 7)  # Taller than the body and beside it, so the object's centre differs.

    write_part(mesh_part(Part("block", body, inlays={"tab": tab}, xy_scale=1.01, brim_ears=BrimEars(12))), tmp_path)

    with zipfile.ZipFile(tmp_path / "block.3mf") as archive:
        header, line = archive.read("Metadata/brim_ear_points.txt").decode().splitlines()
    object_id, _, values = line.partition("|")
    assert (header, object_id) == ("brim_points_format_version=1", "object_id=1")
    points = np.array(values.split(" "), dtype=float).reshape(-1, 5)
    corners = sorted((round(x, 2), round(y, 2)) for x, y in points[:, :2])
    assert corners == [(-10.1, -5.05), (-10.1, 5.05), (14.14, -5.05), (14.14, 5.05)]
    assert points[:, 2] == pytest.approx(-2.5001, abs=1e-5)
    assert points[:, 3].tolist() == [6, 6, 6, 6]
    assert points[:, 4].tolist() == [0, 0, 0, 0]


def test_names_are_escaped(tmp_path: Path):
    object_name = 'A & "B" <C>'

    write_part(mesh_part(Part("block", Box(20, 10, 5), object_name=object_name)), tmp_path)

    names = {item.get("name") for item in model_file(tmp_path / "block.3mf").findall(".//m:object", NAMESPACE)}
    assert object_name in names


@pytest.mark.parametrize("name", ["../x", "assembly"])
def test_rejects_a_part_name_that_would_write_to_another_file(name: str):
    with pytest.raises(WorkshopError):
        Part(name, Box(1, 1, 1))


def test_rejects_two_parts_with_one_name():
    with pytest.raises(WorkshopError):
        Model(parts=[Part("block", Box(1, 1, 1)), Part("block", Box(2, 2, 2))])


def test_rejects_inlays_that_would_share_a_file():
    with pytest.raises(WorkshopError):
        Part("block", Box(1, 1, 1), inlays={"text": Box(1, 1, 1), "Text": Box(1, 1, 1)})


def test_check_reports_an_open_mesh():
    mesh = mesh_part(Part("block", Box(20, 10, 5)))
    opened = trimesh.Trimesh(mesh.body.vertices, mesh.body.faces[1:])

    results = part_results(PartMesh(mesh.part, opened, {}, mesh.seam_codes[1:]), PRINTER)

    assert [result.level for result in results] == [Level.PROBLEM]


def test_check_reports_an_unexpected_number_of_bodies():
    two = Compound([Box(5, 5, 5), Pos(10, 0, 0) * Box(5, 5, 5)])

    assert problems(Part("pair", two))
    assert not problems(Part("pair", two, bodies=2))


def test_build_prints_problems_and_exits_1(repository: Path, add_demo: AddDemo, run: RunWorkshop):
    add_demo(BLOCK.replace("Box(20,", "Box(300,"))

    result = run("build", "demo")

    assert result.exit_code == 1
    assert "block" in result.stdout
    assert (repository / "build/demo/block.stl").is_file()
    assert run("check", "demo").exit_code == 1


def test_check_prints_information_about_a_sound_part_without_counting_a_warning(add_demo: AddDemo, run: RunWorkshop):
    add_demo(BLOCK)

    result = run("check", "demo")

    assert result.exit_code == 0
    assert "part block: information:" in result.stdout
    assert "0 warnings" in result.stdout


def test_parametric_project_uses_its_config(repository: Path, add_demo: AddDemo, run: RunWorkshop):
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/small.toml").write_text("width = 30\n")

    without = run("build", "demo")
    built = run("build", "demo", "--config", "projects/demo/examples/small.toml")

    assert without.exit_code == 1
    assert "examples/small.toml" in without.stderr
    assert built.exit_code == 0
    assert trimesh.load_mesh(repository / "build/demo/small/block.stl").extents[0] == pytest.approx(30)
    assert "width" in run("describe", "demo").stdout


def test_a_wrong_config_value_is_named(add_demo: AddDemo, run: RunWorkshop):
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "wide.toml").write_text('width = "wide"\n')

    result = run("build", "demo", "--config", "projects/demo/wide.toml")

    assert result.exit_code == 1
    assert "wide.toml" in result.stderr
    assert "width" in result.stderr


def test_a_config_file_that_does_not_exist_is_named(add_demo: AddDemo, run: RunWorkshop):
    add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')

    result = run("build", "demo", "--config", "projects/demo/nope.toml")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "nope.toml" in result.stderr


def test_a_project_can_size_its_parts_for_the_chosen_printer(repository: Path, add_demo: AddDemo, run: RunWorkshop):
    add_demo(PRINTER_SIZED_BLOCK)
    write_wide_printer(repository)
    (repository / "settings.local.toml").write_text('printer = "wide"\n')

    assert run("build", "demo").exit_code == 0
    assert run("check", "demo").exit_code == 0
    assert trimesh.load_mesh(repository / "build/demo/block.stl").extents[0] == pytest.approx(300)


def test_check_all_covers_every_example(add_demo: AddDemo, run: RunWorkshop):
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    (folder / "examples/too_wide.toml").write_text("width = 300\n")

    result = run("check", "--all")

    assert result.exit_code == 1
    assert "fits" in result.stdout
    assert "too_wide" in result.stdout


def test_check_all_fails_with_the_message_of_an_error_in_one_example(add_demo: AddDemo, run: RunWorkshop):
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    (folder / "examples/unreadable.toml").write_text('width = "wide"\n')

    result = run("check", "--all")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "unreadable.toml" in result.stderr


def test_check_all_fails_when_the_process_of_an_example_ends_abruptly(add_demo: AddDemo, run: RunWorkshop):
    exit_when_wide = "    if config.width > 100:\n        os._exit(1)\n    return"
    folder = add_demo(
        "import os\n" + SIZED_BLOCK.replace("    return", exit_when_wide), extra_settings='config = "demo:Size"\n'
    )
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    (folder / "examples/crashes.toml").write_text("width = 300\n")

    result = run("check", "--all")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.stderr


def test_check_all_leaves_out_a_private_project(add_demo: AddDemo, run: RunWorkshop):
    add_demo(BLOCK.replace("Box(20,", "Box(300,"), private=True)

    result = run("check", "--all")

    assert result.exit_code == 0, result.output
    assert "demo" not in result.output


@pytest.mark.parametrize("arguments", [[], ["demo", "--all"]])
def test_check_rejects_neither_or_both_of_a_name_and_all_and_checks_nothing(
    add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, arguments: list[str], run: RunWorkshop
):
    add_demo(BLOCK)
    checked = []
    monkeypatch.setattr(
        workshop.build, "project_results", lambda *arguments, **options: checked.append((arguments, options))
    )

    result = run("check", *arguments)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert checked == []


def test_check_all_rejects_a_config_file_and_checks_nothing(
    add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, run: RunWorkshop
):
    folder = add_demo(SIZED_BLOCK, extra_settings='config = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    checked = []
    monkeypatch.setattr(
        workshop.build, "project_results", lambda *arguments, **options: checked.append((arguments, options))
    )

    result = run("check", "--all", "--config", str(folder / "examples/fits.toml"))

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert checked == []


def test_new_project_builds_and_passes_its_checks(repository: Path, run: RunWorkshop):
    assert run("new", "cable-clip").exit_code == 0
    assert run("build", "cable-clip").exit_code == 0
    assert run("check", "cable-clip").exit_code == 0
