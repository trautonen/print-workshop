"""Test pieces for every named fit in hardware/fits.toml.

A lid is screwed onto a base with one screw of each kind. A gauge block holds the places where the loose test pieces go.
The origin is the centre of the base's underside. X is the width, Y the length with the front at negative Y, and Z
points up. The gauge block stands behind the base.
"""

from build123d import (
    Axis,
    Box,
    Circle,
    Cylinder,
    Location,
    Plane,
    Polygon,
    Pos,
    RectangleRounded,
    Sketch,
    Text,
    chamfer,
    extrude,
    loft,
)
from build123d.topology import Shape
from pydantic import BaseModel, ConfigDict

from workshop.filament import Filament
from workshop.fonts import CAP_HEIGHT_RATIO, FONT_PATH
from workshop.hardware import Catalogue, catalogue_for
from workshop.joints import Joint, NutTrap
from workshop.model import Model, Part

BLOCK_WIDTH = 118.0  # Chosen, for all blocks.
BLOCK_LENGTH = 26.0  # Chosen.
BLOCK_CORNER_RADIUS = 3.0  # Chosen.
OVERSHOOT = 1.0  # How far a cut passes the surface it cuts.

TEXT_HEIGHT = 3.2  # Chosen. Strokes are 0.65 mm wide.
TEXT_DEPTH = 0.6  # Three layers of 0.2 mm.
FRONT_TEXT_Y = -9.0
BACK_TEXT_Y = 9.5

LID_THICKNESS = 6.0  # Leaves 3.1 mm under the deepest recess.
BASE_THICKNESS = 13.0  # Covers the tip of the longest screw.
LID_TOP_Z = BASE_THICKNESS + LID_THICKNESS
SCREW_SPACING = 19.0
NUT_SEAT = 11.0  # From the top of the lid. Leaves 5 mm of the base between the nut and the lid.
FRONT = (0.0, -1.0, 0.0)

GAUGE_HEIGHT = 16.0  # Chosen.
GAUGE_CENTER_Y = 45.0
FEATURE_Y = 3.0  # From the centre of the gauge block.

PIN_WIDTH = 5.3  # Chosen.
PIN_CORNER_RADIUS = 1.0  # More than the chamfer at the tip.
PIN_LENGTH = 8.0
PIN_ROOT_FLARE = 1.0  # The root is wider on each side, because pins break there.
PIN_HANDLE_WIDTH = 14.0
PIN_HANDLE_HEIGHT = 8.0
PIN_HOLE_EXTRA_DEPTH = 0.5
PIN_CENTER_X = -43.0

SD_CARD_WIDTH = 24.0  # From the SD Association specification.
SD_CARD_THICKNESS = 2.1  # From the SD Association specification.
SD_SLOT_DEPTH = 12.0
SD_CENTER_X = -12.0

SLIDER_WIDTH = 9.0  # Chosen.
SLIDER_HEIGHT = 15.0  # Chosen.
SLIDER_CORNER_RADIUS = 1.0
SLIDER_CENTER_X = 16.0

HINGE_PIN_DIAMETER = 5.0  # Chosen.
HINGE_PIN_HEAD_DIAMETER = 8.0
HINGE_PIN_HEAD_THICKNESS = 2.0
HINGE_PIN_END = 3.0  # Shows at the far side.
HINGE_LEAF_WIDTH = 8.0  # Along the pin.
HINGE_EAR_THICKNESS = 5.0
HINGE_KNUCKLE_DIAMETER = 11.0
HINGE_LEAF_LENGTH = 18.0  # From the axis.
HINGE_ROOM_TO_TURN = 1.0  # Between the leaf and the gauge block.
HINGE_AXIS_Z = GAUGE_HEIGHT + HINGE_KNUCKLE_DIAMETER / 2 + HINGE_ROOM_TO_TURN
HINGE_CENTER_X = 42.0

FIRST_LAYER_CHAMFER = 0.5  # Keeps a squeezed first layer from changing a fit.


class PlateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    filament: Filament


def build(config: PlateConfig) -> Model:
    hardware = catalogue_for(__file__, config.filament)
    joints = build_joints(hardware)
    slider = Pos(SLIDER_CENTER_X, GAUGE_CENTER_Y + FEATURE_Y, (GAUGE_HEIGHT - SLIDER_HEIGHT) / 2)
    pin = Pos(PIN_CENTER_X, GAUGE_CENTER_Y + FEATURE_Y, GAUGE_HEIGHT)
    hinge = Pos(HINGE_CENTER_X, GAUGE_CENTER_Y + FEATURE_Y, HINGE_AXIS_Z)
    return Model(
        parts=[
            Part("lid", build_lid(joints)),
            Part("base", build_base(joints), print_rotation=(180, 0, 0)),
            Part("gauge", Pos(0, GAUGE_CENTER_Y, 0) * build_gauge(hardware)),
            Part("push_pin", pin * build_push_pin(), print_rotation=(180, 0, 0)),
            Part("slider", slider * build_slider()),
            Part("hinge_leaf", hinge * build_hinge_leaf(hardware), print_rotation=(0, 90, 0)),
            Part("hinge_pin", hinge * build_hinge_pin(hardware), print_rotation=(0, -90, 0)),
        ],
        joints=list(joints.values()),
    )


def build_joints(hardware: Catalogue) -> dict[str, Joint]:
    """The joints by the text that is engraved next to them, from left to right."""
    button_3 = hardware.screw("machine-button", diameter=3, length=14)
    button_4 = hardware.screw("machine-button", diameter=4, length=14)
    button_5 = hardware.screw("machine-button", diameter=5, length=14)
    cylinder_4 = hardware.screw("machine-cylinder", diameter=4, length=12)
    wood_3 = hardware.screw("wood-countersunk", diameter=3, length=16)
    traps = {diameter: NutTrap(hardware.nut(diameter=diameter), NUT_SEAT, slot=FRONT) for diameter in (3, 4, 5)}
    choices = {
        "M3": (button_3, traps[3], None),
        "M3 washer": (button_3, traps[3], hardware.washer(diameter=3)),
        "M4": (button_4, traps[4], None),
        "M4 cylinder": (cylinder_4, traps[4], None),
        "M5": (button_5, traps[5], None),
        "wood 3": (wood_3, None, None),
    }
    left_x = -SCREW_SPACING * (len(choices) - 1) / 2
    return {
        text: Joint(
            name=text,
            catalogue=hardware,
            screw=screw,
            at=Location((left_x + index * SCREW_SPACING, 0, LID_TOP_Z), (180, 0, 0)),
            head_part="lid",
            tip_part="base",
            washer=washer,
            nut=trap,
        )
        for index, (text, (screw, trap, washer)) in enumerate(choices.items())
    }


def build_lid(joints: dict[str, Joint]) -> Shape:
    lid: Shape = Pos(0, 0, BASE_THICKNESS) * block(LID_THICKNESS)
    for text, joint in joints.items():
        lid = lid - joint.head_cut() - engraving(text, joint.at.position.X, BACK_TEXT_Y, LID_TOP_Z)
    return lid - engraving("screw_hole   screw_head_recess   nut_pocket", 0, FRONT_TEXT_Y, LID_TOP_Z)


def build_base(joints: dict[str, Joint]) -> Shape:
    base: Shape = block(BASE_THICKNESS)
    for joint in joints.values():
        base = base - joint.tip_cut()
    return base


def build_gauge(hardware: Catalogue) -> Shape:
    """Centred on the origin, standing on z = 0."""
    gauge: Shape = block(GAUGE_HEIGHT)
    gauge = gauge - Pos(PIN_CENTER_X, FEATURE_Y, GAUGE_HEIGHT) * push_hole(hardware)
    gauge = gauge - Pos(SD_CENTER_X, FEATURE_Y, GAUGE_HEIGHT) * sd_slot(hardware)
    gauge = gauge - Pos(SLIDER_CENTER_X, FEATURE_Y, 0) * slider_channel(hardware)
    gauge = gauge + Pos(HINGE_CENTER_X, FEATURE_Y, HINGE_AXIS_Z) * hinge_ears(hardware)
    for text, x in {
        "push_together": PIN_CENTER_X,
        "drop_in": SD_CENTER_X,
        "sliding": SLIDER_CENTER_X,
        "hinge": HINGE_CENTER_X,
    }.items():
        gauge = gauge - engraving(text, x, FRONT_TEXT_Y, GAUGE_HEIGHT)
    return gauge


def push_pin_shape(clearance_per_side: float, length: float, top: float) -> Shape:
    """The pin pointing down from z = 0, with its flared root. The pin and its hole both use this outline."""

    def outline(grow: float) -> RectangleRounded:
        width = PIN_WIDTH + 2 * (clearance_per_side + grow)
        return RectangleRounded(width, width, PIN_CORNER_RADIUS + clearance_per_side + grow)

    straight = Pos(0, 0, -length) * extrude(outline(0), length)
    root = loft([Plane.XY.offset(-PIN_ROOT_FLARE) * outline(0), outline(PIN_ROOT_FLARE)])
    pin: Shape = straight + root
    return pin + extrude(outline(PIN_ROOT_FLARE), top) if top else pin


def push_hole(hardware: Catalogue) -> Shape:
    return push_pin_shape(hardware.clearance("push_together"), PIN_LENGTH + PIN_HOLE_EXTRA_DEPTH, OVERSHOOT)


def build_push_pin() -> Shape:
    """The underside of the handle is at z = 0 and the pin points down."""
    pin = push_pin_shape(0, PIN_LENGTH, 0)
    pin = chamfer(pin.faces().sort_by(Axis.Z)[0].edges(), FIRST_LAYER_CHAMFER)
    handle = extrude(RectangleRounded(PIN_HANDLE_WIDTH, PIN_HANDLE_WIDTH, 2), PIN_HANDLE_HEIGHT)
    return handle + pin


def sd_slot(hardware: Catalogue) -> Shape:
    width, thickness = (hardware.fitted(size, "drop_in") for size in (SD_CARD_WIDTH, SD_CARD_THICKNESS))
    return Pos(0, 0, (OVERSHOOT - SD_SLOT_DEPTH) / 2) * Box(width, thickness, SD_SLOT_DEPTH + OVERSHOOT)


def slider_outline(clearance_per_side: float) -> RectangleRounded:
    width = SLIDER_WIDTH + 2 * clearance_per_side
    return RectangleRounded(width, width, SLIDER_CORNER_RADIUS + clearance_per_side)


def slider_channel(hardware: Catalogue) -> Shape:
    outline = slider_outline(hardware.clearance("sliding"))
    wide = slider_outline(hardware.clearance("sliding") + FIRST_LAYER_CHAMFER)
    channel = Pos(0, 0, -OVERSHOOT) * extrude(outline, GAUGE_HEIGHT + 2 * OVERSHOOT)
    return channel + loft([wide, Plane.XY.offset(FIRST_LAYER_CHAMFER) * outline])


def build_slider() -> Shape:
    slider = extrude(slider_outline(0), SLIDER_HEIGHT)
    return chamfer(slider.faces().sort_by(Axis.Z)[0].edges(), FIRST_LAYER_CHAMFER)


def along_x(outline: Sketch, width: float) -> Shape:
    """An outline drawn in Y and Z, extruded to both sides of x = 0."""
    return extrude(Plane.YZ * outline, width / 2, both=True)


def hinge_gap(hardware: Catalogue) -> float:
    return hardware.fitted(HINGE_LEAF_WIDTH, "hinge")


def hinge_width(hardware: Catalogue) -> float:
    return hinge_gap(hardware) + 2 * HINGE_EAR_THICKNESS


def hinge_ears(hardware: Catalogue) -> Shape:
    """Around the axis at the origin, with feet that reach into the gauge block."""
    radius, foot_z = HINGE_KNUCKLE_DIAMETER / 2, GAUGE_HEIGHT - HINGE_AXIS_Z - OVERSHOOT
    foot = Polygon((-radius, foot_z), (radius, foot_z), (radius, 0), (-radius, 0), align=None)
    ears = along_x(Circle(radius), hinge_width(hardware)) + along_x(foot, hinge_width(hardware))
    gap_bottom_z = GAUGE_HEIGHT - HINGE_AXIS_Z
    gap = Pos(0, 0, gap_bottom_z + HINGE_KNUCKLE_DIAMETER) * Box(
        hinge_gap(hardware), 4 * radius, 2 * HINGE_KNUCKLE_DIAMETER
    )
    return (
        ears
        - gap
        - along_x(Circle(hardware.fitted(HINGE_PIN_DIAMETER, "hinge") / 2), hinge_width(hardware) + 2 * OVERSHOOT)
    )


def build_hinge_leaf(hardware: Catalogue) -> Shape:
    """Around the axis at the origin, pointing up."""
    radius = HINGE_KNUCKLE_DIAMETER / 2
    flag = Polygon((-radius, 0), (radius, 0), (radius, HINGE_LEAF_LENGTH), (-radius, HINGE_LEAF_LENGTH), align=None)
    leaf = along_x(Circle(radius), HINGE_LEAF_WIDTH) + along_x(flag, HINGE_LEAF_WIDTH)
    return leaf - along_x(Circle(hardware.fitted(HINGE_PIN_DIAMETER, "hinge") / 2), HINGE_LEAF_WIDTH + 2 * OVERSHOOT)


def build_hinge_pin(hardware: Catalogue) -> Shape:
    """On the axis at the origin, with its head at the left, where it touches the ear."""
    length = hinge_width(hardware) + HINGE_PIN_END
    pin = Pos(0, 0, length / 2) * Cylinder(HINGE_PIN_DIAMETER / 2, length)
    pin = chamfer(pin.faces().sort_by(Axis.Z)[-1].edges(), FIRST_LAYER_CHAMFER)
    head = Pos(0, 0, -HINGE_PIN_HEAD_THICKNESS / 2) * Cylinder(HINGE_PIN_HEAD_DIAMETER / 2, HINGE_PIN_HEAD_THICKNESS)
    return Pos(-hinge_width(hardware) / 2, 0, 0) * (pin + head).rotate(Axis.Y, 90)


def block(height: float) -> Shape:
    return extrude(RectangleRounded(BLOCK_WIDTH, BLOCK_LENGTH, BLOCK_CORNER_RADIUS), height)


def engraving(text: str, center_x: float, center_y: float, surface_z: float) -> Shape:
    letters = Text(text, TEXT_HEIGHT / CAP_HEIGHT_RATIO, font_path=str(FONT_PATH))
    return Pos(center_x, center_y, surface_z - TEXT_DEPTH) * extrude(letters, TEXT_DEPTH + OVERSHOOT)
