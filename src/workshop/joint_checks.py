"""Checks that a screw joint can be assembled and holds."""

import math
from collections.abc import Iterator

from build123d import Location, Pos, Solid
from build123d.topology import Shape

from workshop.checks import CheckResult, Level
from workshop.joints import END_GAP, OVERSHOOT, Joint, cylinder
from workshop.model import Model

SCREWDRIVER_LENGTH = 50.0
TIP_COVER = 0.6  # Plastic that hides the tip, measured from the tip.
MIN_WALL = 2.5
WALL_STEP = 0.2
SEAT_PROBE = 0.1  # How far into the plastic under a head or nut the check looks.
WALL_ANGLES = [30.0 * index for index in range(12)]
SLOT_HALF_ANGLE = 70  # To each side of the slot, where a nut trap is open.
MAX_SHARED_VOLUME = 0.01  # In mm3, for rounding in the CAD kernel.


def check_joints(model: Model) -> list[CheckResult]:
    return [result for joint in model.joints for result in check_joint(joint, model)]


def check_joint(joint: Joint, model: Model) -> list[CheckResult]:
    parts = {part.name: [part.shape, *part.inlays.values()] for part in model.parts}
    near_screw = {
        name: [solid for shape in parts[name] for solid in crop(shape, joint)]
        for name in (joint.head_part, joint.tip_part)
    }
    other_hardware = [
        *model.hardware,
        *(item for other in model.joints if other.name != joint.name for item in other.hardware()),
    ]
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
                continue  # Its thread cuts into this part.
            report(f"the {kind} runs into {name}")
        for other in other_hardware:
            if shared_volume(item.shape, other.shape) > MAX_SHARED_VOLUME:
                report(f"the {kind} runs into the {other.name}")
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

    if not has_seat(near_screw[joint.head_part], joint, joint.head_seat_radius, joint.head_seat_z + SEAT_PROBE):
        report(f"the head has no plastic to rest on in {joint.head_part}")
    if joint.nut and not has_seat(
        near_screw[joint.tip_part], joint, joint.nut_seat_radius, joint.nut.seat - SEAT_PROBE
    ):
        report(f"the nut has no plastic to rest on in {joint.tip_part}")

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


def has_seat(solids: list[Solid], joint: Joint, radius: float, z: float) -> bool:
    """Whether there is plastic all round the screw at this radius and height."""
    return all(
        is_inside(solids, joint.at, radius * math.cos(angle), radius * math.sin(angle), z)
        for angle in map(math.radians, WALL_ANGLES)
    )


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
