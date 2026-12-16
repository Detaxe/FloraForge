# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry budgets for Preview and Final.

Generators in later phases must honor a ``QualityPlan`` instead of inventing
their own segment counts. Preview exists to keep interaction responsive.
Final is the mesh intended for a still, an animation, or an exported asset.
"""

from __future__ import annotations

from dataclasses import dataclass

# Radial segments around a trunk, branch, or root.
_RADIAL_SEGMENTS = {
    "PREVIEW": {1: 4, 2: 6, 3: 8, 4: 8},
    "FINAL": {1: 6, 2: 8, 3: 12, 4: 16},
}
_LEVEL_CAP = {"PREVIEW": 3, "FINAL": 6}
_DENSITY_SCALE = {"PREVIEW": 0.35, "FINAL": 1.0}
# Multiplier for the distance between rings along a limb. Larger means fewer rings.
_RING_SPACING_SCALE = {"PREVIEW": 1.65, "FINAL": 1.0}
_MAX_LEAF_INSTANCES = {"PREVIEW": 500, "FINAL": 5000}


@dataclass(frozen=True)
class QualityPlan:
    """Resolved mesh budget for one generation."""

    mode: str
    geometry_detail: int
    radial_segments: int
    max_branch_levels: int
    branch_levels: int
    ring_spacing_scale: float
    foliage_density_scale: float
    max_leaf_instances: int
    instance_foliage: bool


def resolve_quality(
    mode: str,
    geometry_detail: int,
    branch_levels: int,
    leaf_optimization: bool,
) -> QualityPlan:
    """Turn the quality properties into the numbers generators will use."""
    if mode not in _RADIAL_SEGMENTS:
        raise ValueError(f"Unknown quality mode: {mode}")
    segments = _RADIAL_SEGMENTS[mode]
    if geometry_detail not in segments:
        raise ValueError("Geometry detail must be from 1 to 4")
    if isinstance(branch_levels, bool) or not isinstance(branch_levels, int):
        raise ValueError("Branch levels must be an integer")
    if branch_levels < 1:
        raise ValueError("Branch levels must be at least 1")

    cap = _LEVEL_CAP[mode]
    return QualityPlan(
        mode=mode,
        geometry_detail=geometry_detail,
        radial_segments=segments[geometry_detail],
        max_branch_levels=cap,
        branch_levels=min(branch_levels, cap),
        ring_spacing_scale=_RING_SPACING_SCALE[mode],
        foliage_density_scale=_DENSITY_SCALE[mode],
        max_leaf_instances=_MAX_LEAF_INSTANCES[mode],
        instance_foliage=bool(leaf_optimization),
    )
