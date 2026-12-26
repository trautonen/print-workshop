from pathlib import Path

from build123d import Box, Cylinder, Polygon, Pos, Rot, extrude
from conftest import import_render
from render_helper import RENDER_MARKS, interlocking_parts, write_model

from workshop.model import Hardware, Model, Part

scene_module = import_render("scene")

pytestmark = RENDER_MARKS


def test_the_assembly_shows_a_part_and_its_two_inlays_in_their_own_colours_and_the_screw_in_another(tmp_path: Path):
    inlays = {"left": Pos(-6, 0, 2.5) * Box(4, 4, 1), "right": Pos(6, 0, 2.5) * Box(4, 4, 1)}
    block = Part("block", Box(20, 10, 5), inlays=inlays)
    write_model(Model(parts=[block], hardware=[Hardware("screw", Pos(0, 0, 8) * Cylinder(1, 8))]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for body in scenes.parts["block"].bodies]
    *assembly_part_colours, screw_colour = [body.colour for body in scenes.assembly.bodies]
    assert len(set(part_colours)) == 3
    assert assembly_part_colours == part_colours
    assert screw_colour not in part_colours


def test_the_assembly_shows_bodies_made_from_one_shape_object_in_their_own_colours(tmp_path: Path):
    box = Box(10, 10, 10)
    first = Part("first", box, inlays={"label": Pos(0, 0, 5) * Box(4, 4, 1)})
    second = Part("second", Pos(20, 0, 0) * box)
    write_model(Model(parts=[first, second], hardware=[Hardware("card", Pos(40, 0, 0) * box)]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for name in ("first", "second") for body in scenes.parts[name].bodies]
    *assembly_part_colours, card_colour = [body.colour for body in scenes.assembly.bodies]
    assert assembly_part_colours == part_colours
    assert card_colour not in part_colours


def test_the_assembly_shows_interlocking_parts_with_the_same_bounds_in_their_own_colours(tmp_path: Path):
    wedge = extrude(Polygon((-10, -10), (10, -10), (10, 10), align=None), 20)
    # The scenes are matched in the order of the file names, so the part without an inlay is tried first.
    right = Part("right", wedge, inlays={"label": Pos(5, -5, 20.5) * Box(4, 4, 1)})
    left = Part("left", Rot(0, 0, 180) * wedge)
    write_model(Model(parts=[right, left]), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for name in ("right", "left") for body in scenes.parts[name].bodies]
    assert [body.colour for body in scenes.assembly.bodies] == part_colours
    assert scene_module.HARDWARE_COLOUR not in part_colours
    assert scenes.overlaps() == []


def test_the_assembly_recognises_parts_that_differ_only_in_the_space_they_fill(tmp_path: Path):
    # The part without an inlay is first in the order of the file names, and second in the assembly.
    write_model(Model(parts=interlocking_parts()), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_bodies = [body for name in ("upright", "sideways") for body in scenes.parts[name].bodies]
    assert [body.colour for body in scenes.assembly.bodies] == [body.colour for body in part_bodies]
    assert [body.shape for body in scenes.assembly.bodies] == [body.shape for body in part_bodies]
    assert scenes.overlaps() == []


def test_the_assembly_shows_hardware_named_like_a_part_in_the_colour_of_hardware(tmp_path: Path):
    hinge = Part("hinge", Box(10, 10, 10), inlays={"label": Pos(0, 0, 5) * Box(4, 4, 1)})
    hardware = [Hardware("hinge", Pos(20, 0, 0) * Box(5, 5, 5)), Hardware("screw", Pos(40, 0, 0) * Cylinder(1, 8))]
    write_model(Model(parts=[hinge], hardware=hardware), tmp_path / "model")

    scenes = scene_module.load_scenes(tmp_path / "model")

    part_colours = [body.colour for body in scenes.parts["hinge"].bodies]
    *assembly_part_colours, hinge_colour, screw_colour = [body.colour for body in scenes.assembly.bodies]
    assert assembly_part_colours == part_colours
    assert hinge_colour not in part_colours
    assert screw_colour not in part_colours
