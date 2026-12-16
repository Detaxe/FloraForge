# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read and write FloraForge settings without importing Blender.

The same functions drive user presets and the property groups on a scene.
Unknown keys are ignored so a preset written by a newer FloraForge can still
open. Missing keys fall back to the schema default so an older preset gains
new parameters instead of failing.
"""

from __future__ import annotations

from .errors import PresetError
from .schema import GROUPS, PLANT_TYPE_FIELD, FieldSpec
from .species_presets import SpeciesPreset, get_preset


def _normalize_group(raw: object, fields: tuple[FieldSpec, ...]) -> dict[str, object]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise PresetError("A settings group must be an object")
    normalized: dict[str, object] = {}
    for field in fields:
        if field.name in raw:
            normalized[field.name] = field.coerce(raw[field.name])
        else:
            normalized[field.name] = field.default
    return normalized


def validate_settings(data: object) -> dict:
    """Return a complete settings dictionary or raise ``PresetError``."""
    if not isinstance(data, dict):
        raise PresetError("Settings must be an object")
    if "plant_type" not in data or "species" not in data:
        raise PresetError("Preset is missing the plant type or species")

    plant_type = PLANT_TYPE_FIELD.coerce(data["plant_type"])
    species_id = data["species"]
    if not isinstance(species_id, str) or species_id == "":
        raise PresetError("Species must be a name")
    preset = get_preset(species_id)
    if preset.plant_type != plant_type:
        raise PresetError(f"{preset.label} does not belong to the selected plant type")

    normalized: dict = {
        "plant_type": plant_type,
        "species": preset.id,
    }
    raw_groups = {name: data.get(name) for name, _fields in GROUPS}
    for name, fields in GROUPS:
        normalized[name] = _normalize_group(raw_groups[name], fields)
    return normalized


def default_settings() -> dict:
    """Settings for a fresh scene: the oak species, default seeds, preview quality."""
    oak = get_preset("oak")
    return validate_settings(
        {
            "plant_type": oak.plant_type,
            "species": oak.id,
            "structure": dict(oak.structure),
            "branches": dict(oak.branches),
            "foliage": dict(oak.foliage),
            "roots": dict(oak.roots),
        }
    )


def capture_settings(settings) -> dict:
    """Read a property group, or any object with the same attributes, into a dict."""
    data = {
        "plant_type": settings.plant_type,
        "species": settings.species,
    }
    for name, fields in GROUPS:
        group = getattr(settings, name)
        data[name] = {field.name: getattr(group, field.name) for field in fields}
    return validate_settings(data)


def apply_settings(settings, data: object) -> None:
    """Validate ``data``, then copy it onto ``settings``.

    Plant type is assigned before species. Changing the plant type may reset
    the species to the first entry of that type; the requested species is
    assigned immediately afterward.
    """
    normalized = validate_settings(data)
    settings.plant_type = normalized["plant_type"]
    settings.species = normalized["species"]
    for name, fields in GROUPS:
        group = getattr(settings, name)
        values = normalized[name]
        for field in fields:
            setattr(group, field.name, values[field.name])


def apply_species(settings, preset: SpeciesPreset) -> None:
    """Copy one built-in species onto structure, branches, foliage, and roots.

    Seeds and quality are left untouched.
    """
    settings.plant_type = preset.plant_type
    settings.species = preset.id
    for name, fields in (
        ("structure", preset.structure),
        ("branches", preset.branches),
        ("foliage", preset.foliage),
        ("roots", preset.roots),
    ):
        group = getattr(settings, name)
        for field_name, value in fields.items():
            setattr(group, field_name, value)


def reset_settings(settings) -> None:
    """Restore oak, the default seeds, and preview quality."""
    apply_settings(settings, default_settings())
    settings.preset_name = ""
    settings.preset_overwrite = False
    settings.user_preset = "NONE"
