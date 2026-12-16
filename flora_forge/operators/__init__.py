# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators registered by FloraForge."""

from .generate import CLASSES as GENERATE_CLASSES
from .presets import CLASSES as PRESET_CLASSES
from .seeds import CLASSES as SEED_CLASSES

CLASSES = SEED_CLASSES + GENERATE_CLASSES + PRESET_CLASSES

__all__ = ["CLASSES"]
