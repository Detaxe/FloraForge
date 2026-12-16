# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate, regenerate, and clear FloraForge plants."""

import bpy
from bpy.types import Operator
from mathutils import Matrix

from ..assemble import active_generation, build_in_scene, generation_matrix, new_plant_id
from ..core.errors import FloraForgeError
from ..core.plant_generator import generate_plant
from ..core.scene_manager import clear_generated
from ..core.settings_io import capture_settings


class _FloraForgeOperator:
    @classmethod
    def poll(cls, context):
        return getattr(context, "scene", None) is not None


def _matrix_at_cursor(context) -> Matrix:
    matrix = Matrix.Identity(4)
    matrix.translation = context.scene.cursor.location
    return matrix


def _generate(operator, context, *, replace_generation: str | None, matrix) -> set[str]:
    settings = context.scene.flora_forge
    try:
        model = generate_plant(capture_settings(settings))
    except (FloraForgeError, ValueError) as exc:
        operator.report({"ERROR"}, str(exc))
        return {"CANCELLED"}
    generation_id = new_plant_id()
    try:
        created = build_in_scene(
            context.scene,
            model,
            generation_id=generation_id,
            matrix=matrix,
        )
    except Exception as exc:
        clear_generated(context.scene, generation_id=generation_id)
        operator.report({"ERROR"}, str(exc))
        return {"CANCELLED"}
    if replace_generation not in (None, generation_id):
        clear_generated(context.scene, generation_id=replace_generation)
    trunk = created["trunk"]
    view_layer = context.view_layer
    if view_layer is not None:
        view_layer.objects.active = trunk
        try:
            trunk.select_set(True)
        except RuntimeError:
            pass
    parts = [f"{model.stats['branch_limbs']} branches"]
    if model.stats["leaf_count"]:
        parts.append(f"{model.stats['leaf_count']} leaves")
    if model.stats["root_limbs"]:
        parts.append(f"{model.stats['root_limbs']} roots")
    operator.report({"INFO"}, "Generated " + ", ".join(parts))
    return {"FINISHED"}


class FLORAFORGE_OT_generate(_FloraForgeOperator, Operator):
    """Add a plant at the 3D cursor from the current settings."""

    bl_idname = "floraforge.generate"
    bl_label = "Generate"
    bl_description = "Add a plant at the 3D cursor. Existing FloraForge plants stay in the scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _generate(self, context, replace_generation=None, matrix=_matrix_at_cursor(context))


class FLORAFORGE_OT_regenerate(_FloraForgeOperator, Operator):
    """Rebuild the active FloraForge plant from the current settings."""

    bl_idname = "floraforge.regenerate"
    bl_label = "Regenerate"
    bl_description = (
        "Rebuild the active FloraForge plant in place. "
        "Other FloraForge plants and user objects stay"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        generation_id = active_generation(context.scene)
        matrix = None
        if generation_id is not None:
            matrix = generation_matrix(context.scene, generation_id)
        if matrix is None:
            matrix = _matrix_at_cursor(context)
            generation_id = None
        return _generate(self, context, replace_generation=generation_id, matrix=matrix)


class FLORAFORGE_OT_clear(_FloraForgeOperator, Operator):
    """Remove every FloraForge plant from the scene."""

    bl_idname = "floraforge.clear"
    bl_label = "Clear"
    bl_description = "Remove FloraForge plants. Objects outside the FloraForge collection are kept"
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        result = clear_generated(context.scene)
        self.report({"INFO"}, f"Removed {result.removed_objects} FloraForge objects")
        return {"FINISHED"}


CLASSES = (
    FLORAFORGE_OT_generate,
    FLORAFORGE_OT_regenerate,
    FLORAFORGE_OT_clear,
)
