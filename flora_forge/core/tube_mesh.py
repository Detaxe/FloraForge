# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a closed tube mesh around a centerline.

The same builder serves trunks, branches, and roots. A ring is not a perfect
circle: a low-frequency lobe and a finer ripple keep the surface from reading
as a primitive cylinder. Rings that would collapse onto the previous ring are
skipped instead of emitting zero-area faces.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .vec import Vec3, add, cross, dot, length, normalize, scale, sub

_MIN_STEP = 1.0e-5
_MIN_RADIUS = 1.0e-4


@dataclass(frozen=True)
class MeshData:
    """Vertices and faces in plant-local space."""

    vertices: tuple[Vec3, ...]
    faces: tuple[tuple[int, ...], ...]

    @property
    def vertex_count(self) -> int:
        return len(self.vertices)

    @property
    def is_empty(self) -> bool:
        return not self.vertices or not self.faces


@dataclass(frozen=True)
class CenterSample:
    """One station along a limb."""

    position: Vec3
    radius: float
    tangent: Vec3


def empty_mesh() -> MeshData:
    return MeshData((), ())


def join_meshes(parts: list[MeshData]) -> MeshData:
    """Concatenate meshes. Vertices are not welded, so smooth shading stays local to each tube."""
    vertices: list[Vec3] = []
    faces: list[tuple[int, ...]] = []
    for part in parts:
        if part.is_empty:
            continue
        offset = len(vertices)
        vertices.extend(part.vertices)
        faces.extend(tuple(index + offset for index in face) for face in part.faces)
    return MeshData(tuple(vertices), tuple(faces))


def _initial_frame(tangent: Vec3) -> tuple[Vec3, Vec3]:
    helper = (0.0, 0.0, 1.0) if abs(tangent[2]) < 0.85 else (1.0, 0.0, 0.0)
    normal = normalize(cross(tangent, helper), (1.0, 0.0, 0.0))
    bitangent = normalize(cross(tangent, normal), (0.0, 1.0, 0.0))
    return normal, bitangent


def _transport(tangent: Vec3, previous_normal: Vec3) -> tuple[Vec3, Vec3]:
    projected = sub(previous_normal, scale(tangent, dot(previous_normal, tangent)))
    if length(projected) < 1.0e-6:
        return _initial_frame(tangent)
    normal = normalize(projected)
    bitangent = normalize(cross(tangent, normal))
    return normal, bitangent


def _face_normal(vertices: tuple[Vec3, ...], face: tuple[int, ...]) -> Vec3:
    origin = vertices[face[0]]
    return cross(sub(vertices[face[1]], origin), sub(vertices[face[2]], origin))


def build_tube(
    samples: list[CenterSample],
    radial_segments: int,
    *,
    lobe: float = 0.0,
    detail: float = 0.0,
    phase: float = 0.0,
    twist: float = 0.0,
    cap_start: bool = True,
    cap_end: bool = True,
) -> MeshData:
    """Sweep a ring along ``samples``.

    ``lobe`` and ``detail`` are fractions of the local radius. ``phase`` and
    ``twist`` rotate the cross-section so neighboring limbs do not share one
    silhouette.
    """
    if radial_segments < 3:
        raise ValueError("A tube needs at least 3 radial segments")
    usable: list[CenterSample] = []
    for sample in samples:
        if not all(math.isfinite(component) for component in sample.position):
            continue
        if usable:
            if length(sub(sample.position, usable[-1].position)) < _MIN_STEP:
                continue
        radius = sample.radius if math.isfinite(sample.radius) else _MIN_RADIUS
        tangent = normalize(sample.tangent)
        usable.append(CenterSample(sample.position, max(radius, _MIN_RADIUS), tangent))
    if len(usable) < 2:
        return empty_mesh()

    rings: list[list[Vec3]] = []
    normal, _bitangent = _initial_frame(usable[0].tangent)
    for index, sample in enumerate(usable):
        fraction = index / (len(usable) - 1)
        normal, bitangent = _transport(sample.tangent, normal)
        ring = []
        for step in range(radial_segments):
            theta = math.tau * step / radial_segments
            wave = 1.0
            wave += lobe * math.cos(2.0 * theta + phase + twist * fraction)
            wave += detail * math.cos(5.0 * theta - twist * fraction * 2.0)
            wave = max(0.45, wave)
            distance = sample.radius * wave
            point = add(
                sample.position,
                add(scale(normal, math.cos(theta) * distance), scale(bitangent, math.sin(theta) * distance)),
            )
            ring.append(point)
        rings.append(ring)

    vertices: list[Vec3] = []
    faces: list[tuple[int, ...]] = []
    ring_start: list[int] = []
    for ring in rings:
        ring_start.append(len(vertices))
        vertices.extend(ring)

    last = len(rings) - 1
    for ring_index in range(last):
        current = ring_start[ring_index]
        nxt = ring_start[ring_index + 1]
        for step in range(radial_segments):
            following = (step + 1) % radial_segments
            faces.append(
                (
                    current + step,
                    current + following,
                    nxt + following,
                    nxt + step,
                )
            )

    def add_cap(ring_index: int, outward: Vec3, *, reverse: bool) -> None:
        center_index = len(vertices)
        vertices.append(usable[ring_index].position)
        base = ring_start[ring_index]
        for step in range(radial_segments):
            following = (step + 1) % radial_segments
            if reverse:
                face = (center_index, base + following, base + step)
            else:
                face = (center_index, base + step, base + following)
            if dot(_face_normal(tuple(vertices), face), outward) < 0.0:
                face = (face[0], face[2], face[1])
            faces.append(face)

    if cap_start:
        add_cap(0, scale(usable[0].tangent, -1.0), reverse=True)
    if cap_end:
        add_cap(last, usable[-1].tangent, reverse=False)

    return MeshData(tuple(vertices), tuple(faces))
