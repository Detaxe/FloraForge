# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Horizontal crown envelopes.

``t`` is 0 at the bottom of the crown and 1 at the top. The returned value is
the horizontal radius of the silhouette at that height. Branch placement will
sample this envelope. It is not a hidden bounding sphere, and it does not
create geometry.
"""

from __future__ import annotations

import math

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


def crown_interval(total_height: float, crown_height: float) -> tuple[float, float]:
    """Return the vertical start and end of the crown, in meters.

    A requested crown taller than the plant is clamped to the plant height.
    The crown then starts at the ground.
    """
    if not isinstance(total_height, (int, float)) or isinstance(total_height, bool):
        raise ValueError("Total height must be a number")
    if total_height <= 0.0:
        raise ValueError("Total height must be positive")
    if not isinstance(crown_height, (int, float)) or isinstance(crown_height, bool):
        raise ValueError("Crown height must be a number")
    if crown_height < 0.0:
        raise ValueError("Crown height must be zero or positive")
    span = min(float(crown_height), float(total_height))
    return (total_height - span, total_height)


def _round(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    ny = t * 2.0 - 1.0
    return radius * math.sqrt(max(0.0, 1.0 - ny * ny))


def _oval(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    ny = t * 2.0 - 1.0
    return radius * (max(0.0, 1.0 - ny * ny) ** 0.32)


def _conical(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    return radius * (1.0 - t)


def _columnar(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    cap_start = 0.88
    body = radius * (0.96 - 0.10 * t)
    if t <= cap_start:
        return body
    u = (t - cap_start) / (1.0 - cap_start)
    return body * math.sqrt(max(0.0, 1.0 - u * u))


def _humped(t: float, radius: float, peak: float, base_fraction: float) -> float:
    if t <= peak:
        u = t / peak
        return radius * (base_fraction + (1.0 - base_fraction) * math.sin(u * math.pi * 0.5))
    u = (t - peak) / (1.0 - peak)
    return radius * math.cos(u * math.pi * 0.5)


def _spreading(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    return _humped(t, radius, 0.34, 0.55)


def _weeping(t: float, radius: float, asymmetry: float, sample: float) -> float:
    del asymmetry, sample
    return _humped(t, radius, 0.18, 0.42)


def _irregular(t: float, radius: float, asymmetry: float, sample: float) -> float:
    oval = _oval(t, radius, 0.0, 0.0)
    return max(0.0, oval * (1.0 + asymmetry * 0.45 * sample))


_SHAPES = {
    "ROUND": _round,
    "OVAL": _oval,
    "CONICAL": _conical,
    "COLUMNAR": _columnar,
    "SPREADING": _spreading,
    "IRREGULAR": _irregular,
    "WEEPING": _weeping,
}


def supported_shapes() -> tuple[str, ...]:
    """Crown shape identifiers, in interface order."""
    return tuple(_SHAPES)


def envelope_radius(
    shape: str,
    t: float,
    radius: float,
    asymmetry: float = 0.0,
    sample: float = 0.0,
) -> float:
    """Return the crown's horizontal radius at fraction ``t``.

    ``radius`` is half of the crown width. ``sample`` is a seeded noise value
    in -1..1 and is used by the irregular silhouette. Asymmetry scales that
    noise. Other shapes ignore both values.
    """
    if shape not in _SHAPES:
        raise ValueError(f"Unknown crown shape: {shape}")
    if not isinstance(radius, (int, float)) or isinstance(radius, bool) or radius < 0.0:
        raise ValueError("Crown radius must be zero or positive")
    if not isinstance(asymmetry, (int, float)) or isinstance(asymmetry, bool):
        raise ValueError("Asymmetry must be a number")
    if asymmetry < 0.0 or asymmetry > 1.0:
        raise ValueError("Asymmetry must be between 0 and 1")

    t = _clamp01(t)
    sample = _clamp(sample, -1.0, 1.0)
    value = _SHAPES[shape](t, float(radius), float(asymmetry), sample)
    if value < 0.0:
        return 0.0
    return value
