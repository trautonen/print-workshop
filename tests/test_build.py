import zipfile
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
import trimesh
from build123d import Box, Compound, Pos, import_step
from typer.testing import CliRunner

from workshop.checks import Level, check_part
from workshop.cli import app
from workshop.errors import WorkshopError
from workshop.export import write_part
from workshop.meshes import PartMesh, mesh_part
from workshop.model import Model, Part

NAMESPACE = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
SETTINGS = """\
name = "demo"
description = "A block"
entry = "demo:build"
printer = "x2d"
nozzle_diameter = 0.4
filament = "petg"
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

AddDemo = Callable[..., Path]


@pytest.fixture
def add_demo(clone: Path) -> AddDemo:
    def add(code: str, *, extra_settings: str = "") -> Path:
        folder = clone / "projects/demo"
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


def messages(part: Part, level: Level) -> list[str]:
    return [result.message for result in check_part(mesh_part(part)) if result.level == level]


def test_build_writes_step_stl_and_3mf(clone: Path, add_demo: AddDemo):
    add_demo(BLOCK)

    result = run("build", "demo")

    assert result.exit_code == 0
    written = {path.name for path in (clone / "build/demo").iterdir()}
    assert written == {"block.step", "block.stl", "block.3mf", "assembly.step"}
    assert len(import_step(clone / "build/demo/assembly.step").solids()) == 2


def test_build_keeps_other_files(clone: Path, add_demo: AddDemo):
    add_demo(BLOCK)
    mine = clone / "build/demo/mine.3mf"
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


def test_inlays_become_parts_of_one_object(tmp_path: Path):
    part = Part("block", Box(20, 10, 5), body_label="box (PLA)", inlays={"text (PLA)": Pos(0, 0, 3) * Box(4, 4, 1)})

    write_part(mesh_part(part), tmp_path)

    model = model_file(tmp_path / "block.3mf")
    assert len(model.findall("m:build/m:item", NAMESPACE)) == 1
    assert len(model.findall("m:resources/m:object/m:components/m:component", NAMESPACE)) == 2
    with zipfile.ZipFile(tmp_path / "block.3mf") as archive:
        settings = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
    names = [name.get("value") for name in settings.findall("object/part/metadata[@key='name']")]
    assert names == ["box (PLA)", "text (PLA)"]
    assert (tmp_path / "block_text_pla.stl").is_file()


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
    assert [triangle.get("paint_seam") for triangle in triangles].count("4") == 1


def test_names_are_escaped(tmp_path: Path):
    title = 'A & "B" <C>'

    write_part(mesh_part(Part("block", Box(20, 10, 5), title=title)), tmp_path)

    names = {item.get("name") for item in model_file(tmp_path / "block.3mf").findall(".//m:object", NAMESPACE)}
    assert title in names


@pytest.mark.parametrize("name", ["../x", "a/b", "assembly", ""])
def test_rejects_a_part_name_that_is_no_file_name(name: str):
    with pytest.raises(WorkshopError):
        Part(name, Box(1, 1, 1))


def test_rejects_two_parts_with_one_name():
    with pytest.raises(WorkshopError, match="block"):
        Model(parts=[Part("block", Box(1, 1, 1)), Part("block", Box(2, 2, 2))])


def test_rejects_inlays_that_would_share_a_file():
    with pytest.raises(WorkshopError, match="text"):
        Part("block", Box(1, 1, 1), inlays={"text": Box(1, 1, 1), "Text": Box(1, 1, 1)})


def test_check_reports_an_open_mesh():
    mesh = mesh_part(Part("block", Box(20, 10, 5)))
    opened = trimesh.Trimesh(mesh.body.vertices, mesh.body.faces[1:])

    results = check_part(PartMesh(mesh.part, opened, {}, mesh.painted[1:]))

    assert [result.level for result in results] == [Level.PROBLEM]
    assert "closed" in results[0].message


def test_check_reports_the_number_of_bodies():
    two = Compound([Box(5, 5, 5), Pos(10, 0, 0) * Box(5, 5, 5)])

    assert "2" in messages(Part("pair", two), Level.PROBLEM)[0]
    assert messages(Part("pair", two, bodies=2), Level.PROBLEM) == []


@pytest.mark.parametrize(
    ("size", "level"),
    [
        ((235, 256, 256), None),
        ((256, 235, 100), None),
        ((250, 250, 100), Level.WARNING),
        ((100, 100, 260), Level.WARNING),
        ((257, 100, 10), Level.PROBLEM),
        ((100, 100, 262), Level.PROBLEM),
    ],
)
def test_build_area(size: tuple[float, float, float], level: Level | None):
    results = check_part(mesh_part(Part("block", Box(*size))))

    assert [result.level for result in results] == ([] if level is None else [level])
    assert level is not Level.WARNING or "Bowden" in results[0].message


def test_build_prints_problems_and_exits_1(clone: Path, add_demo: AddDemo):
    add_demo(BLOCK.replace("Box(20,", "Box(300,"))

    result = run("build", "demo")

    assert result.exit_code == 1
    assert "block" in result.stdout
    assert (clone / "build/demo/block.stl").is_file()
    assert run("check", "demo").exit_code == 1


def test_parametric_project_uses_its_config(clone: Path, add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/small.toml").write_text("width = 30\n")

    without = run("build", "demo")
    built = run("build", "demo", "--config", "projects/demo/examples/small.toml")

    assert without.exit_code == 1
    assert "examples/small.toml" in without.stderr
    assert built.exit_code == 0
    assert trimesh.load_mesh(clone / "build/demo/small/block.stl").extents[0] == pytest.approx(30)
    assert "width" in run("describe", "demo").stdout


def test_a_wrong_config_value_is_named(add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "wide.toml").write_text('width = "wide"\n')

    result = run("build", "demo", "--config", "projects/demo/wide.toml")

    assert result.exit_code == 1
    assert "wide.toml: width: " in result.stderr


def test_check_all_covers_every_example(add_demo: AddDemo):
    folder = add_demo(SIZED_BLOCK, extra_settings='parameters = "demo:Size"\n')
    (folder / "examples").mkdir()
    (folder / "examples/fits.toml").write_text("width = 30\n")
    (folder / "examples/too_wide.toml").write_text("width = 300\n")

    result = run("check", "--all")

    assert result.exit_code == 1
    assert "fits" in result.stdout
    assert "too_wide" in result.stdout


def test_new_project_builds_and_passes_its_checks(clone: Path):
    assert run("new", "cable-clip").exit_code == 0
    assert run("build", "cable-clip").exit_code == 0
    assert run("check", "cable-clip").exit_code == 0
