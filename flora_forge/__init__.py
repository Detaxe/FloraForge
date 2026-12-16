# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""FloraForge, a procedural vegetation extension for Blender.

The manifest in ``blender_manifest.toml`` is the extension metadata. This
module exposes ``register`` and ``unregister`` and the add-on preferences.
"""

try:
    import bpy
except ImportError:  # Allows the pure core to be imported outside Blender.
    bpy = None

from .runtime import ADDON_VERSION

if bpy is not None:
    from bpy.types import AddonPreferences

    class FloraForgePreferences(AddonPreferences):
        """Preferences entry for the installed extension."""

        bl_idname = __package__

        def draw(self, context):
            del context
            layout = self.layout
            layout.label(text=f"FloraForge {ADDON_VERSION}")
            layout.label(text="Settings are stored on each scene.")
            layout.label(text="Generated objects will be created in FloraForge_Generated.")
            try:
                from .preset_paths import user_preset_directory

                directory = user_preset_directory(create=False)
            except Exception as exc:
                from .core.errors import PresetError

                if isinstance(exc, PresetError):
                    layout.label(text=str(exc))
                else:
                    raise
            else:
                layout.label(text=str(directory))

    def register():
        from . import addon

        bpy.utils.register_class(FloraForgePreferences)
        try:
            addon.register()
        except Exception:
            bpy.utils.unregister_class(FloraForgePreferences)
            raise

    def unregister():
        from . import addon

        addon.unregister()
        bpy.utils.unregister_class(FloraForgePreferences)

else:

    def register():
        raise RuntimeError("FloraForge can only be registered inside Blender")

    def unregister():
        raise RuntimeError("FloraForge can only be unregistered inside Blender")
