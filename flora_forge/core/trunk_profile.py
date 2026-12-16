# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed-form trunk radius and centerline.

These functions describe the trunk. They do not build a mesh. The mesh
builder in a later phase samples them. Keeping the shape here makes the
species presets testable without Blender.
"""

from __future__ import annotations

import math

# Exponent of the radius blend. Low taper thins early. High taper stays thick.
_TAPER_EXPONENT_MIN = 0.45
_TAPER_EXPONENT_MAX = 2.20
# Fraction of trunk height over which the base flare fades out.
_FLARE_REACH = 0.18
_FLARE_GAIN = 0.90
# Bow amplitude, as a fraction of height, when curvature is 1.
_BOW_FRACTION = 0.12
_MAX_LEAN = math.radians(35.0)
_MIN_RADIUS = 1.0e-4


def _clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def _check_unit_interval(name: str, value: float) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    if value < 0.0 or value > 1.0:
        raise ValueError(f"{name} must be between 0 and 1")


def trunk_radius_at(
    t: float,
    base_radius: float,
    top_radius: float,
    taper: float,
    base_flare: float,
) -> float:
    """Return the smooth trunk radius at height fraction ``t``.

    ``t`` is 0 at the ground and 1 at the trunk tip. ``base_radius`` is the
    structural radius before flare. Flare adds width only near the ground.
    """
    if base_radius < 0.0 or top_radius < 0.0:
        raise ValueError("Trunk radii must be zero or positive")
    _check_unit_interval("Taper", taper)
    _check_unit_interval("Base flare", base_flare)

    t = _clamp01(t)
    exponent = _TAPER_EXPONENT_MIN + taper * (_TAPER_EXPONENT_MAX - _TAPER_EXPONENT_MIN)
    blend = t**exponent
    radius = base_radius + (top_radius - base_radius) * blend
    if t < _FLARE_REACH:
        fade = 1.0 - (t / _FLARE_REACH)
        radius += base_radius * base_flare * _FLARE_GAIN * fade * fade
    return radius


def trunk_radius_displaced(
    t: float,
    base_radius: float,
    top_radius: float,
    taper: float,
    base_flare: float,
    irregularity: float,
    surface_detail: float,
    low_noise: float,
    high_noise: float,
) -> float:
    """Modulate the smooth radius with low- and high-frequency noise.

    ``low_noise`` and ``high_noise`` are samples in -1..1 supplied by the
    seeded generator. Values outside that range are clamped. The result never
    collapses below 35% of the smooth radius.
    """
    _check_unit_interval("Irregularity", irregularity)
    _check_unit_interval("Surface detail", surface_detail)
    smooth = trunk_radius_at(t, base_radius, top_radius, taper, base_flare)
    low = 1.0 + _clamp(low_noise, -1.0, 1.0) * irregularity * 0.18
    high = 1.0 + _clamp(high_noise, -1.0, 1.0) * surface_detail * 0.06
    return max(smooth * low * high, smooth * 0.35, _MIN_RADIUS)


def trunk_offset(
    t: float,
    height: float,
    curvature: float,
    lean_angle: float,
    direction_x: float,
    direction_y: float,
) -> tuple[float, float]:
    """Return the lateral centerline offset at height fraction ``t``.

    Lean is a straight tilt. Curvature is a bow that starts and ends on the
    unbent axis, so the trunk still leaves the ground at the origin. The
    direction vector is normalized in the ground plane.
    """
    if not isinstance(height, (int, float)) or isinstance(height, bool) or height <= 0.0:
        raise ValueError("Height must be positive")
    _check_unit_interval("Curvature", curvature)
    if not isinstance(lean_angle, (int, float)) or isinstance(lean_angle, bool):
        raise ValueError("Lean angle must be a number")
    if lean_angle < 0.0 or lean_angle > _MAX_LEAN + 1.0e-7:
        raise ValueError("Lean angle is outside the supported range")

    t = _clamp01(t)
    length = math.hypot(direction_x, direction_y)
    if length < 1.0e-8:
        direction_x, direction_y = 1.0, 0.0
    else:
        direction_x, direction_y = direction_x / length, direction_y / length

    lean = math.tan(lean_angle) * height * t
    bow = math.sin(math.pi * t) * curvature * height * _BOW_FRACTION
    distance = lean + bow
    return (distance * direction_x, distance * direction_y)
