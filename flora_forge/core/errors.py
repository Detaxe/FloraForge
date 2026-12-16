# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errors whose messages are safe to show in the Blender interface."""


class FloraForgeError(Exception):
    """Base class for expected FloraForge failures."""


class PresetError(FloraForgeError):
    """A species preset or a user preset file cannot be used."""


class SceneError(FloraForgeError):
    """A FloraForge collection or object cannot be changed safely."""
