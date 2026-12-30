"""Checks that a screw joint can be assembled and holds."""

import math
from collections.abc import Iterator

from build123d import Location, Pos, Solid
from build123d.topology import Shape

from workshop.check import CheckResult, Level
from workshop.joint import CUT_OVERSHOOT, END_GAP, Joint, cylinder
from workshop.model import Hardware, Model

SCREWDRIVER_LENGTH = 50.0
TIP_COVER = 0.6  # Plastic that hides the tip, measured from the tip.
MIN_WALL = 2.5
WALL_STEP = 0.2
SEAT_PROBE = 0.1  # How far into the plastic under a head or nut the check looks.
WALL_ANGLES = [30.0 * index for index in range(12)]
SLOT_HALF_ANGLE = 70  # To each side of the slot, where a nut trap is open.
MAX_SHARED_VOLUME = 0.01  # In mm3, for rounding in the CAD kernel.


def joint_results(model: Model) -> list[CheckResult]:
    """The problems of every screw joint of the model."""
    return [
        CheckResult("joint", joint.name, Level.PROBLEM, message)
        for joint in model.joints
        for message in joint_problems(joint, model)
    ]


def joint_problems(joint: Joint, model: Model) -> list[str]:
    """The messages about a joint that cannot be assembled or does not hold."""
    parts = {part.name: [part.shape, *part.inlays.values()] for part in model.parts}
    near_screw = {
        name: [solid for shape in parts[name] for solid in crop(shape, joint)]
        for name in (joint.head_part, joint.tip_part)
    }
    other_hardware = [
        *model.hardware,
        *(item for other in model.joints if other.name != joint.name for item in other.hardware()),
    ]
    return [
        *hardware_collisions(joint, parts, other_hardware),
        *pilot_hole_collisions(joint, parts),
        *nut_problems(joint, parts),
        *tip_problems(joint, near_screw),
        *wall_problems(joint, near_screw),
        *seat_problems(joint, near_screw),
        *screwdriver_problems(joint, parts),
    ]


def crop(shape: Shape, joint: Joint) -> list[Solid]:
    """The part of a shape round the screw. Finding out if a point is inside a shape is slow with many faces."""
    widest = max(joint.recess_diameter, 2 * joint.nut_trap.nut.across_flats if joint.nut_trap else 0.0)
    region = cylinder(
        widest + 4 * MIN_WALL,
        joint.recess_depth - CUT_OVERSHOOT,
        max(joint.tip_z, joint.nut_trap.seat + joint.nut_trap.nut.thickness if joint.nut_trap else 0.0) + 2 * TIP_COVER,
    )
    return intersection_solids(shape, joint.at * region)


def hardware_collisions(joint: Joint, parts: dict[str, list[Shape]], other_hardware: list[Hardware]) -> list[str]:
    """The messages about the joint's screw, washer and nut running into parts or other hardware."""
    messages = []
    for item in joint.hardware():
        kind = item.name.removeprefix(f"{joint.name} ")
        for name in parts_in_the_way(item.shape, parts):
            if kind == "screw" and joint.nut_trap is None and name == joint.tip_part:
                continue  # Its thread cuts into this part.
            messages.append(f"the {kind} runs into {name}. Move the joint or make room for the {kind} in {name}")
        for other in other_hardware:
            if shared_volume(item.shape, other.shape) > MAX_SHARED_VOLUME:
                messages.append(f"the {kind} runs into the {other.name}. Move the joint or the {other.name}")
    return messages


def pilot_hole_collisions(joint: Joint, parts: dict[str, list[Shape]]) -> list[str]:
    """The message about a screw without a nut that runs into the tip part outside its pilot hole."""
    if joint.nut_trap is None and joint.tip_part in parts_in_the_way(joint.screw_shape(joint.tip_hole_diameter), parts):
        return [
            f"the screw runs into {joint.tip_part} outside its pilot hole. "
            f"Move the joint or cut the pilot hole in {joint.tip_part} with tip_cut"
        ]
    return []


def nut_problems(joint: Joint, parts: dict[str, list[Shape]]) -> list[str]:
    """The messages about a nut that cannot be pushed in, or that the screw does not reach through."""
    if joint.nut_trap is None:
        return []
    messages = []
    nut = joint.nut_trap.nut
    # Longer than the slot by one nut, so that a slot with a closed end is found.
    length = joint.nut_trap.slot_length + nut.across_flats
    path = joint.at * joint.nut_path(joint.nut_trap, nut.across_flats, nut.thickness, length)
    if blocking := parts_in_the_way(path, parts):
        messages.append(
            f"the nut cannot be pushed in because {' and '.join(blocking)} is in the way. "
            "Change nut_trap.slot or nut_trap.seat, or move the joint"
        )
    missing = joint.nut_trap.seat + nut.thickness - joint.tip_z
    if missing > 1e-6:
        messages.append(
            f"the screw is {missing:.1f} mm too short to reach through its nut. "
            "Use a longer screw or a smaller nut_trap.seat"
        )
    return messages


def tip_problems(joint: Joint, near_screw: dict[str, list[Solid]]) -> list[str]:
    """The message about a tip that comes out of the tip part."""
    if not joint.tip_may_show and not is_inside(near_screw[joint.tip_part], joint.at, 0, 0, joint.tip_z + TIP_COVER):
        return [f"the tip comes out of {joint.tip_part}. Use a shorter screw or set tip_may_show"]
    return []


def wall_problems(joint: Joint, near_screw: dict[str, list[Solid]]) -> list[str]:
    """The messages about plastic that is too thin round the hole or the nut."""
    return [
        f"only {wall:.1f} mm of plastic is round the {place} in {name}. "
        f"Make {name} thicker there or move the joint, so that at least {MIN_WALL:g} mm remains"
        for name, place, wall in thin_walls(joint, near_screw)
    ]


def seat_problems(joint: Joint, near_screw: dict[str, list[Solid]]) -> list[str]:
    """The messages about a head or nut with no plastic to rest on."""
    messages = []
    if not has_seat(near_screw[joint.head_part], joint, joint.head_seat_radius, joint.head_seat_z + SEAT_PROBE):
        messages.append(
            f"the head has no plastic to rest on in {joint.head_part}. "
            f"Add plastic under the head in {joint.head_part} or move the joint"
        )
    if joint.nut_trap and not has_seat(
        near_screw[joint.tip_part], joint, joint.nut_seat_radius, joint.nut_trap.seat - SEAT_PROBE
    ):
        messages.append(
            f"the nut has no plastic to rest on in {joint.tip_part}. "
            f"Add plastic where the nut rests in {joint.tip_part} or change nut_trap.seat"
        )
    return messages


def screwdriver_problems(joint: Joint, parts: dict[str, list[Shape]]) -> list[str]:
    """The message about a head that a screwdriver cannot reach."""
    driver = joint.at * cylinder(joint.screw.head_diameter, joint.head_top_z - SCREWDRIVER_LENGTH, joint.head_top_z)
    if blocking := parts_in_the_way(driver, parts):
        return [
            f"the screwdriver cannot reach the head because {' and '.join(blocking)} is in the way. "
            "Move the joint or make room above the head"
        ]
    return []


def parts_in_the_way(shape: Shape, parts: dict[str, list[Shape]]) -> list[str]:
    """The names of the parts that the shape runs into."""
    return [
        name
        for name, shapes in parts.items()
        if sum(shared_volume(shape, other) for other in shapes) > MAX_SHARED_VOLUME
    ]


def thin_walls(joint: Joint, parts: dict[str, list[Solid]]) -> Iterator[tuple[str, str, float]]:
    """The thinnest wall round the hole in each part, and round the nut, where it is below MIN_WALL."""
    start, end = joint.recess_depth, joint.tip_z
    trap = joint.nut_trap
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
    """The thinnest wall outside `edges`, the radius of the opening at each angle. None if the part is not there."""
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
    """Whether the point at x, y and z from the location is inside one of the solids."""
    point = (at * Pos(x, y, z)).position
    return any(solid.is_inside(point) for solid in solids)


def shared_volume(first: Shape, second: Shape) -> float:
    """The volume in mm3 that the two shapes both fill."""
    return sum(solid.volume for solid in intersection_solids(first, second))


def intersection_solids(first: Shape, second: Shape) -> list[Solid]:
    """The solids that the two shapes both fill."""
    shared = first & second
    return [] if shared is None else list(shared.solids())
