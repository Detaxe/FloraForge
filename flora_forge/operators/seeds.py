# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seed randomization and a full settings reset."""

import bpy
from bpy.types import Operator

from ..core.random_utils import SEED_MAX, FloraRandom
from ..core.settings_io import reset_settings

_SUBSYSTEMS = (
    ("trunk", "trunk_seed", "lock_trunk"),
    ("branches", "branch_seed", "lock_branch"),
    ("foliage", "leaf_seed", "lock_leaf"),
    ("detail", "detail_seed", "lock_detail"),
)


class _FloraForgeOperator:
    @classmethod
    def poll(cls, context):
        return getattr(context, "scene", None) is not None


class FLORAFORGE_OT_randomize_seeds(_FloraForgeOperator, Operator):
    """Assign new seeds. Locked subsystem seeds stay unchanged."""

    bl_idname = "floraforge.randomize_seeds"
    bl_label = "Randomize"
    bl_description = (
        "Assign new seeds from system entropy. "
        "Locked subsystem seeds stay unchanged. "
        "When independent seeds are off, only the global seed changes"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        seeds = context.scene.flora_forge.seeds
        entropy = FloraRandom.from_system_entropy()
        seeds.global_seed = entropy.randint(0, SEED_MAX)
        changed = ["seed"]
        locked = []
        if seeds.use_subsystem_seeds:
            for label, attr, lock_attr in _SUBSYSTEMS:
                if getattr(seeds, lock_attr):
                    locked.append(label)
                else:
                    setattr(seeds, attr, entropy.randint(0, SEED_MAX))
                    changed.append(label)
        message = "Randomized " + ", ".join(changed)
        if locked:
            message += ". Locked " + ", ".join(locked)
        self.report({"INFO"}, message)
        return {"FINISHED"}


class FLORAFORGE_OT_reset_settings(_FloraForgeOperator, Operator):
    """Restore the default oak settings and seed values."""

    bl_idname = "floraforge.reset_settings"
    bl_label = "Reset Settings"
    bl_description = "Restore the oak species, the default seeds, and preview quality"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        reset_settings(context.scene.flora_forge)
        self.report({"INFO"}, "Restored the default oak settings")
        return {"FINISHED"}


CLASSES = (
    FLORAFORGE_OT_randomize_seeds,
    FLORAFORGE_OT_reset_settings,
)
