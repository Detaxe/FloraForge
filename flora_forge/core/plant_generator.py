# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a plant from FloraForge settings.

The output is plain mesh data and foliage instances. Blender is not imported
here, so the same settings and seed rebuild the same coordinates outside
Blender and inside it.

The crown envelope decides where branches may end. It is sampled per branch,
not drawn as a sphere. Child branches grow from a point on the parent curve.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .crown_profiles import crown_interval, envelope_radius
from .foliage_mesh import NEEDLE_SHAPE
from .quality import resolve_quality
from .random_utils import (
    BRANCH_SALT,
    DETAIL_SALT,
    LEAF_SALT,
    TRUNK_SALT,
    FloraRandom,
    effective_seed,
)
from .settings_io import validate_settings
from .trunk_profile import trunk_offset, trunk_radius_displaced
from .tube_mesh import CenterSample, MeshData, build_tube, empty_mesh, join_meshes
from .vec import (
    Vec3,
    add,
    clamp,
    cross,
    dot,
    length,
    lerp,
    normalize,
    polyline_length,
    resample_polyline,
    rotate_around,
    scale,
    segment_distance,
    sub,
    tangents,
)

_MAX_LIMBS = 640
_FOCUS = {
    "ROUND": 0.50,
    "OVAL": 0.56,
    "CONICAL": 0.36,
    "COLUMNAR": 0.50,
    "SPREADING": 0.32,
    "IRREGULAR": 0.48,
    "WEEPING": 0.76,
}
# Signed bend added on top of the branch curvature. Negative droops.
_BEND = {
    "ROUND": 0.55,
    "OVAL": 0.42,
    "CONICAL": -0.62,
    "COLUMNAR": 0.10,
    "SPREADING": 0.20,
    "IRREGULAR": 0.36,
    "WEEPING": -1.25,
}


@dataclass
class Limb:
    """A trunk, branch, or root centerline."""

    samples: list[CenterSample]
    level: int
    kind: str
    parent: int
    length: float
    attachment_z: float
    tip_z: float
    tip_xy: float
    owner: int = 0
    phase: float = 0.0


@dataclass
class FoliageInstance:
    """One leaf or needle. The mesh itself is shared and transformed by these values."""

    position: Vec3
    rotation: Vec3
    scale: Vec3
    color: float
    shape: str


@dataclass
class PlantModel:
    """Everything the scene builder needs for one plant, in local space."""

    trunk: MeshData
    branches: MeshData
    roots: MeshData
    foliage: tuple[FoliageInstance, ...]
    leaf_shape: str
    bark_style: str
    foliage_material: str
    leaf_type: str
    instance_foliage: bool
    species: str
    stats: dict = field(default_factory=dict)


@dataclass
class _Segment:
    start: Vec3
    end: Vec3
    radius: float
    owner: int


class _SegmentIndex:
    """Uniform grid of limb segments used to shorten branches that would cross."""

    def __init__(self, cell: float = 0.7):
        self.cell = cell
        self._bins: dict[tuple[int, int, int], list[int]] = {}
        self._segments: list[_Segment] = []

    def add_limb(self, samples: list[CenterSample], owner: int) -> None:
        for first, second in zip(samples, samples[1:]):
            segment = _Segment(first.position, second.position, max(first.radius, second.radius), owner)
            index = len(self._segments)
            self._segments.append(segment)
            for key in self._cells(segment.start, segment.end, segment.radius):
                self._bins.setdefault(key, []).append(index)

    def hits(
        self,
        start: Vec3,
        end: Vec3,
        radius: float,
        *,
        ignore_owner: int | None,
    ) -> bool:
        seen: set[int] = set()
        for key in self._cells(start, end, radius):
            for index in self._bins.get(key, ()):
                if index in seen:
                    continue
                seen.add(index)
                other = self._segments[index]
                if ignore_owner is not None and other.owner == ignore_owner:
                    continue
                gap = segment_distance(start, end, other.start, other.end)
                if gap < (radius + other.radius) * 0.62:
                    return True
        return False

    def _cells(self, start: Vec3, end: Vec3, radius: float):
        keys = set()
        steps = max(1, int(length(sub(end, start)) / self.cell))
        reach = max(1, int(math.ceil(radius / self.cell)))
        for step in range(steps + 1):
            point = lerp(start, end, step / steps)
            center = tuple(math.floor(component / self.cell) for component in point)
            cx, cy, cz = center
            for dz in range(-reach, reach + 1):
                for dy in range(-reach, reach + 1):
                    for dx in range(-reach, reach + 1):
                        keys.add((cx + dx, cy + dy, cz + dz))
        return keys


def _knots(rng: FloraRandom, count: int, knot_count: int) -> list[float]:
    keys = [rng.uniform(-1.0, 1.0) for _ in range(max(2, knot_count))]
    if count <= 1:
        return [keys[0]]
    values = []
    span = len(keys) - 1
    for index in range(count):
        position = index / (count - 1) * span
        left = min(int(position), span - 1)
        fraction = position - left
        fraction = fraction * fraction * (3.0 - 2.0 * fraction)
        values.append(keys[left] * (1.0 - fraction) + keys[left + 1] * fraction)
    return values


def _sample_curve(keys: list[float], t: float) -> float:
    if not keys:
        return 0.0
    if len(keys) == 1:
        return keys[0]
    position = clamp(t, 0.0, 1.0) * (len(keys) - 1)
    left = min(int(position), len(keys) - 2)
    fraction = position - left
    fraction = fraction * fraction * (3.0 - 2.0 * fraction)
    return keys[left] * (1.0 - fraction) + keys[left + 1] * fraction


def _euler_from_axes(x_axis: Vec3, y_axis: Vec3, z_axis: Vec3) -> Vec3:
    """XYZ Euler of a rotation whose columns are the local axes."""
    sy = math.hypot(x_axis[0], x_axis[1])
    if sy > 1.0e-6:
        euler_x = math.atan2(y_axis[2], z_axis[2])
        euler_y = math.atan2(-x_axis[2], sy)
        euler_z = math.atan2(x_axis[1], x_axis[0])
    else:
        euler_x = math.atan2(-z_axis[1], y_axis[1])
        euler_y = math.atan2(-x_axis[2], sy)
        euler_z = 0.0
    return (euler_x, euler_y, euler_z)


def _axes(forward: Vec3, up_hint: Vec3) -> tuple[Vec3, Vec3, Vec3]:
    y_axis = normalize(forward)
    z_axis = sub(up_hint, scale(y_axis, dot(up_hint, y_axis)))
    if length(z_axis) < 1.0e-6:
        z_axis = cross(y_axis, (1.0, 0.0, 0.0))
        if length(z_axis) < 1.0e-6:
            z_axis = cross(y_axis, (0.0, 1.0, 0.0))
    z_axis = normalize(z_axis)
    x_axis = normalize(cross(y_axis, z_axis))
    z_axis = cross(x_axis, y_axis)
    return x_axis, y_axis, z_axis


def _window(shape: str, density: float) -> tuple[float, float]:
    span = 0.30 + 0.68 * density
    focus = _FOCUS.get(shape, 0.5)
    start = clamp(focus - span * 0.5, 0.0, max(0.0, 1.0 - span))
    return start, span


def _horizontal(azimuth: float) -> Vec3:
    return (math.cos(azimuth), math.sin(azimuth), 0.0)


def _sample_limb(samples: list[CenterSample], z: float) -> CenterSample:
    if z <= samples[0].position[2]:
        return samples[0]
    if z >= samples[-1].position[2]:
        return samples[-1]
    for current, nxt in zip(samples, samples[1:]):
        z0 = current.position[2]
        z1 = nxt.position[2]
        if z0 <= z <= z1 or z1 < z0 and z1 <= z <= z0:
            span = z1 - z0
            fraction = 0.0 if abs(span) < 1.0e-8 else (z - z0) / span
            return CenterSample(
                lerp(current.position, nxt.position, fraction),
                current.radius + (nxt.radius - current.radius) * fraction,
                normalize(lerp(current.tangent, nxt.tangent, fraction)),
            )
    return samples[-1]


def _at_fraction(samples: list[CenterSample], fraction: float) -> CenterSample:
    if len(samples) == 1:
        return samples[0]
    scaled = clamp(fraction, 0.0, 1.0) * (len(samples) - 1)
    index = min(int(scaled), len(samples) - 2)
    local = scaled - index
    current = samples[index]
    nxt = samples[index + 1]
    return CenterSample(
        lerp(current.position, nxt.position, local),
        current.radius + (nxt.radius - current.radius) * local,
        normalize(lerp(current.tangent, nxt.tangent, local)),
    )


def _radius_along(base: float, taper: float, fraction: float, *, collar: bool) -> float:
    tip = base * (0.40 + (0.08 - 0.40) * taper)
    exponent = 0.55 + taper * 1.25
    radius = base + (tip - base) * (clamp(fraction, 0.0, 1.0) ** exponent)
    if collar and fraction < 0.24:
        fade = 1.0 - fraction / 0.24
        radius *= 1.0 + 0.62 * fade * fade
    return max(radius, 0.0035)


def _grow_curve(
    origin: Vec3,
    direction: Vec3,
    path_length: float,
    bend: float,
    irregularity: float,
    rng: FloraRandom,
    steps: int = 7,
) -> list[Vec3]:
    heading = normalize(direction)
    position = origin
    points = [position]
    step = path_length / steps
    for index in range(steps):
        fraction = (index + 1) / steps
        pull = bend * (0.22 + 0.78 * fraction)
        # Negative bend is a droop. It needs a stronger pull than an upward curl
        # or conifer whorls stay ruler-straight.
        gain = 1.25 if bend < 0.0 else 0.62
        heading = normalize(add(heading, (0.0, 0.0, pull * gain)))
        wobble = rng.uniform(-1.0, 1.0)
        side = normalize(cross(heading, (0.0, 0.0, 1.0)), (1.0, 0.0, 0.0))
        heading = normalize(add(heading, scale(side, wobble * irregularity * 0.16)))
        position = add(position, scale(heading, step))
        points.append(position)
    return points


def _scale_from(origin: Vec3, points: list[Vec3], factor: float) -> list[Vec3]:
    return [add(origin, scale(sub(point, origin), factor)) for point in points]


def _limit_height(origin: Vec3, points: list[Vec3], ceiling: float) -> list[Vec3]:
    """Shorten a curve that would grow past the top of the crown."""
    if points[-1][2] <= ceiling:
        return points
    low = 0.2
    high = 1.0
    fitted = points
    for _ in range(6):
        factor = (low + high) * 0.5
        fitted = _scale_from(origin, points, factor)
        if fitted[-1][2] > ceiling:
            high = factor
        else:
            low = factor
    return fitted


def _keep_above(origin: Vec3, points: list[Vec3], floor: float) -> list[Vec3]:
    lowest = min(point[2] for point in points)
    if lowest >= floor:
        return points
    drop = floor - lowest
    # Shorten toward the origin until the lowest point clears the floor.
    factor = 1.0
    scaled = points
    for _ in range(4):
        if min(point[2] for point in scaled) >= floor:
            break
        factor *= 0.72
        scaled = _scale_from(origin, points, factor)
    if min(point[2] for point in scaled) < floor:
        scaled = [(point[0], point[1], max(point[2], floor)) for point in scaled]
        scaled[0] = origin
    del drop
    return scaled


def _limb_from_points(
    points: list[Vec3],
    base_radius: float,
    taper: float,
    *,
    level: int,
    kind: str,
    parent: int,
    collar: bool,
    stations: int,
) -> Limb | None:
    if len(points) < 2 or polyline_length(points) < 1.0e-4:
        return None
    sampled = resample_polyline(points, max(2, stations))
    # Drop stations that landed on top of each other after a lift.
    compact = [sampled[0]]
    for point in sampled[1:]:
        if length(sub(point, compact[-1])) >= 1.0e-5:
            compact.append(point)
    if len(compact) < 2:
        return None
    directions = tangents(compact)
    samples = []
    last = len(compact) - 1
    for index, point in enumerate(compact):
        fraction = index / last
        samples.append(
            CenterSample(
                point,
                _radius_along(base_radius, taper, fraction, collar=collar),
                directions[index],
            )
        )
    tip = compact[-1]
    return Limb(
        samples=samples,
        level=level,
        kind=kind,
        parent=parent,
        length=polyline_length(compact),
        attachment_z=compact[0][2],
        tip_z=tip[2],
        tip_xy=math.hypot(tip[0], tip[1]),
    )


def _conflicts(
    index: _SegmentIndex,
    points: list[Vec3],
    base_radius: float,
    taper: float,
    parent_radius: float,
) -> bool:
    if len(points) < 2:
        return False
    walked = 0.0
    total = max(polyline_length(points), 1.0e-6)
    for start, end in zip(points, points[1:]):
        segment_length = length(sub(end, start))
        mid = walked + segment_length * 0.5
        # Sibling branches share the joint. Their first stretch crosses inside
        # the parent and must not count as an intersection.
        if mid < max(parent_radius * 4.0, 0.12):
            walked += segment_length
            continue
        fraction = mid / total
        radius = _radius_along(base_radius, taper, fraction, collar=False)
        if index.hits(start, end, radius, ignore_owner=None):
            return True
        walked += segment_length
    return False


def _station_count(path_length: float, radius: float, spacing_scale: float, *, preview: bool) -> int:
    step = max(radius * 1.45, 0.055) * spacing_scale
    cap = 9 if preview else 15
    count = int(path_length / max(step, 0.02)) + 1
    return int(clamp(count, 4, cap))


def _trunk_station_count(height: float, radius: float, spacing_scale: float, *, preview: bool) -> int:
    step = max(radius * 0.9, height / (22 if preview else 40)) * spacing_scale
    cap = 24 if preview else 56
    count = int(height / max(step, 0.04)) + 1
    return int(clamp(count, 8, cap))


def _build_trunk(
    structure: dict,
    spacing_scale: float,
    preview: bool,
    trunk_rng: FloraRandom,
    bark_rng: FloraRandom,
) -> Limb:
    height = float(structure["height"])
    count = _trunk_station_count(height, float(structure["base_radius"]), spacing_scale, preview=preview)
    lean_azimuth = trunk_rng.uniform(0.0, math.tau)
    lean_direction = _horizontal(lean_azimuth)
    wobble_x = _knots(trunk_rng, count, 5)
    wobble_y = _knots(trunk_rng, count, 5)
    low_noise = _knots(trunk_rng, count, 5)
    phase = bark_rng.uniform(0.0, math.tau)
    high_noise = _knots(bark_rng, count, 6)
    positions: list[Vec3] = []
    radii: list[float] = []
    for index in range(count):
        t = index / (count - 1)
        offset_x, offset_y = trunk_offset(
            t,
            height,
            float(structure["curvature"]),
            float(structure["lean_angle"]),
            lean_direction[0],
            lean_direction[1],
        )
        wobble = float(structure["irregularity"]) * height * 0.03
        position = (
            offset_x + wobble_x[index] * wobble,
            offset_y + wobble_y[index] * wobble,
            height * t,
        )
        radius = trunk_radius_displaced(
            t,
            float(structure["base_radius"]),
            float(structure["top_radius"]),
            float(structure["taper"]),
            float(structure["base_flare"]),
            float(structure["irregularity"]),
            float(structure["surface_detail"]),
            low_noise[index],
            high_noise[index],
        )
        positions.append(position)
        radii.append(radius)
    directions = tangents(positions)
    samples = [
        CenterSample(position, radius, direction)
        for position, radius, direction in zip(positions, radii, directions)
    ]
    tip = positions[-1]
    limb = Limb(
        samples=samples,
        level=0,
        kind="trunk",
        parent=-1,
        length=polyline_length(positions),
        attachment_z=0.0,
        tip_z=tip[2],
        tip_xy=math.hypot(tip[0], tip[1]),
    )
    limb.phase = phase
    return limb


def _primary_slots(
    count: int,
    distribution: str,
    rng: FloraRandom,
    start: float,
    span: float,
) -> list[tuple[float, float]]:
    def place(local: float) -> float:
        return clamp(start + span * local, 0.0, 1.0)

    slots: list[tuple[float, float]] = []
    if count <= 0:
        return slots
    if distribution == "WHORLED":
        per = 4 if count >= 8 else max(2, count)
        stations = max(1, math.ceil(count / per))
        base = count // stations
        extra = count % stations
        spin = rng.uniform(0.0, math.tau)
        for station in range(stations):
            here = base + (1 if station < extra else 0)
            local = (station + 0.5) / stations
            azimuth = spin + station * 2.399963
            for step in range(here):
                jitter = rng.uniform(-0.09, 0.09)
                slots.append((place(local), azimuth + math.tau * step / here + jitter))
        return slots
    if distribution == "OPPOSITE":
        pairs = max(1, math.ceil(count / 2))
        spin = rng.uniform(0.0, math.pi)
        for index in range(pairs):
            local = (index + 0.5) / pairs
            azimuth = spin + index * 1.2
            slots.append((place(local), azimuth))
            if len(slots) < count:
                slots.append((place(local), azimuth + math.pi))
        return slots[:count]
    if distribution == "ALTERNATE":
        spin = rng.uniform(0.0, math.tau)
        for index in range(count):
            local = (index + 0.5) / count
            azimuth = spin + index * (math.pi + 0.42)
            slots.append((place(local), azimuth))
        return slots
    spin = rng.uniform(0.0, math.tau)
    for index in range(count):
        local = clamp((index + rng.uniform(0.2, 0.8)) / count, 0.0, 1.0)
        azimuth = spin + index * 2.399963 + rng.uniform(-0.4, 0.4)
        slots.append((place(local), azimuth))
    return slots


def _child_slots(count: int, distribution: str, rng: FloraRandom) -> list[tuple[float, float]]:
    slots: list[tuple[float, float]] = []
    if count <= 0:
        return slots
    if distribution == "WHORLED":
        per = 3 if count >= 6 else 2
        stations = max(1, math.ceil(count / per))
        spin = rng.uniform(0.0, math.tau)
        made = 0
        for station in range(stations):
            here = per if made + per <= count else count - made
            if here <= 0:
                break
            fraction = 0.30 + 0.55 * (station + 0.5) / stations
            for step in range(here):
                slots.append((fraction, spin + station * 2.399963 + math.tau * step / here))
            made += here
        return slots
    if distribution == "OPPOSITE":
        pairs = count // 2
        spin = rng.uniform(0.0, math.pi)
        pair_count = max(pairs, 1)
        for index in range(pairs):
            fraction = 0.28 + 0.58 * (index + 0.5) / pair_count
            azimuth = spin + index * 1.25
            slots.append((fraction, azimuth))
            slots.append((fraction, azimuth + math.pi))
        if count % 2 == 1:
            slots.append((0.72, spin + 0.8))
        return slots
    if distribution == "ALTERNATE":
        spin = rng.uniform(0.0, math.tau)
        for index in range(count):
            fraction = 0.22 + 0.68 * (index + 0.5) / count
            jitter = rng.uniform(-0.22, 0.22)
            slots.append((fraction, spin + index * math.pi + jitter))
        return slots
    spin = rng.uniform(0.0, math.tau)
    for index in range(count):
        fraction = rng.uniform(0.22, 0.9)
        jitter = rng.uniform(-0.35, 0.35)
        slots.append((fraction, spin + index * 2.399963 + jitter))
    return slots


def _child_budget(parent_level: int, density: float, path_length: float, rng: FloraRandom) -> int:
    if path_length < 0.12:
        return 0
    if parent_level <= 1:
        raw = 1.0 + density * 3.3
        cap = 4
    elif parent_level == 2:
        raw = 0.55 + density * 2.3
        cap = 3
    else:
        raw = density * 1.55
        cap = 2
    whole = int(raw)
    if rng.random() < raw - whole:
        whole += 1
    return min(cap, whole)


def _direction_from_parent(parent_tangent: Vec3, away: Vec3, angle: float, roll: float) -> Vec3:
    tangent = normalize(parent_tangent)
    outward = sub(away, scale(tangent, dot(away, tangent)))
    if length(outward) < 1.0e-5:
        outward = cross(tangent, (0.0, 0.0, 1.0))
        if length(outward) < 1.0e-5:
            outward = cross(tangent, (1.0, 0.0, 0.0))
    outward = rotate_around(normalize(outward), tangent, roll)
    direction = normalize(add(scale(tangent, math.cos(angle)), scale(outward, math.sin(angle))))
    away_unit = normalize(away, outward)
    inward = dot(direction, away_unit)
    if inward < -0.05:
        direction = normalize(sub(direction, scale(away_unit, 2.0 * inward)))
    return direction


def _build_branches(
    trunk: Limb,
    structure: dict,
    branches: dict,
    levels: int,
    spacing_scale: float,
    preview: bool,
    branch_rng: FloraRandom,
    crown_sample,
) -> list[Limb]:
    count = int(branches["count"])
    if count <= 0 or levels <= 0:
        return []
    shape = str(structure["crown_shape"])
    height = float(structure["height"])
    crown_bottom, crown_top = crown_interval(height, float(structure["crown_height"]))
    crown_span = max(crown_top - crown_bottom, 1.0e-4)
    half_width = float(structure["crown_width"]) * 0.5
    asymmetry = float(structure["asymmetry"])
    start, span = _window(shape, float(branches["density"]))
    slots = _primary_slots(count, str(branches["distribution"]), branch_rng, start, span)
    index = _SegmentIndex()
    index.add_limb(trunk.samples, 0)
    limbs: list[Limb] = []
    bend_scale = _BEND.get(shape, 0.3) * float(branches["curvature"])
    silhouette = shape in {"CONICAL", "COLUMNAR", "WEEPING"}

    def envelope_at(z: float, azimuth: float) -> float:
        t = clamp((z - crown_bottom) / crown_span, 0.0, 1.0)
        sample = crown_sample(t)
        radius = envelope_radius(shape, t, half_width, asymmetry, sample)
        if asymmetry > 0.0:
            # A fixed direction is folded into the sample by the caller via crown_sample's phase.
            del azimuth
        return radius

    def trunk_xy(z: float) -> Vec3:
        sample = _sample_limb(trunk.samples, z)
        return (sample.position[0], sample.position[1], 0.0)

    def accept(points, base_radius, taper, level, parent, parent_radius, collar) -> Limb | None:
        stations = _station_count(polyline_length(points), base_radius, spacing_scale, preview=preview)
        limb = _limb_from_points(
            points,
            base_radius,
            taper,
            level=level,
            kind="branch",
            parent=parent,
            collar=collar,
            stations=stations,
        )
        if limb is None:
            return None
        owner = len(limbs) + 1
        limb.owner = owner
        index.add_limb(limb.samples, owner)
        limbs.append(limb)
        return limb

    def place(
        origin: Vec3,
        direction: Vec3,
        path: float,
        base_radius: float,
        parent_radius: float,
        parent: int,
        level: int,
        *,
        fit_envelope: bool,
        reach_jitter: float,
        azimuth: float,
    ) -> Limb | None:
        if len(limbs) >= _MAX_LIMBS or path < 0.05:
            return None
        curve = _grow_curve(
            origin,
            direction,
            path,
            bend_scale,
            float(structure["irregularity"]) * 0.65,
            branch_rng,
        )
        if fit_envelope:
            factor = 1.0
            fitted = curve
            for _ in range(3):
                fitted = _scale_from(origin, curve, factor)
                tip = fitted[-1]
                desired = max(0.08, envelope_at(tip[2], azimuth) * reach_jitter)
                axis = trunk_xy(tip[2])
                horiz = math.hypot(tip[0] - axis[0], tip[1] - axis[1])
                if horiz < 1.0e-3:
                    break
                factor *= desired / horiz
            length_now = polyline_length(fitted)
            limit = max(float(structure["crown_width"]) * 0.95, 0.3)
            if length_now > limit:
                fitted = _scale_from(origin, fitted, limit / length_now)
            fitted = _limit_height(origin, fitted, crown_top + height * 0.02)
            fitted = _keep_above(origin, fitted, 0.02)
        else:
            fitted = _keep_above(origin, curve, 0.02)
            tip = fitted[-1]
            desired = envelope_at(tip[2], azimuth) * 1.08
            axis = trunk_xy(tip[2])
            horiz = math.hypot(tip[0] - axis[0], tip[1] - axis[1])
            if horiz > desired and horiz > 1.0e-3:
                fitted = _scale_from(origin, fitted, desired / horiz)
                fitted = _keep_above(origin, fitted, 0.02)
        taper = float(branches["taper"])
        if _conflicts(index, fitted, base_radius, taper, parent_radius):
            shortened = _scale_from(origin, fitted, 0.78)
            if _conflicts(index, shortened, base_radius, taper, parent_radius):
                shortened = _scale_from(origin, fitted, 0.58)
            if polyline_length(shortened) < 0.05:
                return None
            fitted = shortened
        return accept(fitted, base_radius, taper, level, parent, parent_radius, True)

    primaries: list[Limb] = []
    for slot_index, (crown_t, azimuth) in enumerate(slots):
        z = crown_bottom + crown_span * crown_t
        anchor = _sample_limb(trunk.samples, z)
        away = _horizontal(azimuth)
        angle = float(branches["angle"]) + branch_rng.uniform(-0.08, 0.08) * float(branches["angle"])
        angle = clamp(angle, 0.05, math.radians(150.0))
        direction = _direction_from_parent(anchor.tangent, away, angle, 0.0)
        origin = sub(anchor.position, scale(direction, anchor.radius * 1.15))
        if silhouette or slot_index % 3 == 0:
            jitter = branch_rng.uniform(0.88, 1.05)
        else:
            jitter = branch_rng.uniform(0.5, 0.86)
        env = envelope_at(z, azimuth)
        reach = max(0.12, env * jitter - anchor.radius)
        path = reach / max(0.22, math.sin(angle))
        path = clamp(path, 0.12, max(float(structure["crown_width"]), 0.4))
        # Asymmetry lengthens the preferred side and shortens the other.
        preferred = getattr(crown_sample, "preferred", 0.0)
        align = math.cos(azimuth - preferred)
        gain = 0.5 if shape == "IRREGULAR" else 0.22
        path *= clamp(1.0 + asymmetry * gain * align, 0.45, 1.45)
        base_radius = anchor.radius * float(branches["thickness"]) * branch_rng.uniform(0.84, 1.1)
        base_radius = clamp(base_radius, 0.006, anchor.radius * 0.92)
        limb = place(
            origin,
            direction,
            path,
            base_radius,
            anchor.radius,
            0,
            1,
            fit_envelope=True,
            reach_jitter=jitter,
            azimuth=azimuth,
        )
        if limb is not None:
            primaries.append(limb)

    frontier = primaries
    for level in range(2, levels + 1):
        nxt: list[Limb] = []
        for parent in frontier:
            if len(limbs) >= _MAX_LIMBS:
                break
            children = _child_budget(parent.level, float(branches["density"]), parent.length, branch_rng)
            for fraction, roll in _child_slots(children, str(branches["distribution"]), branch_rng):
                if len(limbs) >= _MAX_LIMBS:
                    break
                anchor = _at_fraction(parent.samples, fraction)
                axis = trunk_xy(anchor.position[2])
                away = sub((anchor.position[0], anchor.position[1], 0.0), axis)
                if length(away) < 1.0e-4:
                    away = (anchor.tangent[0], anchor.tangent[1], 0.0)
                angle = float(branches["angle"]) * branch_rng.uniform(0.82, 1.12)
                angle = clamp(angle, 0.08, math.radians(140.0))
                direction = _direction_from_parent(anchor.tangent, away, angle, roll)
                origin = sub(anchor.position, scale(direction, anchor.radius * 1.2))
                path = parent.length * float(branches["length"]) * branch_rng.uniform(0.7, 1.06)
                path = clamp(path, 0.05, parent.length * 1.15)
                base_radius = anchor.radius * float(branches["thickness"]) * branch_rng.uniform(0.86, 1.08)
                base_radius = clamp(base_radius, 0.0035, max(anchor.radius * 0.95, 0.004))
                azimuth = math.atan2(away[1], away[0]) if length(away) > 1.0e-5 else 0.0
                limb = place(
                    origin,
                    direction,
                    path,
                    base_radius,
                    anchor.radius,
                    parent.owner,
                    level,
                    fit_envelope=False,
                    reach_jitter=1.0,
                    azimuth=azimuth,
                )
                if limb is not None:
                    nxt.append(limb)
        frontier = nxt
        if not frontier:
            break
    return limbs


def _build_roots(
    trunk: Limb,
    roots: dict,
    spacing_scale: float,
    preview: bool,
    rng: FloraRandom,
) -> list[Limb]:
    if not roots["enabled"]:
        return []
    count = int(roots["count"])
    root_type = str(roots["root_type"])
    spread = float(roots["spread"])
    spin = rng.uniform(0.0, math.tau)
    made: list[Limb] = []
    base = trunk.samples[0]
    for index in range(count):
        if root_type == "IRREGULAR":
            azimuth = rng.uniform(0.0, math.tau)
        else:
            azimuth = spin + math.tau * index / count
            if root_type != "RADIAL":
                azimuth += rng.uniform(-0.16, 0.16)
        if root_type == "DEEP":
            drop = (1.0 - spread) * math.radians(78.0) + spread * math.radians(30.0)
        elif root_type == "SURFACE":
            drop = (1.0 - spread) * math.radians(26.0) + spread * math.radians(3.0)
        elif root_type == "RADIAL":
            drop = (1.0 - spread) * math.radians(42.0) + spread * math.radians(12.0)
        else:
            drop = (1.0 - spread) * math.radians(58.0) + spread * math.radians(10.0)
        horizontal = _horizontal(azimuth)
        direction = normalize(
            (horizontal[0] * math.cos(drop), horizontal[1] * math.cos(drop), -math.sin(drop))
        )
        origin = add(base.position, scale(horizontal, base.radius * 0.35))
        origin = sub(origin, scale(direction, base.radius * 0.45))
        origin = (origin[0], origin[1], max(origin[2], 0.0))
        path = float(roots["length"]) * rng.uniform(0.78, 1.18)
        if root_type == "IRREGULAR":
            path *= 0.55 + 0.7 * rng.random()
        bend = float(roots["curvature"])
        if root_type == "SURFACE":
            signed = bend * 0.9
        elif root_type == "DEEP":
            signed = -bend * 0.45
        else:
            signed = bend * 0.15
        points = _grow_curve(
            origin,
            direction,
            path,
            signed,
            float(roots["irregularity"]),
            rng,
            steps=6,
        )
        if root_type == "SURFACE":
            points = [(point[0], point[1], max(point[2], -0.02)) for point in points]
            points[0] = origin
        elif root_type != "DEEP":
            points = _keep_above(origin, points, -0.08)
        base_radius = float(roots["thickness"]) * rng.uniform(0.85, 1.12)
        limb = _limb_from_points(
            points,
            base_radius,
            0.72,
            level=1,
            kind="root",
            parent=0,
            collar=True,
            stations=_station_count(path, base_radius, spacing_scale, preview=preview),
        )
        if limb is not None:
            made.append(limb)
            if path > 0.65 and float(roots["irregularity"]) > 0.18 and len(made) < _MAX_LIMBS:
                anchor = _at_fraction(limb.samples, 0.48)
                fork_away = rotate_around(direction, (0.0, 0.0, 1.0), rng.uniform(0.5, 1.1))
                fork_origin = anchor.position
                fork_points = _grow_curve(
                    fork_origin,
                    fork_away,
                    path * 0.48,
                    signed * 0.5,
                    float(roots["irregularity"]),
                    rng,
                    steps=4,
                )
                if root_type == "SURFACE":
                    fork_points = [(point[0], point[1], max(point[2], -0.02)) for point in fork_points]
                    fork_points[0] = fork_origin
                fork = _limb_from_points(
                    fork_points,
                    anchor.radius * 0.62,
                    0.7,
                    level=2,
                    kind="root",
                    parent=1,
                    collar=True,
                    stations=_station_count(path * 0.48, anchor.radius, spacing_scale, preview=preview),
                )
                if fork is not None:
                    made.append(fork)
    return made


def _scatter_foliage(
    trunk: Limb,
    limbs: list[Limb],
    foliage: dict,
    plan_budget: int,
    rng: FloraRandom,
) -> tuple[FoliageInstance, ...]:
    if foliage["leaf_type"] == "NONE" or plan_budget <= 0 or float(foliage["density"]) <= 0.0:
        return ()
    shape = NEEDLE_SHAPE if foliage["leaf_type"] == "NEEDLE" else str(foliage["leaf_shape"])
    carriers = [limb for limb in limbs if limb.kind == "branch" and limb.length > 0.05]
    if not carriers:
        carriers = [trunk]
    weights = [limb.length * (1.22 ** max(limb.level, 1)) for limb in carriers]
    total = sum(weights) or 1.0
    shares = [int(plan_budget * weight / total) for weight in weights]
    leftover = plan_budget - sum(shares)
    order = sorted(range(len(carriers)), key=lambda item: weights[item], reverse=True)
    for item in order:
        if leftover <= 0:
            break
        shares[item] += 1
        leftover -= 1
    instances: list[FoliageInstance] = []
    grouping = str(foliage["needle_grouping"])
    per_cluster = int(foliage["needles_per_cluster"]) if shape == NEEDLE_SHAPE and grouping == "CLUSTER" else 1
    variation = float(foliage["variation"])
    color_variation = float(foliage["color_variation"])
    distribution = str(foliage["distribution"])
    clustering = float(foliage["clustering"])
    orientation = str(foliage["orientation"])
    leaf_size = float(foliage["leaf_size"])

    def orient(tangent: Vec3, outward: Vec3, roll: float) -> Vec3:
        if orientation == "WORLD_UP":
            forward = (0.0, 0.0, 1.0)
            up = outward
        elif orientation == "FOLLOW_BRANCH":
            forward = tangent
            up = (0.0, 0.0, 1.0)
        elif orientation == "DROOP":
            forward = normalize(add(scale(tangent, 0.3), (0.0, 0.0, -1.0)))
            up = outward
        else:
            forward = normalize(
                (rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-0.2, 1.0))
            )
            up = (0.0, 0.0, 1.0)
        if orientation != "RANDOM":
            noise = 0.15 + variation * 0.7
            forward = normalize(
                add(
                    forward,
                    (
                        rng.uniform(-noise, noise),
                        rng.uniform(-noise, noise),
                        rng.uniform(-noise, noise),
                    ),
                )
            )
        forward = rotate_around(forward, tangent, roll)
        x_axis, y_axis, z_axis = _axes(forward, up)
        return _euler_from_axes(x_axis, y_axis, z_axis)

    for limb, share in zip(carriers, shares):
        remaining = share
        while remaining > 0 and len(instances) < plan_budget:
            group = 1
            if distribution == "CLUSTERED":
                group = min(remaining, max(2, int(2 + clustering * 4)))
                center = rng.uniform(0.4, 0.96)
            elif distribution == "TIPS":
                center = rng.uniform(0.68, 0.98)
            else:
                center = rng.uniform(0.15, 0.96)
            spread = (1.0 - clustering) * 0.16 + 0.015
            placed = 0
            while placed < group and remaining > 0 and len(instances) < plan_budget:
                bundle = min(per_cluster, remaining, plan_budget - len(instances))
                fraction = clamp(center + rng.uniform(-spread, spread), 0.08, 0.99)
                anchor = _at_fraction(limb.samples, fraction)
                side = normalize(cross(anchor.tangent, (0.0, 0.0, 1.0)), (1.0, 0.0, 0.0))
                lift = normalize(cross(side, anchor.tangent))
                for needle in range(bundle):
                    if per_cluster <= 1:
                        roll = rng.uniform(-0.4, 0.4) * (0.25 + variation)
                    else:
                        span = 0.42
                        roll = (needle - (bundle - 1) / 2.0) * (span / max(bundle - 1, 1))
                        roll += rng.uniform(-0.05, 0.05)
                    rotation = orient(anchor.tangent, side, roll)
                    spin = rng.uniform(-math.pi, math.pi)
                    radial = normalize(
                        add(scale(side, math.cos(spin)), scale(lift, math.sin(spin))),
                        side,
                    )
                    puff = leaf_size * (2.4 if shape == NEEDLE_SHAPE else 1.7)
                    offset = scale(radial, anchor.radius * 0.8 + puff)
                    jitter = scale(
                        (
                            rng.uniform(-1.0, 1.0),
                            rng.uniform(-1.0, 1.0),
                            rng.uniform(-1.0, 1.0),
                        ),
                        anchor.radius * (0.15 + variation * 0.35),
                    )
                    size = leaf_size * (1.0 + variation * rng.uniform(-0.4, 0.4))
                    width = 1.0 + variation * rng.uniform(-0.2, 0.2)
                    color = clamp(0.5 + (rng.random() - 0.5) * 2.0 * color_variation, 0.0, 1.0)
                    instances.append(
                        FoliageInstance(
                            position=add(anchor.position, add(offset, jitter)),
                            rotation=rotation,
                            scale=(size * width, size, size),
                            color=color,
                            shape=shape,
                        )
                    )
                    remaining -= 1
                    placed += 1
    return tuple(instances)


def _mesh_for(limbs: list[Limb], radial: int, lobe: float, detail: float, twist: float) -> MeshData:
    parts: list[MeshData] = []
    for limb in limbs:
        phase = limb.phase
        parts.append(
            build_tube(
                limb.samples,
                radial,
                lobe=lobe,
                detail=detail,
                phase=phase,
                twist=twist,
            )
        )
    return join_meshes(parts) if parts else empty_mesh()


class _CrownNoise:
    def __init__(self, keys: list[float], preferred: float):
        self.keys = keys
        self.preferred = preferred

    def __call__(self, t: float) -> float:
        return _sample_curve(self.keys, t)


def generate_plant(settings: dict) -> PlantModel:
    """Validate ``settings`` and return one plant in local space.

    ``settings`` is the dictionary stored on a scene and in a preset file.
    """
    normalized = validate_settings(settings)
    structure = normalized["structure"]
    branch_settings = normalized["branches"]
    foliage = normalized["foliage"]
    roots = normalized["roots"]
    quality = normalized["quality"]
    seeds = normalized["seeds"]
    plan = resolve_quality(
        str(quality["mode"]),
        int(quality["geometry_detail"]),
        int(branch_settings["levels"]),
        bool(quality["leaf_optimization"]),
    )
    use_subsystem = bool(seeds["use_subsystem_seeds"])
    trunk_rng = FloraRandom(
        effective_seed(
            global_seed=int(seeds["global_seed"]),
            subsystem_seed=int(seeds["trunk_seed"]),
            salt=TRUNK_SALT,
            use_subsystem=use_subsystem,
        )
    )
    branch_rng = FloraRandom(
        effective_seed(
            global_seed=int(seeds["global_seed"]),
            subsystem_seed=int(seeds["branch_seed"]),
            salt=BRANCH_SALT,
            use_subsystem=use_subsystem,
        )
    )
    leaf_rng = FloraRandom(
        effective_seed(
            global_seed=int(seeds["global_seed"]),
            subsystem_seed=int(seeds["leaf_seed"]),
            salt=LEAF_SALT,
            use_subsystem=use_subsystem,
        )
    )
    detail_rng = FloraRandom(
        effective_seed(
            global_seed=int(seeds["global_seed"]),
            subsystem_seed=int(seeds["detail_seed"]),
            salt=DETAIL_SALT,
            use_subsystem=use_subsystem,
        )
    )
    bark_rng = detail_rng.fork("floraforge.bark.v1")
    crown_rng = detail_rng.fork("floraforge.crown.v1")
    preview = plan.mode == "PREVIEW"
    trunk = _build_trunk(structure, plan.ring_spacing_scale, preview, trunk_rng, bark_rng)
    preferred = crown_rng.uniform(0.0, math.tau)
    keys = [crown_rng.uniform(-1.0, 1.0) for _ in range(6)]
    crown_noise = _CrownNoise(keys, preferred)

    branch_limbs = _build_branches(
        trunk,
        structure,
        branch_settings,
        plan.branch_levels,
        plan.ring_spacing_scale,
        preview,
        branch_rng,
        crown_noise,
    )
    root_rng = bark_rng.fork("floraforge.root.v1")
    root_limbs = _build_roots(trunk, roots, plan.ring_spacing_scale, preview, root_rng)
    for limb in branch_limbs:
        limb.phase = branch_rng.uniform(0.0, math.tau)
    for limb in root_limbs:
        limb.phase = root_rng.uniform(0.0, math.tau)
    lobe = 0.05 + float(structure["irregularity"]) * 0.22
    detail = float(structure["surface_detail"]) * 0.08
    twist = float(structure["surface_detail"]) * 2.2
    trunk_phase = trunk.phase
    trunk_mesh = build_tube(
        trunk.samples,
        plan.radial_segments,
        lobe=lobe,
        detail=detail,
        phase=trunk_phase,
        twist=twist,
    )
    branch_mesh = _mesh_for(branch_limbs, plan.radial_segments, lobe * 0.65, detail, twist * 0.5)
    root_mesh = _mesh_for(root_limbs, max(3, plan.radial_segments - 1), lobe * 0.8, detail, twist)
    budget = int(round(plan.max_leaf_instances * float(foliage["density"]) * plan.foliage_density_scale))
    budget = int(clamp(budget, 0, plan.max_leaf_instances))
    foliage_instances = _scatter_foliage(trunk, branch_limbs, foliage, budget, leaf_rng)
    leaf_shape = NEEDLE_SHAPE if foliage["leaf_type"] == "NEEDLE" else str(foliage["leaf_shape"])
    primary = [limb for limb in branch_limbs if limb.level == 1]
    stats = {
        "branch_limbs": len(branch_limbs),
        "primary_branches": len(primary),
        "root_limbs": len(root_limbs),
        "leaf_count": len(foliage_instances),
        "trunk_vertices": trunk_mesh.vertex_count,
        "branch_vertices": branch_mesh.vertex_count,
        "root_vertices": root_mesh.vertex_count,
        "radial_segments": plan.radial_segments,
        "branch_levels": plan.branch_levels,
        "quality": plan.mode,
        "primary_tips": tuple((limb.attachment_z, limb.tip_z, limb.tip_xy) for limb in primary),
        "tip_z": trunk.tip_z,
        "base_radius": trunk.samples[0].radius,
    }
    return PlantModel(
        trunk=trunk_mesh,
        branches=branch_mesh,
        roots=root_mesh,
        foliage=foliage_instances,
        leaf_shape=leaf_shape,
        bark_style=str(structure["bark_style"]),
        foliage_material=str(foliage["foliage_material"]),
        leaf_type=str(foliage["leaf_type"]),
        instance_foliage=plan.instance_foliage,
        species=str(normalized["species"]),
        stats=stats,
    )
