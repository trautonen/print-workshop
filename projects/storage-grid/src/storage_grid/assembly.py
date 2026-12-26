"""The frame and the boxes.

X is the width, Y is the length, and Z points up. The frame and every box are centred on the origin, each with its
underside at z = 0, because the config does not say where a box stands. In assembly.step the parts therefore overlap.
"""

from workshop.model import Model, Part

from .box import build_box
from .config import BoxConfig, StorageGridConfig
from .frame import build_frame


def build(config: StorageGridConfig) -> Model:
    """The frame and one part for each box of the config."""
    frame = Part("frame", build_frame(*config.frame.size))
    return Model(parts=[frame, *(box_part(number, box) for number, box in enumerate(config.box, start=1))])


def box_part(number: int, box: BoxConfig) -> Part:
    """A box with its floor design and wall thickness in its names."""
    cells_x, cells_y, height_units = box.size
    wall = f"{box.wall:g}"
    object_name = f"box {number} {cells_x:g}x{cells_y:g}x{height_units} {box.floor} {wall}"
    if box.half_pitch_grooves:
        object_name += " half pitch grooves"
    return Part(f"box_{number}_{box.floor}_{wall.replace('.', '_')}", build_box(box), object_name=object_name)
