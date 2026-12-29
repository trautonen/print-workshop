"""The frame and the boxes.

X is the width, Y is the length, and Z points up. The frame and every box are centred on the origin, each with its
underside at z = 0, because the config does not say where a box stands. In assembly.step the frame and the boxes
therefore overlap. The pieces of a split frame lie where they sit in the frame.
"""

from functools import partial

from workshop.model import BridgeDirection, BrimEars, Model, Part, WallGenerator
from workshop.printer import Printer

from .box import build_box
from .box_shape import BoxShape
from .cell import Frame, check_boxes_fit_frame, check_widened
from .config import Corners, StorageGridConfig
from .frame import build_frame, build_frame_piece
from .piece import Piece, check_max_piece_cells, frame_pieces
from .seam import seam_strokes


def build(config: StorageGridConfig, printer: Printer) -> Model:
    """The frame, in pieces if the printer or the config splits it, and one part for each box of the config."""
    frame = Frame.from_config(config.frame)
    check_widened(config, frame)
    check_boxes_fit_frame(config, frame)
    check_max_piece_cells(config.frame.max_piece_cells, frame)
    pieces = frame_pieces(frame, config.frame.max_piece_cells, printer)
    boxes = [box_part(number, BoxShape(box, frame)) for number, box in enumerate(config.box, start=1)]
    return Model(parts=[*frame_parts(frame, pieces, config.frame.corners, config.frame.brim_ears), *boxes])


def frame_parts(frame: Frame, pieces: list[Piece], corners: Corners, brim_ears: BrimEars | None) -> list[Part]:
    """The part of a frame in one piece, or one part for each piece with its column and row in its object name.

    `corners` shapes the four outer corners of the whole frame.
    """
    whole_frame = build_frame(frame, corners)
    if len(pieces) == 1:
        return [Part("frame", whole_frame, brim_ears=brim_ears)]
    column_starts = sorted({piece.columns.start for piece in pieces})
    row_starts = sorted({piece.rows.start for piece in pieces})
    return [
        Part(
            f"frame_{number}",
            build_frame_piece(frame, whole_frame, piece),
            object_name=(
                f"frame {number} column {column_starts.index(piece.columns.start) + 1} "
                f"row {row_starts.index(piece.rows.start) + 1}"
            ),
            brim_ears=brim_ears,
        )
        for number, piece in enumerate(pieces, start=1)
    ]


def box_part(number: int, shape: BoxShape) -> Part:
    """A box with its painted seams.

    Its part and object names have its floor design and wall thickness, and its object name has its bevel.
    """
    box = shape.config
    cells_x, cells_y, height_units = box.size
    wall = f"{box.wall:g}"
    object_name = f"box {number} {cells_x:g}x{cells_y:g}x{height_units} {box.floor} {wall} {box.bevel} bevel"
    if box.widened is not None:
        object_name += f" widened {box.widened}"
    if box.half_pitch_grooves:
        object_name += " half pitch grooves"
    return Part(
        f"box_{number}_{box.floor}_{wall.replace('.', '_')}",
        build_box(shape),
        object_name=object_name,
        seam=partial(seam_strokes, shape=shape),
        brim_ears=box.brim_ears,
        bridge_direction=BridgeDirection.DIAGONAL if shape.has_grooves else None,
        wall_generator=WallGenerator.ARACHNE,
    )
