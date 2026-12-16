# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Register and unregister FloraForge classes."""

import bpy

from .operators import CLASSES as OPERATOR_CLASSES
from .properties.plant_properties import CLASSES as PROPERTY_CLASSES
from .properties.plant_properties import FloraForgeSettings
from .ui.panels import CLASSES as PANEL_CLASSES

_scene_property_installed = False


def _safe_unregister(cls) -> None:
    try:
        bpy.utils.unregister_class(cls)
    except RuntimeError:
        pass


def register() -> None:
    """Register properties, operators, and panels."""
    global _scene_property_installed
    try:
        for cls in PROPERTY_CLASSES:
            bpy.utils.register_class(cls)
        bpy.types.Scene.flora_forge = bpy.props.PointerProperty(
            name="FloraForge",
            description="FloraForge settings stored with this scene",
            type=FloraForgeSettings,
        )
        _scene_property_installed = True
        for cls in OPERATOR_CLASSES + PANEL_CLASSES:
            bpy.utils.register_class(cls)
    except Exception:
        unregister()
        raise


def unregister() -> None:
    """Remove FloraForge from Blender without touching scene objects."""
    global _scene_property_installed
    for cls in reversed(OPERATOR_CLASSES + PANEL_CLASSES):
        _safe_unregister(cls)
    if _scene_property_installed:
        del bpy.types.Scene.flora_forge
        _scene_property_installed = False
    for cls in reversed(PROPERTY_CLASSES):
        _safe_unregister(cls)
