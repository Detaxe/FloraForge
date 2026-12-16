# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Built-in species.

A species is a complete set of structure, branch, foliage, and root parameters.
It does not include seeds or quality, so applying one does not reshuffle a
plant the user has already seeded and does not change Preview or Final.

Oak is the schema default: its preset stores no overrides. The other species
store only the values that make them read differently. The catalog check still
requires every field to be legal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from .errors import PresetError
from .schema import (
    BRANCH_FIELDS,
    FOLIAGE_FIELDS,
    PLANT_TYPE_FIELD,
    ROOT_FIELDS,
    STRUCTURE_FIELDS,
    FieldSpec,
)

_LEAF_TYPE_BY_PLANT = {
    "DECIDUOUS": "BROADLEAF",
    "CONIFEROUS": "NEEDLE",
    "BUSH": "BROADLEAF",
    "PLANT": "BROADLEAF",
    "ROOTS": "NONE",
}


@dataclass(frozen=True)
class SpeciesPreset:
    """One built-in plant."""

    id: str
    label: str
    description: str
    plant_type: str
    structure: Mapping[str, object]
    branches: Mapping[str, object]
    foliage: Mapping[str, object]
    roots: Mapping[str, object]


def _values(fields: tuple[FieldSpec, ...], overrides: dict) -> Mapping[str, object]:
    values = {field.name: field.default for field in fields}
    unknown = set(overrides) - set(values)
    if unknown:
        names = ", ".join(sorted(unknown))
        raise RuntimeError(f"Unknown species fields: {names}")
    by_name = {field.name: field for field in fields}
    for name, value in overrides.items():
        values[name] = by_name[name].coerce(value)
    return MappingProxyType(values)


def _species(
    identifier: str,
    label: str,
    description: str,
    plant_type: str,
    overrides: dict | None = None,
) -> SpeciesPreset:
    groups = overrides or {}
    unknown_groups = set(groups) - {"structure", "branches", "foliage", "roots"}
    if unknown_groups:
        raise RuntimeError(f"Unknown species groups: {sorted(unknown_groups)}")
    return SpeciesPreset(
        id=identifier,
        label=label,
        description=description,
        plant_type=plant_type,
        structure=_values(STRUCTURE_FIELDS, groups.get("structure", {})),
        branches=_values(BRANCH_FIELDS, groups.get("branches", {})),
        foliage=_values(FOLIAGE_FIELDS, groups.get("foliage", {})),
        roots=_values(ROOT_FIELDS, groups.get("roots", {})),
    )


def _validate_catalog(presets: tuple[SpeciesPreset, ...]) -> None:
    plant_types = {choice.id for choice in PLANT_TYPE_FIELD.choices}
    seen: set[str] = set()
    counts = {plant_type: 0 for plant_type in plant_types}
    for preset in presets:
        if preset.id in seen:
            raise RuntimeError(f"Duplicate species id: {preset.id}")
        seen.add(preset.id)
        if preset.plant_type not in plant_types:
            raise RuntimeError(f"{preset.id} has an unknown plant type")
        counts[preset.plant_type] += 1
        expected_leaf = _LEAF_TYPE_BY_PLANT[preset.plant_type]
        if preset.foliage["leaf_type"] != expected_leaf:
            raise RuntimeError(f"{preset.id} should use {expected_leaf} foliage")
        if preset.structure["crown_height"] > preset.structure["height"]:
            raise RuntimeError(f"{preset.id} crown is taller than the plant")
        if preset.structure["top_radius"] > preset.structure["base_radius"]:
            raise RuntimeError(f"{preset.id} tip is wider than the base")
    missing = [plant_type for plant_type, count in counts.items() if count == 0]
    if missing:
        raise RuntimeError(f"Plant types without a species: {missing}")


OAK = _species(
    "oak",
    "Oak",
    "Broad spreading crown, thick trunk, and a flared base",
    "DECIDUOUS",
)

BIRCH = _species(
    "birch",
    "Birch",
    "Slender pale trunk, upright branches, and a narrow oval crown",
    "DECIDUOUS",
    {
        "structure": {
            "height": 14.0,
            "base_radius": 0.12,
            "top_radius": 0.018,
            "taper": 0.22,
            "curvature": 0.46,
            "lean_angle": math.radians(9.0),
            "irregularity": 0.12,
            "surface_detail": 0.08,
            "base_flare": 0.12,
            "crown_height": 8.0,
            "crown_width": 4.4,
            "crown_shape": "OVAL",
            "asymmetry": 0.16,
            "bark_style": "LIGHT",
        },
        "branches": {
            "count": 12,
            "levels": 3,
            "angle": math.radians(28.0),
            "length": 0.36,
            "thickness": 0.26,
            "curvature": 0.58,
            "distribution": "ALTERNATE",
            "density": 0.45,
            "taper": 0.68,
        },
        "foliage": {
            "leaf_shape": "LANCEOLATE",
            "leaf_size": 0.055,
            "density": 0.58,
            "variation": 0.22,
            "orientation": "DROOP",
            "distribution": "ALONG",
            "clustering": 0.28,
            "color_variation": 0.12,
        },
        "roots": {
            "count": 4,
            "length": 1.6,
            "thickness": 0.04,
            "spread": 0.55,
            "curvature": 0.25,
            "irregularity": 0.15,
        },
    },
)

MAPLE = _species(
    "maple",
    "Maple",
    "Rounded dense crown and opposite branching",
    "DECIDUOUS",
    {
        "structure": {
            "height": 9.0,
            "base_radius": 0.30,
            "top_radius": 0.07,
            "taper": 0.60,
            "curvature": 0.12,
            "lean_angle": math.radians(3.0),
            "irregularity": 0.18,
            "surface_detail": 0.16,
            "base_flare": 0.32,
            "crown_height": 7.0,
            "crown_width": 10.5,
            "crown_shape": "ROUND",
            "asymmetry": 0.12,
        },
        "branches": {
            "count": 8,
            "levels": 4,
            "angle": math.radians(50.0),
            "length": 0.58,
            "thickness": 0.42,
            "curvature": 0.22,
            "distribution": "OPPOSITE",
            "density": 0.74,
            "taper": 0.70,
        },
        "foliage": {
            "leaf_shape": "OVAL",
            "leaf_size": 0.14,
            "density": 0.84,
            "variation": 0.30,
            "orientation": "RANDOM",
            "distribution": "CLUSTERED",
            "clustering": 0.55,
            "color_variation": 0.22,
        },
    },
)

POPLAR = _species(
    "poplar",
    "Poplar",
    "Very tall columnar crown and short upright branches",
    "DECIDUOUS",
    {
        "structure": {
            "height": 18.0,
            "base_radius": 0.24,
            "top_radius": 0.035,
            "taper": 0.38,
            "curvature": 0.08,
            "lean_angle": math.radians(2.0),
            "irregularity": 0.08,
            "surface_detail": 0.10,
            "base_flare": 0.28,
            "crown_height": 14.5,
            "crown_width": 3.4,
            "crown_shape": "COLUMNAR",
            "asymmetry": 0.05,
            "bark_style": "LIGHT",
        },
        "branches": {
            "count": 18,
            "levels": 3,
            "angle": math.radians(22.0),
            "length": 0.26,
            "thickness": 0.30,
            "curvature": 0.12,
            "distribution": "ALTERNATE",
            "density": 0.72,
            "taper": 0.74,
        },
        "foliage": {
            "leaf_shape": "OVAL",
            "leaf_size": 0.065,
            "density": 0.70,
            "variation": 0.18,
            "orientation": "FOLLOW_BRANCH",
            "distribution": "ALONG",
            "clustering": 0.20,
            "color_variation": 0.10,
        },
    },
)

PINE = _species(
    "pine",
    "Pine",
    "Open conical crown, whorled branches, and clustered needles",
    "CONIFEROUS",
    {
        "structure": {
            "height": 16.0,
            "base_radius": 0.32,
            "top_radius": 0.04,
            "taper": 0.58,
            "curvature": 0.14,
            "lean_angle": math.radians(4.0),
            "irregularity": 0.24,
            "surface_detail": 0.20,
            "base_flare": 0.30,
            "crown_height": 11.5,
            "crown_width": 7.2,
            "crown_shape": "CONICAL",
            "asymmetry": 0.32,
            "bark_style": "DARK",
        },
        "branches": {
            "count": 9,
            "levels": 4,
            "angle": math.radians(82.0),
            "length": 0.40,
            "thickness": 0.34,
            "curvature": 0.18,
            "distribution": "WHORLED",
            "density": 0.42,
            "taper": 0.66,
        },
        "foliage": {
            "leaf_type": "NEEDLE",
            "leaf_size": 0.16,
            "density": 0.52,
            "variation": 0.28,
            "orientation": "FOLLOW_BRANCH",
            "distribution": "ALONG",
            "clustering": 0.32,
            "color_variation": 0.10,
            "foliage_material": "PINE",
            "needle_grouping": "CLUSTER",
            "needles_per_cluster": 2,
        },
        "roots": {
            "count": 6,
            "length": 2.8,
            "thickness": 0.09,
            "spread": 0.82,
        },
    },
)

SPRUCE = _species(
    "spruce",
    "Spruce",
    "Dense conical crown with level whorls and single short needles",
    "CONIFEROUS",
    {
        "structure": {
            "height": 13.0,
            "base_radius": 0.22,
            "top_radius": 0.025,
            "taper": 0.64,
            "curvature": 0.04,
            "lean_angle": math.radians(1.5),
            "irregularity": 0.08,
            "surface_detail": 0.12,
            "base_flare": 0.18,
            "crown_height": 12.2,
            "crown_width": 5.0,
            "crown_shape": "CONICAL",
            "asymmetry": 0.06,
            "bark_style": "DARK",
        },
        "branches": {
            "count": 16,
            "levels": 4,
            "angle": math.radians(88.0),
            "length": 0.46,
            "thickness": 0.30,
            "curvature": 0.28,
            "distribution": "WHORLED",
            "density": 0.88,
            "taper": 0.80,
        },
        "foliage": {
            "leaf_type": "NEEDLE",
            "leaf_size": 0.07,
            "density": 0.92,
            "variation": 0.12,
            "orientation": "FOLLOW_BRANCH",
            "distribution": "ALONG",
            "clustering": 0.15,
            "color_variation": 0.06,
            "foliage_material": "PINE",
            "needle_grouping": "SINGLE",
            "needles_per_cluster": 2,
        },
    },
)

FIR = _species(
    "fir",
    "Fir",
    "Softer cone than a spruce, with upward-tending needles",
    "CONIFEROUS",
    {
        "structure": {
            "height": 12.0,
            "base_radius": 0.28,
            "top_radius": 0.04,
            "taper": 0.60,
            "curvature": 0.06,
            "lean_angle": math.radians(2.0),
            "irregularity": 0.10,
            "surface_detail": 0.14,
            "base_flare": 0.22,
            "crown_height": 10.0,
            "crown_width": 6.6,
            "crown_shape": "CONICAL",
            "asymmetry": 0.08,
            "bark_style": "DARK",
        },
        "branches": {
            "count": 14,
            "levels": 4,
            "angle": math.radians(70.0),
            "length": 0.50,
            "thickness": 0.32,
            "curvature": 0.10,
            "distribution": "WHORLED",
            "density": 0.76,
            "taper": 0.72,
        },
        "foliage": {
            "leaf_type": "NEEDLE",
            "leaf_size": 0.08,
            "density": 0.80,
            "variation": 0.14,
            "orientation": "WORLD_UP",
            "distribution": "ALONG",
            "clustering": 0.22,
            "color_variation": 0.08,
            "foliage_material": "PINE",
            "needle_grouping": "SINGLE",
        },
    },
)

ROUND_BUSH = _species(
    "round_bush",
    "Round Bush",
    "Low woody shrub with a round, dense crown",
    "BUSH",
    {
        "structure": {
            "height": 1.35,
            "base_radius": 0.06,
            "top_radius": 0.02,
            "taper": 0.40,
            "curvature": 0.10,
            "lean_angle": 0.0,
            "irregularity": 0.16,
            "surface_detail": 0.10,
            "base_flare": 0.20,
            "crown_height": 1.20,
            "crown_width": 1.70,
            "crown_shape": "ROUND",
            "asymmetry": 0.08,
        },
        "branches": {
            "count": 11,
            "levels": 3,
            "angle": math.radians(48.0),
            "length": 0.72,
            "thickness": 0.40,
            "curvature": 0.30,
            "distribution": "SCATTERED",
            "density": 0.92,
            "taper": 0.70,
        },
        "foliage": {
            "leaf_shape": "ROUNDED",
            "leaf_size": 0.045,
            "density": 0.88,
            "variation": 0.25,
            "distribution": "CLUSTERED",
            "clustering": 0.60,
        },
        "roots": {
            "count": 4,
            "length": 0.60,
            "thickness": 0.03,
            "spread": 0.70,
        },
    },
)

SPREADING_BUSH = _species(
    "spreading_bush",
    "Spreading Bush",
    "Wide low shrub with drooping outer shoots",
    "BUSH",
    {
        "structure": {
            "height": 0.95,
            "base_radius": 0.05,
            "top_radius": 0.015,
            "taper": 0.30,
            "curvature": 0.20,
            "lean_angle": 0.0,
            "irregularity": 0.22,
            "surface_detail": 0.12,
            "base_flare": 0.15,
            "crown_height": 0.80,
            "crown_width": 2.70,
            "crown_shape": "SPREADING",
            "asymmetry": 0.34,
        },
        "branches": {
            "count": 8,
            "levels": 3,
            "angle": math.radians(72.0),
            "length": 0.90,
            "thickness": 0.36,
            "curvature": 0.62,
            "distribution": "SCATTERED",
            "density": 0.70,
            "taper": 0.60,
        },
        "foliage": {
            "leaf_shape": "OVAL",
            "leaf_size": 0.05,
            "density": 0.66,
            "variation": 0.30,
            "orientation": "DROOP",
            "distribution": "TIPS",
            "clustering": 0.40,
        },
    },
)

DENSE_SHRUB = _species(
    "dense_shrub",
    "Dense Shrub",
    "Compact shrub packed with short branches and small leaves",
    "BUSH",
    {
        "structure": {
            "height": 1.80,
            "base_radius": 0.08,
            "top_radius": 0.025,
            "taper": 0.48,
            "curvature": 0.08,
            "lean_angle": math.radians(1.0),
            "irregularity": 0.14,
            "surface_detail": 0.10,
            "base_flare": 0.18,
            "crown_height": 1.65,
            "crown_width": 1.55,
            "crown_shape": "OVAL",
            "asymmetry": 0.10,
        },
        "branches": {
            "count": 16,
            "levels": 4,
            "angle": math.radians(42.0),
            "length": 0.55,
            "thickness": 0.38,
            "curvature": 0.20,
            "distribution": "SCATTERED",
            "density": 0.98,
            "taper": 0.76,
        },
        "foliage": {
            "leaf_shape": "ELLIPTICAL",
            "leaf_size": 0.035,
            "density": 0.96,
            "variation": 0.15,
            "orientation": "FOLLOW_BRANCH",
            "distribution": "CLUSTERED",
            "clustering": 0.82,
        },
    },
)

CLUMP = _species(
    "clump",
    "Clump",
    "A small leafy clump close to the ground",
    "PLANT",
    {
        "structure": {
            "height": 0.42,
            "base_radius": 0.015,
            "top_radius": 0.006,
            "taper": 0.25,
            "curvature": 0.15,
            "lean_angle": math.radians(6.0),
            "irregularity": 0.10,
            "surface_detail": 0.05,
            "base_flare": 0.10,
            "crown_height": 0.34,
            "crown_width": 0.48,
            "crown_shape": "ROUND",
            "asymmetry": 0.20,
            "bark_style": "LIGHT",
        },
        "branches": {
            "count": 5,
            "levels": 2,
            "angle": math.radians(36.0),
            "length": 0.60,
            "thickness": 0.45,
            "curvature": 0.25,
            "distribution": "SCATTERED",
            "density": 0.80,
        },
        "foliage": {
            "leaf_shape": "ROUNDED",
            "leaf_size": 0.09,
            "density": 0.64,
            "variation": 0.40,
            "orientation": "WORLD_UP",
            "distribution": "CLUSTERED",
            "clustering": 0.50,
        },
        "roots": {
            "count": 3,
            "length": 0.25,
            "thickness": 0.01,
            "spread": 0.40,
            "curvature": 0.20,
            "irregularity": 0.15,
        },
    },
)

SURFACE_ROOTS = _species(
    "surface_roots",
    "Surface Roots",
    "A short stump with long surface roots and no foliage",
    "ROOTS",
    {
        "structure": {
            "height": 0.45,
            "base_radius": 0.20,
            "top_radius": 0.08,
            "taper": 0.50,
            "curvature": 0.05,
            "lean_angle": 0.0,
            "irregularity": 0.30,
            "surface_detail": 0.25,
            "base_flare": 0.70,
            "crown_height": 0.20,
            "crown_width": 0.40,
            "crown_shape": "IRREGULAR",
            "asymmetry": 0.40,
            "bark_style": "DARK",
        },
        "branches": {
            "count": 0,
            "levels": 1,
            "angle": math.radians(40.0),
            "length": 0.30,
        },
        "foliage": {
            "leaf_type": "NONE",
            "foliage_material": "DRY",
        },
        "roots": {
            "enabled": True,
            "count": 8,
            "length": 3.2,
            "thickness": 0.11,
            "spread": 0.92,
            "curvature": 0.58,
            "irregularity": 0.55,
            "root_type": "SURFACE",
        },
    },
)

PRESETS: tuple[SpeciesPreset, ...] = (
    OAK,
    BIRCH,
    MAPLE,
    POPLAR,
    PINE,
    SPRUCE,
    FIR,
    ROUND_BUSH,
    SPREADING_BUSH,
    DENSE_SHRUB,
    CLUMP,
    SURFACE_ROOTS,
)

_validate_catalog(PRESETS)

PRESET_BY_ID = {preset.id: preset for preset in PRESETS}


def presets_for_type(plant_type: str) -> tuple[SpeciesPreset, ...]:
    """Return built-in species for one plant type, in interface order."""
    return tuple(preset for preset in PRESETS if preset.plant_type == plant_type)


def get_preset(preset_id: str) -> SpeciesPreset:
    """Return a built-in species or raise ``PresetError``."""
    try:
        return PRESET_BY_ID[preset_id]
    except KeyError as exc:
        raise PresetError(f"Unknown species '{preset_id}'") from exc
