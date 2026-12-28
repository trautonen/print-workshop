"""The adapter: the hose socket and the spigot of one tool, joined into one part.

The origin is at the centre of the mating face at z = 0, where the two join. The hose socket points towards +Z and the
spigot towards -Z. The clip pockets of the hose socket are at +Y and -Y, and its key grooves are at +X and -X.
"""

from collections.abc import Callable

from build123d.topology import Shape

from workshop.model import Model, Part

from .config import NilfiskAdaptersConfig, Tool
from .dewalt_spigot import build_dewalt_spigot
from .hose_socket import build_hose_socket


def build(config: NilfiskAdaptersConfig) -> Model:
    """The adapter for the tool of the config."""
    adapter = build_hose_socket() + SPIGOT_BUILDERS[config.tool]()
    return Model(parts=[Part("adapter", adapter, object_name=f"nilfisk adapter {config.tool}")])


SPIGOT_BUILDERS: dict[Tool, Callable[[], Shape]] = {Tool.DEWALT_DWE7492: build_dewalt_spigot}
