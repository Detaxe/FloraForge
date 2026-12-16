# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply built-in species and manage user preset files."""

from pathlib import Path

import bpy
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper, ImportHelper

from ..core.errors import PresetError
from ..core.preset_store import (
    delete_preset,
    load_preset,
    read_preset_file,
    save_preset,
    write_preset_file,
)
from ..core.settings_io import apply_settings, apply_species, capture_settings
from ..core.species_presets import get_preset
from ..preset_paths import user_preset_directory


class _FloraForgeOperator:
    @classmethod
    def poll(cls, context):
        return getattr(context, "scene", None) is not None


class FLORAFORGE_OT_apply_species(_FloraForgeOperator, Operator):
    """Copy the selected species onto the plant settings."""

    bl_idname = "floraforge.apply_species"
    bl_label = "Apply Species"
    bl_description = (
        "Copy the selected species onto the structure, branches, foliage, and roots. "
        "Seeds and quality stay as they are"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.flora_forge
        try:
            preset = get_preset(settings.species)
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if preset.plant_type != settings.plant_type:
            self.report({"ERROR"}, "Choose a species that matches the plant type, then apply it")
            return {"CANCELLED"}
        apply_species(settings, preset)
        self.report({"INFO"}, f"Applied {preset.label}")
        return {"FINISHED"}


class FLORAFORGE_OT_save_preset(_FloraForgeOperator, Operator):
    """Save the current settings, including seeds, as a user preset."""

    bl_idname = "floraforge.save_preset"
    bl_label = "Save Preset"
    bl_description = "Save the current settings, including seeds, to the user preset library"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.flora_forge
        try:
            directory = user_preset_directory(create=True)
            snapshot = capture_settings(settings)
            info = save_preset(
                directory,
                settings.preset_name,
                snapshot,
                overwrite=bool(settings.preset_overwrite),
            )
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        settings.user_preset = info.preset_id
        settings.preset_name = info.name
        self.report({"INFO"}, f"Saved preset '{info.name}'")
        return {"FINISHED"}


class FLORAFORGE_OT_load_preset(_FloraForgeOperator, Operator):
    """Replace the current settings with a saved user preset."""

    bl_idname = "floraforge.load_preset"
    bl_label = "Load Preset"
    bl_description = "Replace the current settings with the selected user preset"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.flora_forge
        preset_id = settings.user_preset
        if preset_id == "NONE":
            self.report({"ERROR"}, "Select a saved preset to load")
            return {"CANCELLED"}
        try:
            directory = user_preset_directory(create=False)
            name, data = load_preset(directory, preset_id)
            previous = capture_settings(settings)
            try:
                apply_settings(settings, data)
            except PresetError:
                apply_settings(settings, previous)
                raise
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        settings.preset_name = name
        self.report({"INFO"}, f"Loaded preset '{name}'")
        return {"FINISHED"}


class FLORAFORGE_OT_delete_preset(_FloraForgeOperator, Operator):
    """Delete the selected user preset file."""

    bl_idname = "floraforge.delete_preset"
    bl_label = "Delete Preset"
    bl_description = (
        "Delete the selected user preset file. "
        "Current plant settings stay unchanged. Undo does not restore the file"
    )
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        if context.scene.flora_forge.user_preset == "NONE":
            self.report({"ERROR"}, "Select a saved preset to delete")
            return {"CANCELLED"}
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        settings = context.scene.flora_forge
        preset_id = settings.user_preset
        if preset_id == "NONE":
            self.report({"ERROR"}, "Select a saved preset to delete")
            return {"CANCELLED"}
        try:
            delete_preset(user_preset_directory(create=False), preset_id)
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        settings.user_preset = "NONE"
        self.report({"INFO"}, "Deleted preset")
        return {"FINISHED"}


class FLORAFORGE_OT_import_preset(_FloraForgeOperator, Operator, ImportHelper):
    """Load a preset JSON file into the current settings and the user library."""

    bl_idname = "floraforge.import_preset"
    bl_label = "Import Preset"
    bl_description = "Load a preset JSON file into the current settings and copy it into the user library"
    bl_options = {"REGISTER", "UNDO"}
    filename_ext = ".json"
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        settings = context.scene.flora_forge
        try:
            name, data = read_preset_file(Path(self.filepath))
            info = save_preset(user_preset_directory(create=True), name, data, overwrite=True)
            previous = capture_settings(settings)
            try:
                apply_settings(settings, data)
            except PresetError:
                apply_settings(settings, previous)
                raise
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        settings.preset_name = info.name
        settings.user_preset = info.preset_id
        self.report({"INFO"}, f"Imported preset '{info.name}'")
        return {"FINISHED"}


class FLORAFORGE_OT_export_preset(_FloraForgeOperator, Operator, ExportHelper):
    """Write the current settings to a JSON file."""

    bl_idname = "floraforge.export_preset"
    bl_label = "Export Preset"
    bl_description = "Write the current settings to a JSON file"
    bl_options = {"REGISTER"}
    filename_ext = ".json"
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        settings = context.scene.flora_forge
        raw_name = settings.preset_name.strip()
        if raw_name == "":
            try:
                raw_name = get_preset(settings.species).label
            except PresetError:
                raw_name = "FloraForge Preset"
        path = Path(self.filepath)
        if path.suffix.lower() != ".json":
            path = path.with_suffix(path.suffix + ".json")
        try:
            write_preset_file(path, raw_name, capture_settings(settings))
        except PresetError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Exported preset '{raw_name}'")
        return {"FINISHED"}


CLASSES = (
    FLORAFORGE_OT_apply_species,
    FLORAFORGE_OT_save_preset,
    FLORAFORGE_OT_load_preset,
    FLORAFORGE_OT_delete_preset,
    FLORAFORGE_OT_import_preset,
    FLORAFORGE_OT_export_preset,
)
