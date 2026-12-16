# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Property groups stored on each scene.

Defaults and limits come from ``core.schema`` so the interface, preset files,
and species catalog cannot drift apart. Annotations are live property objects.
This module must not enable postponed annotation evaluation.
"""

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import PropertyGroup

from ..core.schema import (
    BRANCH_FIELDS,
    FOLIAGE_FIELDS,
    PLANT_TYPE_FIELD,
    QUALITY_FIELDS,
    ROOT_FIELDS,
    SEED_FIELDS,
    STRUCTURE_FIELDS,
    enum_items,
    field_map,
)
from ..core.errors import PresetError
from ..core.species_presets import PRESETS, get_preset, presets_for_type
from ..preset_paths import list_user_presets

_BRANCHES = field_map(BRANCH_FIELDS)
_FOLIAGE = field_map(FOLIAGE_FIELDS)
_QUALITY = field_map(QUALITY_FIELDS)
_ROOTS = field_map(ROOT_FIELDS)
_SEEDS = field_map(SEED_FIELDS)
_STRUCTURE = field_map(STRUCTURE_FIELDS)

_DISTANCE = {"unit": "LENGTH", "subtype": "DISTANCE"}
_ANGLE = {"unit": "ROTATION", "subtype": "ANGLE"}


def _float_prop(spec, **extra):
    if "subtype" not in extra and spec.minimum == 0.0 and spec.maximum == 1.0:
        extra["subtype"] = "FACTOR"
    return FloatProperty(
        name=spec.label,
        description=spec.description,
        default=spec.default,
        min=spec.minimum,
        max=spec.maximum,
        **extra,
    )


def _int_prop(spec, **extra):
    return IntProperty(
        name=spec.label,
        description=spec.description,
        default=int(spec.default),
        min=int(spec.minimum),
        max=int(spec.maximum),
        **extra,
    )


def _bool_prop(spec):
    return BoolProperty(
        name=spec.label,
        description=spec.description,
        default=bool(spec.default),
    )


def _enum_prop(spec):
    return EnumProperty(
        name=spec.label,
        description=spec.description,
        items=enum_items(spec),
        default=spec.default,
    )


def _species_items(self, context):
    """Every species stays in the enum.

    Filtering the items by plant type makes the stored species invalid for a
    moment and Blender 5.3 logs a warning. The plant-type update moves the
    selection onto a species of the new type instead.
    """
    del self, context
    return [
        (preset.id, preset.label, f"{preset.plant_type}: {preset.description}")
        for preset in PRESETS
    ]


def _update_plant_type(self, context):
    del context
    if getattr(_update_plant_type, "guard", False):
        return
    presets = presets_for_type(self.plant_type)
    if not presets or self.species in {preset.id for preset in presets}:
        return
    _update_plant_type.guard = True
    _update_species.guard = True
    try:
        self.species = presets[0].id
    finally:
        _update_plant_type.guard = False
        _update_species.guard = False


def _update_species(self, context):
    del context
    if getattr(_update_species, "guard", False):
        return
    try:
        preset = get_preset(self.species)
    except PresetError:
        return
    if preset.plant_type == self.plant_type:
        return
    _update_plant_type.guard = True
    _update_species.guard = True
    try:
        self.plant_type = preset.plant_type
    finally:
        _update_plant_type.guard = False
        _update_species.guard = False


def _user_preset_items(self, context):
    del self, context
    items = [("NONE", "No Saved Presets", "Save or import a preset to list it here")]
    try:
        infos = list_user_presets()
    except Exception as exc:
        message = str(exc).strip() or exc.__class__.__name__
        items[0] = ("NONE", "No Saved Presets", message[:180])
        return items
    for info in infos:
        if info.error:
            items.append((info.preset_id, f"{info.name} (unreadable)", info.error))
        else:
            items.append((info.preset_id, info.name, "Saved FloraForge preset"))
    return items


class FloraForgeSeeds(PropertyGroup):
    """Global seed, subsystem seeds, and their locks."""

    global_seed: _int_prop(_SEEDS["global_seed"])
    use_subsystem_seeds: _bool_prop(_SEEDS["use_subsystem_seeds"])
    trunk_seed: _int_prop(_SEEDS["trunk_seed"])
    lock_trunk: _bool_prop(_SEEDS["lock_trunk"])
    branch_seed: _int_prop(_SEEDS["branch_seed"])
    lock_branch: _bool_prop(_SEEDS["lock_branch"])
    leaf_seed: _int_prop(_SEEDS["leaf_seed"])
    lock_leaf: _bool_prop(_SEEDS["lock_leaf"])
    detail_seed: _int_prop(_SEEDS["detail_seed"])
    lock_detail: _bool_prop(_SEEDS["lock_detail"])


class FloraForgeStructure(PropertyGroup):
    """Trunk and crown parameters."""

    height: _float_prop(_STRUCTURE["height"], soft_max=30.0, **_DISTANCE)
    base_radius: _float_prop(_STRUCTURE["base_radius"], soft_max=1.5, **_DISTANCE)
    top_radius: _float_prop(_STRUCTURE["top_radius"], soft_max=0.6, **_DISTANCE)
    taper: _float_prop(_STRUCTURE["taper"])
    curvature: _float_prop(_STRUCTURE["curvature"])
    lean_angle: _float_prop(_STRUCTURE["lean_angle"], **_ANGLE)
    irregularity: _float_prop(_STRUCTURE["irregularity"])
    surface_detail: _float_prop(_STRUCTURE["surface_detail"])
    base_flare: _float_prop(_STRUCTURE["base_flare"])
    crown_height: _float_prop(_STRUCTURE["crown_height"], soft_max=24.0, **_DISTANCE)
    crown_width: _float_prop(_STRUCTURE["crown_width"], soft_max=24.0, **_DISTANCE)
    crown_shape: _enum_prop(_STRUCTURE["crown_shape"])
    asymmetry: _float_prop(_STRUCTURE["asymmetry"])
    bark_style: _enum_prop(_STRUCTURE["bark_style"])


class FloraForgeBranches(PropertyGroup):
    """Branch hierarchy parameters."""

    count: _int_prop(_BRANCHES["count"], soft_max=24)
    levels: _int_prop(_BRANCHES["levels"])
    angle: _float_prop(_BRANCHES["angle"], **_ANGLE)
    length: _float_prop(_BRANCHES["length"])
    thickness: _float_prop(_BRANCHES["thickness"])
    curvature: _float_prop(_BRANCHES["curvature"])
    distribution: _enum_prop(_BRANCHES["distribution"])
    density: _float_prop(_BRANCHES["density"])
    taper: _float_prop(_BRANCHES["taper"])


class FloraForgeFoliage(PropertyGroup):
    """Leaf and needle parameters."""

    leaf_type: _enum_prop(_FOLIAGE["leaf_type"])
    leaf_shape: _enum_prop(_FOLIAGE["leaf_shape"])
    leaf_size: _float_prop(_FOLIAGE["leaf_size"], soft_max=0.25, **_DISTANCE)
    density: _float_prop(_FOLIAGE["density"])
    variation: _float_prop(_FOLIAGE["variation"])
    orientation: _enum_prop(_FOLIAGE["orientation"])
    distribution: _enum_prop(_FOLIAGE["distribution"])
    clustering: _float_prop(_FOLIAGE["clustering"])
    color_variation: _float_prop(_FOLIAGE["color_variation"])
    foliage_material: _enum_prop(_FOLIAGE["foliage_material"])
    needle_grouping: _enum_prop(_FOLIAGE["needle_grouping"])
    needles_per_cluster: _int_prop(_FOLIAGE["needles_per_cluster"])


class FloraForgeRoots(PropertyGroup):
    """Optional root system parameters."""

    enabled: _bool_prop(_ROOTS["enabled"])
    count: _int_prop(_ROOTS["count"], soft_max=12)
    length: _float_prop(_ROOTS["length"], soft_max=12.0, **_DISTANCE)
    thickness: _float_prop(_ROOTS["thickness"], soft_max=0.4, **_DISTANCE)
    spread: _float_prop(_ROOTS["spread"])
    curvature: _float_prop(_ROOTS["curvature"])
    irregularity: _float_prop(_ROOTS["irregularity"])
    root_type: _enum_prop(_ROOTS["root_type"])


class FloraForgeQuality(PropertyGroup):
    """Preview and final mesh budgets."""

    mode: _enum_prop(_QUALITY["mode"])
    geometry_detail: _int_prop(_QUALITY["geometry_detail"])
    leaf_optimization: _bool_prop(_QUALITY["leaf_optimization"])


class FloraForgeSettings(PropertyGroup):
    """All FloraForge settings for one scene."""

    plant_type: EnumProperty(
        name=PLANT_TYPE_FIELD.label,
        description=PLANT_TYPE_FIELD.description,
        items=enum_items(PLANT_TYPE_FIELD),
        default=PLANT_TYPE_FIELD.default,
        update=_update_plant_type,
    )
    species: EnumProperty(
        name="Species",
        description="Built-in species preset. Apply Species copies it onto the settings below",
        items=_species_items,
        default=0,
        update=_update_species,
    )
    seeds: PointerProperty(type=FloraForgeSeeds)
    structure: PointerProperty(type=FloraForgeStructure)
    branches: PointerProperty(type=FloraForgeBranches)
    foliage: PointerProperty(type=FloraForgeFoliage)
    roots: PointerProperty(type=FloraForgeRoots)
    quality: PointerProperty(type=FloraForgeQuality)
    preset_name: StringProperty(
        name="Preset Name",
        description="Name used by Save Preset and as the default name for Export",
        default="",
        maxlen=64,
    )
    preset_overwrite: BoolProperty(
        name="Overwrite",
        description="Replace an existing user preset that uses the same name",
        default=False,
    )
    user_preset: EnumProperty(
        name="User Preset",
        description="A preset saved in Blender's FloraForge user folder",
        items=_user_preset_items,
        default=0,
    )


CLASSES = (
    FloraForgeSeeds,
    FloraForgeStructure,
    FloraForgeBranches,
    FloraForgeFoliage,
    FloraForgeRoots,
    FloraForgeQuality,
    FloraForgeSettings,
)
