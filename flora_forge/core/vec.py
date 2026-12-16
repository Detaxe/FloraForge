# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small vector helpers for the plant generator.

Tuples stay immutable so a sample can be stored and reused safely. This module
has no Blender dependency.
"""

from __future__ import annotations

import math

Vec3 = tuple[float, float, float]


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, factor: float) -> Vec3:
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def length(a: Vec3) -> float:
    return math.sqrt(dot(a, a))


def length_xy(a: Vec3) -> float:
    return math.hypot(a[0], a[1])


def normalize(a: Vec3, fallback: Vec3 = (0.0, 0.0, 1.0)) -> Vec3:
    magnitude = length(a)
    if magnitude < 1.0e-8:
        return fallback
    return (a[0] / magnitude, a[1] / magnitude, a[2] / magnitude)


def lerp(a: Vec3, b: Vec3, t: float) -> Vec3:
    return add(a, scale(sub(b, a), t))


def clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def rotate_around(vector: Vec3, axis: Vec3, angle: float) -> Vec3:
    """Rotate ``vector`` around ``axis`` by ``angle`` radians."""
    unit = normalize(axis, (0.0, 0.0, 1.0))
    cosine = math.cos(angle)
    sine = math.sin(angle)
    parallel = scale(unit, dot(unit, vector))
    return add(
        add(scale(vector, cosine), scale(cross(unit, vector), sine)),
        scale(parallel, 1.0 - cosine),
    )


def polyline_length(points: list[Vec3]) -> float:
    total = 0.0
    for start, end in zip(points, points[1:]):
        total += length(sub(end, start))
    return total


def resample_polyline(points: list[Vec3], count: int) -> list[Vec3]:
    """Return ``count`` points spaced evenly along the polyline, including both ends."""
    if count < 2 or len(points) < 2:
        raise ValueError("A resampled curve needs two points")
    distances = [0.0]
    for start, end in zip(points, points[1:]):
        distances.append(distances[-1] + length(sub(end, start)))
    total = distances[-1]
    if total < 1.0e-8:
        return [points[0] for _ in range(count)]
    sampled = []
    segment = 0
    for index in range(count):
        target = total * index / (count - 1)
        while segment < len(distances) - 2 and distances[segment + 1] < target:
            segment += 1
        span = distances[segment + 1] - distances[segment]
        local = 0.0 if span < 1.0e-8 else (target - distances[segment]) / span
        sampled.append(lerp(points[segment], points[segment + 1], local))
    sampled[0] = points[0]
    sampled[-1] = points[-1]
    return sampled


def tangents(points: list[Vec3]) -> list[Vec3]:
    """Smoothed unit tangents, one per point."""
    if len(points) < 2:
        return [(0.0, 0.0, 1.0) for _ in points]
    result = []
    for index, point in enumerate(points):
        if index == 0:
            direction = sub(points[1], point)
        elif index == len(points) - 1:
            direction = sub(point, points[index - 1])
        else:
            direction = sub(points[index + 1], points[index - 1])
        result.append(normalize(direction))
    return result


def segment_distance(a0: Vec3, a1: Vec3, b0: Vec3, b1: Vec3) -> float:
    """Shortest distance between two line segments."""
    direction_a = sub(a1, a0)
    direction_b = sub(b1, b0)
    between = sub(a0, b0)
    aa = dot(direction_a, direction_a)
    bb = dot(direction_b, direction_b)
    ab = dot(direction_a, direction_b)
    ac = dot(direction_a, between)
    bc = dot(direction_b, between)
    denominator = aa * bb - ab * ab
    s_n = 0.0
    s_d = denominator
    t_n = 0.0
    t_d = denominator
    if denominator < 1.0e-8:
        s_n = 0.0
        s_d = 1.0
        t_n = bc
        t_d = bb if bb > 1.0e-8 else 1.0
    else:
        s_n = ab * bc - bb * ac
        t_n = aa * bc - ab * ac
        if s_n < 0.0:
            s_n = 0.0
            t_n = bc
            t_d = bb if bb > 1.0e-8 else 1.0
        elif s_n > s_d:
            s_n = s_d
            t_n = bc + ab
            t_d = bb if bb > 1.0e-8 else 1.0
    if t_n < 0.0:
        t_n = 0.0
        if -ac < 0.0:
            s_n = 0.0
        elif -ac > aa:
            s_n = s_d
        else:
            s_n = -ac
            s_d = aa if aa > 1.0e-8 else 1.0
    elif t_n > t_d:
        t_n = t_d
        if (-ac + ab) < 0.0:
            s_n = 0.0
        elif (-ac + ab) > aa:
            s_n = s_d
        else:
            s_n = -ac + ab
            s_d = aa if aa > 1.0e-8 else 1.0
    s = 0.0 if abs(s_n) < 1.0e-8 else s_n / s_d
    t = 0.0 if abs(t_n) < 1.0e-8 else t_n / t_d
    closest_a = add(a0, scale(direction_a, s))
    closest_b = add(b0, scale(direction_b, t))
    return length(sub(closest_a, closest_b))
