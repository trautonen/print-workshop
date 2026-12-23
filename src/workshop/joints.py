"""Screw joints: the holes they need, the hardware in them, and checks that they can be assembled."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from build123d import Circle, Cone, Location, Part, Polygon, Pos, Rectangle, Rot, Solid, Vector, extrude
from build123d.topology import Shape

from workshop.checks import CheckResult, Level
from workshop.errors import WorkshopError
from workshop.hardware import Catalogue, Nut, Screw, Washer
from workshop.model import Hardware, Model

OVERSHOOT = 1.0  # above the outer surface, so that no skin remains
END_GAP = 0.3  # past the screw's tip, and past the nut
SCREWDRIVER_LENGTH = 50.0
TIP_COVER = 0.6  # plastic that hides the tip, measured from the tip
MIN_WALL = 2.5
MIN_SEAT = 1.0  # plastic that carries the load of the head or nut
MIN_GRIP = 2.0  # of a wood screw's diameter
WALL_STEP = 0.2
PROBE_STEP = 0.1  # along the screw
WALL_ANGLES = [30.0 * index for index in range(12)]
SLOT_HALF_ANGLE = 70  # to each side of the slot, where a nut trap is open
MAX_SHARED_VOLUME = 0.01  # mm3, for rounding in the CAD kernel


@dataclass(frozen=True)
class NutTrap:
    nut: Nut
    seat: float
    """From the outer surface to the face of the nut that carries the load."""
    slot: tuple[float, float, float] | None = None
    """Direction from the screw to the opening the nut is pushed in through, in the model's coordinates.
    None: the nut is pushed in along the screw, from the tip's side."""
    slot_length: float = 40.0
    """From the nut to the outside. Make it longer when the nut lies deep in a part."""


@dataclass(frozen=True)
class Joint:
    """One screw that holds two parts together.

    Shapes are made with the outer surface at z = 0 and the screw pointing to +Z, then placed with `at`.
    """

    name: str
    catalogue: Catalogue
    screw: Screw
    at: Location
    """Origin on the outer surface where the head is, with +Z into the material."""
    head_part: str
    tip_part: str
    head_sink: float = 0.0
    """How far the top of the head lies below the surface."""
    head_raised: bool = False
    """The head stands on the surface, without a recess."""
    washer: Washer | None = None
    nut: NutTrap | None = None
    """None: the screw cuts its thread into a pilot hole."""
    tip_may_show: bool = False

    def __post_init__(self) -> None:
        if self.nut is None and self.screw.pilot_diameter is None:
            raise WorkshopError(f"{self.name}: a {self.screw.type} screw needs a nut")
        if self.nut is None and self.head_part == self.tip_part:
            raise WorkshopError(f"{self.name}: a screw without a nut must join two different parts")
        for kind, item in {"nut": self.nut.nut if self.nut else None, "washer": self.washer}.items():
            if item and item.diameter != self.screw.diameter:
                raise WorkshopError(
                    f"{self.name}: the {kind} is for {item.diameter:g} mm screws, not {self.screw.diameter:g} mm"
                )
        if self.head_sink < 0:
            raise WorkshopError(f"{self.name}: head_sink can't be negative. Use head_raised")
        if self.head_raised and (self.head_sink or self.is_countersunk):
            raise WorkshopError(f"{self.name}: a raised head can't be sunk or countersunk")
        if self.washer and self.is_countersunk:
            raise WorkshopError(f"{self.name}: a countersunk head takes no washer")
        if self.nut and self.nut.slot and (abs(self.slot_direction.Z) > 1e-6 or self.slot_direction.length < 1e-6):
            raise WorkshopError(f"{self.name}: the nut's slot must be at a right angle to the screw")

    @property
    def is_countersunk(self) -> bool:
        return self.screw.head == "countersunk"

    @property
    def washer_thickness(self) -> float:
        return self.washer.thickness if self.washer else 0.0

    @property
    def head_top_z(self) -> float:
        return -self.screw.head_height - self.washer_thickness if self.head_raised else self.head_sink

    @property
    def head_bottom_z(self) -> float:
        return self.head_top_z + self.screw.head_height

    @property
    def tip_z(self) -> float:
        """The length of a countersunk screw includes its head."""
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
        if self.head_raised:
            return 0.0
        if self.is_countersunk:
            return self.head_sink + cone_height(self.recess_diameter, self.hole_diameter, self.screw.head_angle)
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
            return self.head_sink + cone_height(self.recess_diameter, 2 * self.head_seat_radius, self.screw.head_angle)
        return self.recess_depth

    @property
    def tip_hole_diameter(self) -> float:
        if self.nut is None and self.screw.pilot_diameter is not None:
            return self.screw.pilot_diameter
        return self.hole_diameter

    @property
    def slot_direction(self) -> Vector:
        """The nut's slot in the joint's own coordinates."""
        assert self.nut is not None and self.nut.slot is not None
        to_joint = self.at.inverse()
        return (to_joint * Pos(*self.nut.slot)).position - to_joint.position

    @property
    def slot_angle(self) -> float:
        """Degrees about the screw. A corner of the nut points there."""
        if self.nut is None or self.nut.slot is None:
            return 0.0
        return math.degrees(math.atan2(self.slot_direction.Y, self.slot_direction.X))

    def head_cut(self) -> Shape:
        """To remove from the head part: the recess and the hole for the screw."""
        cut: Shape = cylinder(self.hole_diameter, -OVERSHOOT, self.tip_z + END_GAP)
        if self.is_countersunk:
            depth = self.recess_depth
            cut = cut + cylinder(self.recess_diameter, -OVERSHOOT, self.head_sink)
            cut = cut + cone(self.recess_diameter, self.hole_diameter, self.head_sink, depth)
        elif not self.head_raised:
            cut = cut + cylinder(self.recess_diameter, -OVERSHOOT, self.recess_depth)
        return self.at * cut

    def tip_cut(self) -> Shape:
        """To remove from the tip part: the pilot hole, or the hole for the screw and the nut trap."""
        cut: Shape = cylinder(self.tip_hole_diameter, self.head_bottom_z, self.tip_z + END_GAP)
        if self.nut:
            across_flats = self.catalogue.fitted(self.nut.nut.across_flats, "nut_pocket")
            cut = cut + self.nut_path(self.nut, across_flats, self.nut.nut.thickness + END_GAP, self.nut.slot_length)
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
            hole = cylinder(self.washer.inner_diameter, self.head_bottom_z - OVERSHOOT, bottom + OVERSHOOT)
            items.append(Hardware(f"{self.name} washer", self.at * (ring - hole)))
        if self.nut:
            nut = self.nut.nut
            bored = hexagon(nut.across_flats, nut.thickness) - cylinder(nut.diameter, -OVERSHOOT, 2 * nut.thickness)
            place = self.at * Pos(0, 0, self.nut.seat) * Rot(0, 0, self.slot_angle)
            items.append(Hardware(f"{self.name} nut", place * bored))
        return items


def cylinder(diameter: float, bottom: float, top: float) -> Part:
    return Pos(0, 0, bottom) * extrude(Circle(diameter / 2), top - bottom)


def cone(first_diameter: float, last_diameter: float, first_z: float, last_z: float) -> Shape:
    return Pos(0, 0, (first_z + last_z) / 2) * Cone(first_diameter / 2, last_diameter / 2, last_z - first_z)


def cone_height(first_diameter: float, last_diameter: float, angle: float | None) -> float:
    assert angle is not None
    return (first_diameter - last_diameter) / 2 / math.tan(math.radians(angle / 2))


def hexagon(across_flats: float, height: float) -> Part:
    """A corner points to +X, so two flats lie along X."""
    radius = across_flats / math.sqrt(3)
    corners = [(radius * math.cos(k * math.pi / 3), radius * math.sin(k * math.pi / 3)) for k in range(6)]
    return extrude(Polygon(*corners, align=None), height)


def check_joint(joint: Joint, model: Model) -> list[CheckResult]:
    parts = {part.name: [part.shape, *part.inlays.values()] for part in model.parts}
    near_screw = {
        name: [solid for shape in parts[name] for solid in crop(shape, joint)]
        for name in (joint.head_part, joint.tip_part)
    }
    results: list[CheckResult] = []

    def report(message: str) -> None:
        results.append(CheckResult(joint.name, Level.PROBLEM, message))

    def parts_in_the_way(shape: Shape) -> list[str]:
        return [
            name for name, shapes in parts.items() if sum(shared_volume(shape, s) for s in shapes) > MAX_SHARED_VOLUME
        ]

    for item in joint.hardware():
        kind = item.name.removeprefix(f"{joint.name} ")
        for name in parts_in_the_way(item.shape):
            if kind == "screw" and joint.nut is None and name == joint.tip_part:
                continue  # its thread cuts into this part
            report(f"the {kind} runs into {name}")
    if joint.nut is None and joint.tip_part in parts_in_the_way(joint.screw_shape(joint.tip_hole_diameter)):
        report(f"the screw runs into {joint.tip_part} outside its pilot hole")

    if joint.nut:
        nut = joint.nut.nut
        # Longer than the slot by one nut, so that a slot with a closed end is found.
        length = joint.nut.slot_length + nut.across_flats
        path = joint.at * joint.nut_path(joint.nut, nut.across_flats, nut.thickness, length)
        if blocking := parts_in_the_way(path):
            report(f"the nut can't be pushed in, {' and '.join(blocking)} is in the way")
        missing = joint.nut.seat + nut.thickness - joint.tip_z
        if missing > 1e-6:
            report(f"the screw is {missing:.1f} mm too short to reach through its nut")

    if not joint.tip_may_show and not is_inside(near_screw[joint.tip_part], joint.at, 0, 0, joint.tip_z + TIP_COVER):
        report(f"the tip comes out of {joint.tip_part}. Use a shorter screw, or set tip_may_show")

    for name, place, wall in thin_walls(joint, near_screw):
        report(f"only {wall:.1f} mm of plastic around the {place} in {name}, at least {MIN_WALL:g} mm is needed")

    head_solids, tip_solids = near_screw[joint.head_part], near_screw[joint.tip_part]
    if seat_thickness(head_solids, joint.at, joint.head_seat_radius, joint.head_seat_z, 1) < MIN_SEAT:
        report(f"less than {MIN_SEAT:g} mm of plastic under the head in {joint.head_part}")
    if joint.nut:
        nut_seat_radius = (joint.hole_diameter + joint.nut.nut.across_flats) / 4
        if seat_thickness(tip_solids, joint.at, nut_seat_radius, joint.nut.seat, -1) < MIN_SEAT:
            report(f"less than {MIN_SEAT:g} mm of plastic above the nut in {joint.tip_part}")
    else:
        grip, needed = grip_length(joint, tip_solids), MIN_GRIP * joint.screw.diameter
        if grip < needed - PROBE_STEP:
            report(f"the screw grips only {grip:.1f} mm of {joint.tip_part}, at least {needed:g} mm is needed")

    driver = joint.at * cylinder(joint.screw.head_diameter, joint.head_top_z - SCREWDRIVER_LENGTH, joint.head_top_z)
    if blocking := parts_in_the_way(driver):
        report(f"the screwdriver can't reach the head, {' and '.join(blocking)} is in the way")
    return results


def crop(shape: Shape, joint: Joint) -> list[Solid]:
    """The part of a shape around the screw. Finding out if a point is inside a shape is slow with many faces."""
    widest = max(joint.recess_diameter, 2 * joint.nut.nut.across_flats if joint.nut else 0.0)
    region = cylinder(
        widest + 4 * MIN_WALL,
        joint.recess_depth - OVERSHOOT,
        max(joint.tip_z, joint.nut.seat + joint.nut.nut.thickness if joint.nut else 0.0) + 2 * TIP_COVER,
    )
    shared = shape & (joint.at * region)
    return [] if shared is None else list(shared.solids())


def thin_walls(joint: Joint, parts: dict[str, list[Solid]]) -> Iterator[tuple[str, str, float]]:
    """The thinnest wall around the hole in each part, and around the nut, where it is below MIN_WALL."""
    start, end = joint.recess_depth, joint.tip_z
    trap = joint.nut
    hole_depths = depths(start, end)
    if trap:
        behind_nut = trap.seat + trap.nut.thickness + END_GAP if trap.slot else end
        hole_depths = [*depths(start, min(trap.seat, end)), *depths(behind_nut, end)]
    head_solids, tip_solids = parts[joint.head_part], parts[joint.tip_part]
    head_edges = dict.fromkeys(WALL_ANGLES, joint.hole_diameter / 2)
    tip_edges = dict.fromkeys(WALL_ANGLES, joint.tip_hole_diameter / 2)
    thinnest: dict[str, float] = {}
    for z in hole_depths:
        in_head = wall_at(head_solids, joint.at, head_edges, z) is not None
        # Where the parts meet on a slant or a step, each covers one side of the hole. Together they surround it.
        wall = wall_at([*head_solids, *tip_solids], joint.at, head_edges if in_head else tip_edges, z)
        if wall is not None:
            name = joint.head_part if in_head else joint.tip_part
            thinnest[name] = min(wall, thinnest.get(name, MIN_WALL))
    for name, wall in thinnest.items():
        if wall < MIN_WALL:
            yield name, "hole", wall

    if trap:
        half_width = joint.catalogue.fitted(trap.nut.across_flats, "nut_pocket") / 2
        edges = {
            angle + joint.slot_angle: half_width / math.cos(math.radians(angle % 60 - 30))
            for angle in WALL_ANGLES
            if trap.slot is None or SLOT_HALF_ANGLE < angle < 360 - SLOT_HALF_ANGLE
        }
        nut_depths = depths(trap.seat, trap.seat + trap.nut.thickness)
        walls = [wall_at(parts[joint.tip_part], joint.at, edges, z) or 0.0 for z in nut_depths]
        if min(walls) < MIN_WALL:
            yield joint.tip_part, "nut", min(walls)


def seat_thickness(solids: list[Solid], at: Location, radius: float, z: float, direction: Literal[1, -1]) -> float:
    """Plastic from z along the screw, up to MIN_SEAT, at the angle where it is thinnest."""
    steps = [PROBE_STEP * (index + 0.5) for index in range(round(MIN_SEAT / PROBE_STEP))]
    for step in steps:
        for angle in map(math.radians, WALL_ANGLES):
            if not is_inside(solids, at, radius * math.cos(angle), radius * math.sin(angle), z + direction * step):
                return step - PROBE_STEP / 2
    return MIN_SEAT


def grip_length(joint: Joint, solids: list[Solid]) -> float:
    """How far a wood screw's thread cuts into the tip part, measured back from its tip."""
    radius = joint.tip_hole_diameter / 2 + PROBE_STEP
    count = math.floor((joint.tip_z - joint.head_bottom_z) / PROBE_STEP)
    for index in range(count):
        z = joint.tip_z - (index + 0.5) * PROBE_STEP
        for angle in map(math.radians, WALL_ANGLES):
            if not is_inside(solids, joint.at, radius * math.cos(angle), radius * math.sin(angle), z):
                return index * PROBE_STEP
    return count * PROBE_STEP


def depths(start: float, end: float) -> list[float]:
    """The middle of every millimetre."""
    count = math.ceil(end - start)
    return [start + (index + 0.5) * (end - start) / count for index in range(count)]


def wall_at(solids: list[Solid], at: Location, edges: dict[float, float], z: float) -> float | None:
    """The thinnest wall outside `edges`, the radius of the opening at each angle. None if the part isn't there."""
    steps = [0.1 + WALL_STEP * index for index in range(math.ceil(MIN_WALL / WALL_STEP))]
    steps[-1] = min(steps[-1], MIN_WALL - 0.01)
    walls = []
    for angle, edge in edges.items():
        cosine, sine = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        outside = (step for step in steps if not is_inside(solids, at, (edge + step) * cosine, (edge + step) * sine, z))
        first_outside = next(outside, None)
        walls.append(MIN_WALL if first_outside is None else first_outside - WALL_STEP / 2)
    return min(walls) if any(wall > 0.0 for wall in walls) else None


def is_inside(solids: list[Solid], at: Location, x: float, y: float, z: float) -> bool:
    point = (at * Pos(x, y, z)).position
    return any(solid.is_inside(point) for solid in solids)


def shared_volume(first: Shape, second: Shape) -> float:
    shared = first & second
    return 0.0 if shared is None else sum(solid.volume for solid in shared.solids())
