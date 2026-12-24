import zipfile
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
import trimesh
from build123d import Box, Compound, Pos, import_step
from typer.testing import CliRunner

import workshop.build
from workshop.checks import CheckResult, Level, check_part
from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.export import write_part
from workshop.meshes import PartMesh, mesh_part
from workshop.model import Model, Part
from workshop.printers import Nozzle, Plate, Printer

PRINTER = Printer(
    name="Test Printer",
    plate=Plate(width=200, length=200),
    nozzle=(Nozzle(name="only", reach_x=(0, 200), reach_y=(0, 200), max_height=200),),
)
NAMESPACE = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
SETTINGS = """\
name = "demo"
description = "A block"
entry = "demo:build"
"""
BLOCK = """\
from build123d import Box, Cylinder
from workshop.model import Hardware, Model, Part

def build() -> Model:
    return Model(parts=[Part("block", Box(20, 10, 5))], hardware=[Hardware("screw", Cylinder(1, 8))])
"""
SIZED_BLOCK = """\
from build123d import Box
from pydantic import BaseModel
from workshop.model import Model, Part

class Size(BaseModel):
    width: float

def build(config: Size) -> Model:
    return Model(parts=[Part("block", Box(config.width, 10, 5))])
"""
PRINTER_SIZED_BLOCK = """\
from build123d import Box
from workshop.model import Model, Part
from workshop.printers import Printer

def build(printer: Printer) -> Model:
    return Model(parts=[Part("block", Box(printer.plate.width, 10, 5))])
"""

AddDemo = Callable[..., Path]


@pytest.fixture
def add_demo(repository: Path) -> AddDemo:
    def add(code: str, *, extra_settings: str = "") -> Path:
        folder = repository / "projects/demo"
        (folder / "src").mkdir(parents=True)
        (folder / "project.toml").write_text(SETTINGS + extra_settings)
        (folder / "src/demo.py").write_text(code)
        return folder

    return add


def run(*arguments: str):
    return CliRunner().invoke(app, list(arguments))


def model_file(path: Path) -> ElementTree.Element:
    with zipfile.ZipFile(path) as archive:
        return ElementTree.fromstring(archive.read("3D/3dmodel.model"))


def problems(part: Part) -> list[CheckResult]:
    return [result for result in check_part(mesh_part(part), PRINTER) if result.level == Level.PROBLEM]


def test_build_writes_step_stl_and_3mf(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK)

    result = run("build", "demo")

    assert result.exit_code == 0
    written = {path.name for path in (repository / "build/demo").iterdir()}
    assert written == {"block.step", "block.stl", "block.3mf", "assembly.step"}
    assert len(import_step(repository / "build/demo/assembly.step").solids()) == 2


def test_build_keeps_other_files(repository: Path, add_demo: AddDemo):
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
    part = Part("block", Box(20, 10, 5), body_label="box (PLA)", inlays={"text (PLA)": Pos(0, 0, 3) * Box(4, 4, 1)})

    write_part(mesh_part(part), tmp_path)

    model = model_file(tmp_path / "block.3mf")
    assert len(model.findall("m:build/m:item", NAMESPACE)) == 1
    with zipfile.ZipFile(tmp_path / "block.3mf") as archive:
        settings = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
    names = [name.get("value") for name in settings.findall("object/part/metadata[@key='name']")]
    assert names == ["box (PLA)", "text (PLA)"]


def test_xy_scale_changes_only_x_and_y_of_the_mesh(tmp_path: Path):
    write_part(mesh_part(Part("block", Box(20, 10, 5), xy_scale=1.008)), tmp_path)

    assert trimesh.load_mesh(tmp_path / "block.stl").extents == pytest.approx([20.16, 10.08, 5], abs=1e-4)
    size = import_step(tmp_path / "block.step").bounding_box().size
    assert pytest.approx((20, 10, 5), abs=1e-4) == (size.X, size.Y, size.Z)


def test_painted_triangles_are_marked(tmp_path: Path):
    def paint_first(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
        return np.arange(len(triangles)) == 0

    write_part(mesh_part(Part("block", Box(20, 10, 5), seam=paint_first)), tmp_path)

    triangles = model_file(tmp_path / "block.3mf").findall(".//m:triangle", NAMESPACE)
    assert sum("paint_seam" in triangle.attrib for triangle in triangles) == 1


def test_names_are_escaped(tmp_path: Path):
    title = 'A & "B" <C>'

    write_part(mesh_part(Part("block", Box(20, 10, 5), title=title)), tmp_path)

    names = {item.get("name") for item in model_file(tmp_path / "block.3mf").findall(".//m:object", NAMESPACE)}
    assert title in names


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

    results = check_part(PartMesh(mesh.part, opened, {}, mesh.painted[1:]), PRINTER)

    assert [result.level for result in results] == [Level.PROBLEM]


def test_check_reports_an_unexpected_number_of_bodies():
    two = Compound([Box(5, 5, 5), Pos(10, 0, 0) * Box(5, 5, 5)])

    assert problems(Part("pair", two))
    assert not problems(Part("pair", two, bodies=2))


def test_build_prints_problems_and_exits_1(repository: Path, add_demo: AddDemo):
    add_demo(BLOCK.replace("Box(20,", "Box(300,"))

    result = run("build", "demo")

    assert result.exit_code == 1
    assert "block" in result.stdout
    assert (repository / "build/demo/block.stl").is_file()
    assert run("check", "demo").exit_code == 1


def test_parametric_project_uses_its_config(repository: Path, add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/small.toml").write_text("width = 30\n")

    without = run("build", "demo")
    built = run("build", "demo", "--config", "projects/demo/examples/small.toml")

    assert without.exit_code == 1
    assert "examples/small.toml" in without.stderr
    assert built.exit_code == 0
    assert trimesh.load_mesh(repository / "build/demo/small/block.stl").extents[0] == pytest.approx(30)
    assert "width" in run("describe", "demo").stdout


def test_a_wrong_config_value_is_named(add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "wide.toml").write_text('width = "wide"\n')

    result = run("build", "demo", "--config", "projects/demo/wide.toml")

    assert result.exit_code == 1
    assert "wide.toml" in result.stderr
    assert "width" in result.stderr


def test_a_project_can_size_its_parts_for_the_chosen_printer(repository: Path, add_demo: AddDemo):
    add_demo(PRINTER_SIZED_BLOCK)
    wide_printer = (repository / "printers/test.toml").read_text().replace("200", "300")
    (repository / "printers/wide.toml").write_text(wide_printer)
    (repository / "settings.local.toml").write_text('printer = "wide"\n')

    assert run("build", "demo").exit_code == 0
    assert run("check", "demo").exit_code == 0
    assert trimesh.load_mesh(repository / "build/demo/block.stl").extents[0] == pytest.approx(300)


def test_check_all_covers_every_example(add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    (folder / "examples/too_wide.toml").write_text("width = 300\n")

    result = run("check", "--all")

    assert result.exit_code == 1
    assert "fits" in result.stdout
    assert "too_wide" in result.stdout


def test_check_all_rejects_a_config_file_and_checks_nothing(add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    checked = []
    monkeypatch.setattr(workshop.build, "check_project", lambda *arguments: checked.append(arguments))

    result = run("check", "--all", "--config", str(folder / "examples/fits.toml"))

    assert result.exit_code != 0
    assert checked == []


def test_new_project_builds_and_passes_its_checks(repository: Path):
    assert run("new", "cable-clip").exit_code == 0
    assert run("build", "cable-clip").exit_code == 0
    assert run("check", "cable-clip").exit_code == 0
