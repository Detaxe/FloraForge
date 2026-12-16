# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""3D Viewport sidebar for FloraForge."""

import bpy
from bpy.types import Panel

from .draw import (
    draw_branches,
    draw_foliage,
    draw_generator,
    draw_presets,
    draw_quality,
    draw_roots,
    draw_structure,
)


class FloraForgePanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "FloraForge"

    @classmethod
    def poll(cls, context):
        scene = getattr(context, "scene", None)
        return scene is not None and hasattr(scene, "flora_forge")


class FLORAFORGE_PT_generator(FloraForgePanel):
    bl_label = "Generator"
    bl_idname = "VIEW3D_PT_flora_forge"
    bl_order = 0

    def draw(self, context):
        draw_generator(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_structure(FloraForgePanel):
    bl_label = "Structure"
    bl_idname = "VIEW3D_PT_flora_forge_structure"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 1
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_structure(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_branches(FloraForgePanel):
    bl_label = "Branches"
    bl_idname = "VIEW3D_PT_flora_forge_branches"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_branches(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_foliage(FloraForgePanel):
    bl_label = "Foliage"
    bl_idname = "VIEW3D_PT_flora_forge_foliage"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_foliage(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_roots(FloraForgePanel):
    bl_label = "Roots"
    bl_idname = "VIEW3D_PT_flora_forge_roots"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 4
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_roots(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_quality(FloraForgePanel):
    bl_label = "Quality"
    bl_idname = "VIEW3D_PT_flora_forge_quality"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 5
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_quality(self.layout, context.scene.flora_forge)


class FLORAFORGE_PT_presets(FloraForgePanel):
    bl_label = "Presets"
    bl_idname = "VIEW3D_PT_flora_forge_presets"
    bl_parent_id = "VIEW3D_PT_flora_forge"
    bl_order = 6
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_presets(self.layout, context.scene.flora_forge)


CLASSES = (
    FLORAFORGE_PT_generator,
    FLORAFORGE_PT_structure,
    FLORAFORGE_PT_branches,
    FLORAFORGE_PT_foliage,
    FLORAFORGE_PT_roots,
    FLORAFORGE_PT_quality,
    FLORAFORGE_PT_presets,
)
