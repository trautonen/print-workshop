"""The adapter: the hose socket and the spigot of one tool, joined into one part.

The origin is at the centre of the mating face at z = 0, where the two join. The hose socket points towards +Z and the
spigot towards -Z. In the DeWalt adapter, the clip pockets of the hose socket are at +Y and -Y, and its key grooves are
at +X and -X. In the Bosch adapter, the socket is turned by 90 degrees about Z. Its clip pockets are at +X and -X, on
the side of the clips of the spigot, and its key grooves are at +Y and -Y.
"""

from collections.abc import Callable
from dataclasses import dataclass

from build123d import Rot
from build123d.topology import Shape

from workshop.filament import Filament
from workshop.model import Model, Part

from .bosch_spigot import build_bosch_channels, build_bosch_spigot
from .config import NilfiskAdaptersConfig, Tool
from .dewalt_spigot import build_dewalt_spigot
from .hose_socket import build_hose_socket
from .parameters import (
    BOSCH_THROAT_LIP_FROM_AXIS,
    DEWALT_THROAT_LIP_FROM_AXIS,
    DEWALT_THROAT_LIP_FROM_AXIS_AT_HOSE_STOP,
    LAYER_HEIGHT,
)


@dataclass(frozen=True)
class Spigot:
    """The spigot of one tool, how the hose socket joins it and how the adapter prints."""

    build: Callable[[], Shape]
    throat_lip_from_axis: float
    """From the axis to the flat side of each throat lip of the hose socket, at the mating face."""
    throat_lip_from_axis_at_hose_stop: float
    """From the axis to the flat side of each throat lip of the hose socket, at the hose stop."""
    build_socket_cut: Callable[[], Shape] | None = None
    """What the spigot takes out of the hose socket."""
    print_rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    """Degrees about X, then Y, then Z, that turn the adapter onto the plate."""
    socket_angle: float = 0.0
    """Degrees about Z that turn the hose socket against the spigot."""


def build(config: NilfiskAdaptersConfig) -> Model:
    """The adapter for the tool of the config."""
    spigot = SPIGOTS[config.tool]
    socket = build_hose_socket(spigot.throat_lip_from_axis, spigot.throat_lip_from_axis_at_hose_stop)
    socket = Rot(0, 0, spigot.socket_angle) * socket
    if spigot.build_socket_cut is not None:
        socket = socket - spigot.build_socket_cut()
    adapter = socket + spigot.build()
    object_name = f"nilfisk adapter {config.tool}"
    part = Part(
        "adapter",
        adapter,
        print_rotation=spigot.print_rotation,
        layer_height=LAYER_HEIGHT,
        filament=Filament.PETG,
        object_name=object_name,
    )
    return Model(parts=[part])


SPIGOTS: dict[Tool, Spigot] = {
    Tool.BOSCH_GCM_8_SJL: Spigot(
        build_bosch_spigot,
        BOSCH_THROAT_LIP_FROM_AXIS,
        BOSCH_THROAT_LIP_FROM_AXIS,
        build_socket_cut=build_bosch_channels,
        print_rotation=(180, 0, 0),
        socket_angle=90,
    ),
    Tool.DEWALT_DWE7492: Spigot(
        build_dewalt_spigot,
        DEWALT_THROAT_LIP_FROM_AXIS,
        DEWALT_THROAT_LIP_FROM_AXIS_AT_HOSE_STOP,
    ),
}
