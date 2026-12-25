"""Screw joints between the lid and the base."""

from build123d import Location

from workshop.hardware import Catalogue
from workshop.joints import Joint, NutTrap

from .parameters import LID_TOP_Z, NUT_SEAT, SCREW_SPACING

FRONT = (0.0, -1.0, 0.0)


def screw_joints(catalogue: Catalogue) -> list[Joint]:
    """The joints between the lid and the base, named by the text that the lid engraves, from left to right."""
    button_3 = catalogue.screw("machine-button", diameter=3, length=14)
    button_4 = catalogue.screw("machine-button", diameter=4, length=14)
    button_5 = catalogue.screw("machine-button", diameter=5, length=14)
    cylinder_4 = catalogue.screw("machine-cylinder", diameter=4, length=12)
    wood_3 = catalogue.screw("wood-countersunk", diameter=3, length=16)
    traps = {diameter: NutTrap(catalogue.nut(diameter=diameter), NUT_SEAT, slot=FRONT) for diameter in (3, 4, 5)}
    choices = {
        "M3": (button_3, traps[3], None),
        "M3 washer": (button_3, traps[3], catalogue.washer(diameter=3)),
        "M4": (button_4, traps[4], None),
        "M4 cylinder": (cylinder_4, traps[4], None),
        "M5": (button_5, traps[5], None),
        "wood 3": (wood_3, None, None),
    }
    left_x = -SCREW_SPACING * (len(choices) - 1) / 2
    return [
        Joint(
            name=name,
            catalogue=catalogue,
            screw=screw,
            at=Location((left_x + index * SCREW_SPACING, 0, LID_TOP_Z), (180, 0, 0)),
            head_part="lid",
            tip_part="base",
            washer=washer,
            nut_trap=trap,
        )
        for index, (name, (screw, trap, washer)) in enumerate(choices.items())
    ]
