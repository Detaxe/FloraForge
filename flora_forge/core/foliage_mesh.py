# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared leaf and needle meshes.

A single instance is a sprig or a needle tuft, not one botanical leaf. The
leaf-size control still scales the whole sprig. Every copy of a shape uses
this one mesh.
"""

from __future__ import annotations

import math

from .tube_mesh import MeshData, join_meshes

LEAF_SHAPES = ("OVAL", "ELLIPTICAL", "ROUNDED", "LANCEOLATE")
NEEDLE_SHAPE = "NEEDLE"


def _profile(shape: str, fraction: float) -> float:
    """Half-width, as a fraction of length, at a point along the leaf."""
    if shape == "OVAL":
        return 0.34 * math.sin(math.pi * fraction)
    if shape == "ELLIPTICAL":
        return 0.20 * math.sin(math.pi * fraction) ** 0.85
    if shape == "ROUNDED":
        bell = math.sin(math.pi * min(fraction, 1.0))
        return 0.46 * (bell**0.55)
    if shape == "LANCEOLATE":
        # Widest near the base, then a long point.
        if fraction < 0.28:
            return 0.16 * math.sin(fraction / 0.28 * math.pi * 0.5)
        remain = (fraction - 0.28) / 0.72
        return 0.16 * (1.0 - remain) ** 0.65
    raise ValueError(f"Unknown leaf shape: {shape}")


def leaf_mesh(shape: str) -> MeshData:
    """A cambered leaf of length 1. The normal faces +Z."""
    if shape not in LEAF_SHAPES:
        raise ValueError(f"Unknown leaf shape: {shape}")
    fractions = (0.18, 0.42, 0.66, 0.86)
    vertices = [(0.0, 0.0, 0.0)]
    left: list[int] = []
    right: list[int] = []
    for fraction in fractions:
        width = max(_profile(shape, fraction), 0.015)
        camber = 0.045 * math.sin(math.pi * fraction) * width
        vertices.append((-width, fraction, camber))
        left.append(len(vertices) - 1)
        vertices.append((width, fraction, camber))
        right.append(len(vertices) - 1)
    tip = len(vertices)
    vertices.append((0.0, 1.0, 0.012))
    faces: list[tuple[int, ...]] = [(0, right[0], left[0])]
    for index in range(len(left) - 1):
        faces.append((left[index], right[index], right[index + 1], left[index + 1]))
    faces.append((left[-1], right[-1], tip))
    return MeshData(tuple(vertices), tuple(faces))


def needle_mesh() -> MeshData:
    """A four-sided needle of length 1, thin enough to read as a needle in a clump."""
    half = 0.018
    vertices = (
        (0.0, 0.0, 0.0),
        (half, 0.04, 0.0),
        (0.0, 0.04, half),
        (-half, 0.04, 0.0),
        (0.0, 0.04, -half),
        (0.0, 1.0, 0.0),
    )
    faces = (
        (0, 1, 2),
        (0, 2, 3),
        (0, 3, 4),
        (0, 4, 1),
        (1, 5, 2),
        (2, 5, 3),
        (3, 5, 4),
        (4, 5, 1),
    )
    return MeshData(vertices, faces)


def _rot_x(vertex: tuple[float, float, float], angle: float) -> tuple[float, float, float]:
    cosine, sine = math.cos(angle), math.sin(angle)
    return (
        vertex[0],
        vertex[1] * cosine - vertex[2] * sine,
        vertex[1] * sine + vertex[2] * cosine,
    )


def _rot_y(vertex: tuple[float, float, float], angle: float) -> tuple[float, float, float]:
    cosine, sine = math.cos(angle), math.sin(angle)
    return (
        vertex[0] * cosine + vertex[2] * sine,
        vertex[1],
        -vertex[0] * sine + vertex[2] * cosine,
    )


def _pose(
    mesh: MeshData,
    scale: tuple[float, float, float],
    tilt: float,
    yaw: float,
    translation: tuple[float, float, float],
) -> MeshData:
    vertices = []
    for vertex in mesh.vertices:
        scaled = (vertex[0] * scale[0], vertex[1] * scale[1], vertex[2] * scale[2])
        spun = _rot_y(_rot_x(scaled, tilt), yaw)
        vertices.append(
            (
                spun[0] + translation[0],
                spun[1] + translation[1],
                spun[2] + translation[2],
            )
        )
    return MeshData(tuple(vertices), mesh.faces)


def leaf_sprig(shape: str) -> MeshData:
    """Several leaves of one shape, sharing a mesh so a crown can read as full."""
    base = leaf_mesh(shape)
    poses = (
        ((2.5, 3.8, 1.0), 0.35, 0.2, (0.0, 0.05, 0.0)),
        ((2.1, 3.2, 1.0), -0.45, 1.15, (0.04, 0.12, 0.0)),
        ((1.6, 2.3, 1.0), 0.7, 2.2, (-0.08, 0.28, 0.05)),
        ((1.4, 2.0, 1.0), -0.8, -0.8, (0.1, 0.4, -0.04)),
        ((1.15, 1.6, 1.0), 0.25, 1.7, (-0.16, 0.62, 0.03)),
        ((1.05, 1.45, 1.0), 1.0, -1.6, (0.14, 0.78, 0.0)),
    )
    return join_meshes([_pose(base, *pose) for pose in poses])


def needle_tuft() -> MeshData:
    """A cone of needles around the forward axis. One tuft is one instance."""
    base = needle_mesh()
    count = 18
    parts = []
    for index in range(count):
        yaw = index * math.tau / count
        tilt = 0.38 + (index % 4) * 0.07
        length = 0.78 + (index % 5) * 0.08
        parts.append(_pose(base, (1.0, length, 1.0), tilt, yaw, (0.0, 0.0, 0.0)))
    return join_meshes(parts)


def template_mesh(shape: str) -> MeshData:
    """Return the shared mesh for a leaf shape or a needle tuft."""
    if shape == NEEDLE_SHAPE:
        return needle_tuft()
    return leaf_sprig(shape)
