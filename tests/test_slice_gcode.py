import io
import zipfile

import numpy as np
import pytest
import trimesh

from workshop.error import WorkshopError
from workshop.slice.gcode import read_layers, read_placement
from workshop.slice.image import Slicer
from workshop.slice.layer import Layer, LineKind

BAMBU_COMMENTS = """\
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; LAYER_HEIGHT: 0.2
; FEATURE: Outer wall
; LINE_WIDTH: 0.42
"""
OTHER_COMMENTS = """\
;LAYER_CHANGE
;Z:0.2
;HEIGHT:0.2
;TYPE:Outer wall
;WIDTH:0.42
"""


def layers(comments: str, moves: str) -> list[Layer]:
    gcode = f"; EXECUTABLE_BLOCK_START\nM83\n{comments}{moves}"
    return read_layers(gcode.splitlines(), Slicer.ORCA, "block.gcode.3mf")


# From (10, 0) to (0, 10) around the origin, a quarter circle one way and three quarters the other way.
@pytest.mark.parametrize(
    ("command", "lowest", "highest"),
    [("G3", (0, 0), (10, 10)), ("G2", (-10, -10), (10, 10))],
)
def test_an_arc_ends_and_bulges_where_it_should(
    command: str, lowest: tuple[float, float], highest: tuple[float, float]
):
    [layer] = layers(BAMBU_COMMENTS, f"G1 X10 Y0 F600\n{command} X0 Y10 I-10 J0 E1\n")

    points = layer.extrusions[0].points

    assert points[0] == pytest.approx((10, 0))
    assert points[-1] == pytest.approx((0, 10))
    assert np.linalg.norm(points, axis=1) == pytest.approx(10)
    assert points.min(axis=0) == pytest.approx(lowest, abs=0.01)
    assert points.max(axis=0) == pytest.approx(highest, abs=0.01)
    # The straight pieces stay within a few micrometres of the arc.
    middles = (points[:-1] + points[1:]) / 2
    assert np.linalg.norm(middles, axis=1).min() > 9.995


def test_an_arc_that_ends_where_it_starts_is_a_full_circle():
    [layer] = layers(BAMBU_COMMENTS, "G1 X10 Y0 F600\nG3 X10 Y0 I-10 J0 E1\n")

    points = layer.extrusions[0].points

    assert points.min(axis=0) == pytest.approx((-10, -10), abs=0.01)
    assert points.max(axis=0) == pytest.approx((10, 10), abs=0.01)


def test_a_travel_or_another_line_kind_ends_an_extrusion():
    [layer] = layers(BAMBU_COMMENTS, "G1 X0 Y0 F600\nG1 X10 E1\nG1 Y5\nG1 X0 E1\n; FEATURE: Bridge\nG1 Y10 E1\n")

    assert [(extrusion.kind, extrusion.continues) for extrusion in layer.extrusions] == [
        (LineKind.OUTER_WALL, False),
        (LineKind.OUTER_WALL, False),
        (LineKind.BRIDGE, True),
    ]


def test_a_part_is_placed_by_its_source_offset_body_matrix_and_build_item():
    settings = """<config><object id="2"><part id="1">
        <metadata key="matrix" value="0 -1 0 10 1 0 0 20 0 0 1 0 0 0 0 1"/>
        <metadata key="source_offset_x" value="1"/>
        <metadata key="source_offset_y" value="2"/>
        <metadata key="source_offset_z" value="3"/>
    </part></object></config>"""
    model = """<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
        <build><item objectid="2" transform="1 0 0 0 0 1 0 -1 0 100 50 5"/></build>
    </model>"""
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("Metadata/model_settings.config", settings)
        archive.writestr("3D/3dmodel.model", model)

    with zipfile.ZipFile(content) as archive:
        to_plate = read_placement(archive)

    # Less the offset, (5, 4, 6) is (4, 2, 3). The body turns it about Z and moves it to (8, 24, 3).
    # The build item turns that about X to (8, -3, 24) and moves it.
    assert trimesh.transform_points([(5, 4, 6)], to_plate)[0] == pytest.approx((108, 47, 29))


def test_both_comment_forms_of_orcaslicer_give_the_same_layers():
    moves = "G1 X0 Y0 F600\nG1 X10 E1\nG1 X10 Y10 E1\n"

    [first], [second] = (layers(comments, moves) for comments in (BAMBU_COMMENTS, OTHER_COMMENTS))

    assert (first.top_z, first.height) == (second.top_z, second.height)
    for one, other in zip(first.extrusions, second.extrusions, strict=True):
        assert (one.kind, one.width, one.points.tolist()) == (other.kind, other.width, other.points.tolist())


def test_a_feed_rate_alone_does_not_end_an_extrusion():
    [layer] = layers(BAMBU_COMMENTS, "G1 X10 E1\nG1 F300\nG1 X20 E1\n")

    [extrusion] = layer.extrusions

    assert extrusion.points.tolist() == [[0, 0], [10, 0], [20, 0]]


def test_the_height_of_a_later_line_is_not_the_height_of_the_layer():
    [layer] = layers(BAMBU_COMMENTS, "G1 X10 E1\n; LAYER_HEIGHT: 0.4\n; FEATURE: Bridge\nG1 X20 E1\n")

    assert layer.height == 0.2


def test_absolute_extrusion_is_rejected():
    gcode = f"; EXECUTABLE_BLOCK_START\nM82\n{BAMBU_COMMENTS}G1 X10 E1\n"

    with pytest.raises(WorkshopError):
        read_layers(gcode.splitlines(), Slicer.ORCA, "block.gcode.3mf")
