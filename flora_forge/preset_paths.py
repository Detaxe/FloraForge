# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate the writable preset directory Blender gives this extension."""

from pathlib import Path

from .core.errors import PresetError
from .core.preset_store import list_presets
from .runtime import addon_package


def user_preset_directory(*, create: bool) -> Path:
    """Return the user preset directory for the installed extension."""
    import bpy

    try:
        raw = bpy.utils.extension_path_user(addon_package(), path="presets", create=create)
    except ValueError as exc:
        raise PresetError(
            "FloraForge presets need the add-on installed as a Blender extension"
        ) from exc
    if not raw:
        raise PresetError("FloraForge could not open its user preset folder")
    return Path(raw)


def list_user_presets():
    """List presets saved for this installation."""
    directory = user_preset_directory(create=False)
    if not directory.exists():
        return []
    return list_presets(directory)
