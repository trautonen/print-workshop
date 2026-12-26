"""Screw joints: the holes they need and the hardware in them."""

import math
from dataclasses import dataclass

from build123d import Circle, Cone, Location, Part, Polygon, Pos, Rectangle, Rot, Vector, extrude
from build123d.topology import Shape

from workshop.error import WorkshopError
from workshop.hardware import Catalogue, Nut, Screw, Washer
from workshop.model import Hardware

CUT_OVERSHOOT = 1.0  # How far a cut passes the surface it cuts, so that no skin remains.
END_GAP = 0.3  # Past the screw's tip, and past the nut.


@dataclass(frozen=True)
class NutTrap:
    """Where the nut of a joint sits, and how it is pushed in."""

    nut: Nut
    seat: float
    """From the outer surface to the face of the nut that carries the load."""
    slot: tuple[float, float, float] | None = None
    """Direction from the screw to the opening the nut is pushed in through, in the model's coordinates.
    None: the nut is pushed in along the screw, from the tip's side."""
    slot_length: float = 40.0
    """From the nut to the outside. A nut that lies deep in a part needs a longer slot."""


@dataclass(frozen=True)
class Joint:
    """One screw that holds two parts together.

    Shapes are made with the outer surface at z = 0 and the screw pointing to +Z, then placed with `at`.
    """

    name: str
    catalogue: Catalogue
    screw: Screw
    at: Location
    """The origin is on the outer surface where the head is, with +Z into the material."""
    head_part: str
    tip_part: str
    washer: Washer | None = None
    nut_trap: NutTrap | None = None
    """None: the screw cuts its thread into a pilot hole."""
    tip_may_show: bool = False

    def __post_init__(self) -> None:
        if self.nut_trap is None and self.screw.pilot_diameter is None:
            raise WorkshopError(
                f"joint {self.name}: a {self.screw.type} screw cuts no thread of its own and needs a nut trap. "
                "Set nut_trap or choose a screw type with a pilot hole"
            )
        if self.nut_trap is None and self.head_part == self.tip_part:
            raise WorkshopError(
                f"joint {self.name}: a screw without a nut trap must join two different parts. "
                "Set nut_trap or set tip_part to a part other than head_part"
            )
        nut = self.nut_trap.nut if self.nut_trap else None
        for field, item in {"nut_trap.nut": nut, "washer": self.washer}.items():
            if item and item.diameter != self.screw.diameter:
                raise WorkshopError(
                    f"joint {self.name}: {field} is for {item.diameter:g} mm screws, not {self.screw.diameter:g} mm. "
                    f"Set {field} to one for {self.screw.diameter:g} mm screws"
                )
        if self.washer and self.is_countersunk:
            raise WorkshopError(
                f"joint {self.name}: a countersunk head takes no washer. "
                "Remove washer or choose a screw whose head is not countersunk"
            )
        if self.nut_trap and self.nut_trap.slot:
            if self.slot_direction.length < 1e-6:
                raise WorkshopError(
                    f"joint {self.name}: nut_trap.slot has no direction. "
                    "Set nut_trap.slot to a direction at a right angle to the screw, "
                    "or to None to push the nut in along the screw"
                )
            if abs(self.slot_direction.Z) > 1e-6:
                raise WorkshopError(
                    f"joint {self.name}: nut_trap.slot is not at a right angle to the screw. "
                    "Set nut_trap.slot to a direction at a right angle to the screw"
                )

    @property
    def is_countersunk(self) -> bool:
        return self.screw.head == "countersunk"

    @property
    def washer_thickness(self) -> float:
        return self.washer.thickness if self.washer else 0.0

    @property
    def head_top_z(self) -> float:
        """The top of the head.

        A countersunk head sinks into its recess, which is wider, until the cones touch. Other heads end flush.
        """
        if self.is_countersunk:
            return cone_height(self.recess_diameter, self.screw.head_diameter, self.screw.head_angle)
        return 0.0

    @property
    def head_bottom_z(self) -> float:
        return self.head_top_z + self.screw.head_height

    @property
    def tip_z(self) -> float:
        """The tip of the screw. The length of a countersunk screw includes its head."""
        return (self.head_top_z if self.is_countersunk else self.head_bottom_z) + self.screw.length

    @property
    def hole_diameter(self) -> float:
        return self.catalogue.fitted(self.screw.diameter, "screw_hole")

    @property
    def recess_diameter(self) -> float:
        widest = max(self.screw.head_diameter, self.washer.outer_diameter if self.washer else 0.0)
        return self.catalogue.fitted(widest, "screw_head_recess")

    @property
    def recess_depth(self) -> float:
        if self.is_countersunk:
            return cone_height(self.recess_diameter, self.hole_diameter, self.screw.head_angle)
        return self.head_bottom_z + self.washer_thickness

    @property
    def head_seat_radius(self) -> float:
        """Halfway between the edge of the hole and the edge of the head or washer."""
        widest = self.washer.outer_diameter if self.washer else self.screw.head_diameter
        return (self.hole_diameter + widest) / 4

    @property
    def head_seat_z(self) -> float:
        """Where the plastic starts at that radius."""
        if self.is_countersunk:
            return cone_height(self.recess_diameter, 2 * self.head_seat_radius, self.screw.head_angle)
        return self.recess_depth

    @property
    def nut_seat_radius(self) -> float:
        """Halfway between the edge of the hole and the flats of the nut."""
        assert self.nut_trap is not None
        return (self.hole_diameter + self.nut_trap.nut.across_flats) / 4

    @property
    def tip_hole_diameter(self) -> float:
        if self.nut_trap is None and self.screw.pilot_diameter is not None:
            return self.screw.pilot_diameter
        return self.hole_diameter

    @property
    def slot_direction(self) -> Vector:
        """The nut's slot in the joint's own coordinates."""
        assert self.nut_trap is not None and self.nut_trap.slot is not None
        to_joint = self.at.inverse()
        return (to_joint * Pos(*self.nut_trap.slot)).position - to_joint.position

    @property
    def slot_angle(self) -> float:
        """Degrees about the screw. A corner of the nut points there."""
        if self.nut_trap is None or self.nut_trap.slot is None:
            return 0.0
        return math.degrees(math.atan2(self.slot_direction.Y, self.slot_direction.X))

    def head_cut(self) -> Shape:
        """The cut for the head part: the recess and the hole for the screw."""
        cut: Shape = cylinder(self.hole_diameter, -CUT_OVERSHOOT, self.tip_z + END_GAP)
        if self.is_countersunk:
            cut = cut + cylinder(self.recess_diameter, -CUT_OVERSHOOT, 0)
            cut = cut + cone(self.recess_diameter, self.hole_diameter, 0, self.recess_depth)
        else:
            cut = cut + cylinder(self.recess_diameter, -CUT_OVERSHOOT, self.recess_depth)
        return self.at * cut

    def tip_cut(self) -> Shape:
        """The cut for the tip part: the pilot hole, or the hole for the screw and the nut trap."""
        cut: Shape = cylinder(self.tip_hole_diameter, self.head_bottom_z, self.tip_z + END_GAP)
        if self.nut_trap:
            across_flats = self.catalogue.fitted(self.nut_trap.nut.across_flats, "nut_pocket")
            cut = cut + self.nut_path(
                self.nut_trap, across_flats, self.nut_trap.nut.thickness + END_GAP, self.nut_trap.slot_length
            )
        return self.at * cut

    def nut_path(self, trap: NutTrap, across_flats: float, height: float, length: float) -> Shape:
        """The space the nut passes through, `length` long from its seat."""
        if trap.slot is None:
            return Pos(0, 0, trap.seat) * hexagon(across_flats, length)
        slot = Pos(length / 2, 0) * Rectangle(length, across_flats)
        path = hexagon(across_flats, height) + extrude(slot, height)
        return Pos(0, 0, trap.seat) * Rot(0, 0, self.slot_angle) * path

    def screw_shape(self, shank_diameter: float) -> Shape:
        head: Shape
        if self.is_countersunk:
            head = cone(self.screw.head_diameter, self.screw.diameter, self.head_top_z, self.head_bottom_z)
        else:
            head = cylinder(self.screw.head_diameter, self.head_top_z, self.head_bottom_z)
        return self.at * (head + cylinder(shank_diameter, self.head_bottom_z, self.tip_z))

    def hardware(self) -> list[Hardware]:
        items = [Hardware(f"{self.name} screw", self.screw_shape(self.screw.diameter))]
        if self.washer:
            bottom = self.head_bottom_z + self.washer.thickness
            ring = cylinder(self.washer.outer_diameter, self.head_bottom_z, bottom)
            hole = cylinder(self.washer.inner_diameter, self.head_bottom_z - CUT_OVERSHOOT, bottom + CUT_OVERSHOOT)
            items.append(Hardware(f"{self.name} washer", self.at * (ring - hole)))
        if self.nut_trap:
            nut = self.nut_trap.nut
            bored = hexagon(nut.across_flats, nut.thickness) - cylinder(nut.diameter, -CUT_OVERSHOOT, 2 * nut.thickness)
            place = self.at * Pos(0, 0, self.nut_trap.seat) * Rot(0, 0, self.slot_angle)
            items.append(Hardware(f"{self.name} nut", place * bored))
        return items


def cylinder(diameter: float, bottom: float, top: float) -> Part:
    """A cylinder round the Z axis from `bottom` to `top`."""
    return Pos(0, 0, bottom) * extrude(Circle(diameter / 2), top - bottom)


def cone(first_diameter: float, last_diameter: float, first_z: float, last_z: float) -> Shape:
    """A cone round the Z axis, with `first_diameter` at `first_z` and `last_diameter` at `last_z`."""
    return Pos(0, 0, (first_z + last_z) / 2) * Cone(first_diameter / 2, last_diameter / 2, last_z - first_z)


def cone_height(first_diameter: float, last_diameter: float, angle: float | None) -> float:
    """The height over which a cone with this full angle narrows from the first diameter to the last."""
    assert angle is not None
    return (first_diameter - last_diameter) / 2 / math.tan(math.radians(angle / 2))


def hexagon(across_flats: float, height: float) -> Part:
    """A hexagonal prism with a corner pointing to +X, so that two flats lie along X."""
    radius = across_flats / math.sqrt(3)
    corners = [(radius * math.cos(k * math.pi / 3), radius * math.sin(k * math.pi / 3)) for k in range(6)]
    return extrude(Polygon(*corners, align=None), height)
