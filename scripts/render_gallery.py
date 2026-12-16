# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a Workbench gallery of FloraForge species for visual review.

Run with blender --background --python scripts/render_gallery.py
Images land in /tmp/ff-gallery.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path("/tmp/ff-gallery")
OUT.mkdir(parents=True, exist_ok=True)


def ensure_registered():
    for name in bpy.context.preferences.addons.keys():
        if name == "flora_forge" or name.endswith(".flora_forge"):
            return
    workspace = str(Path(__file__).resolve().parents[1])
    if workspace not in sys.path:
        sys.path.insert(0, workspace)
    import flora_forge

    flora_forge.register()


def look_at(camera, target):
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def frame(camera, height, width, focus_z=None):
    span = max(height, width) * 1.75 + 1.5
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = span
    camera.location = (span * 0.85, -span * 1.15, height * 0.72)
    look_at(camera, (0.0, 0.0, height * 0.46 if focus_z is None else focus_z))
    camera.data.clip_end = 800


def prepare_scene():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        if obj.type in {"MESH", "LIGHT", "CAMERA"} and not obj.get("flora_forge_managed"):
            bpy.data.objects.remove(obj, do_unlink=True)
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.image_settings.file_format = "PNG"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    if scene.world is None:
        scene.world = bpy.data.worlds.new("FloraForge Sky")
    if scene.world.node_tree is None:
        scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    if background is not None:
        background.inputs[0].default_value = (0.62, 0.75, 0.88, 1.0)
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "Review Ground"
    material = bpy.data.materials.new("Review Ground")
    material.diffuse_color = (0.34, 0.38, 0.24, 1.0)
    ground.data.materials.append(material)
    bpy.ops.object.camera_add(location=(10.0, -14.0, 6.0))
    camera = bpy.context.active_object
    scene.camera = camera
    return camera


def apply(species):
    settings = bpy.context.scene.flora_forge
    from flora_forge.core.species_presets import get_preset

    preset = get_preset(species)
    settings.plant_type = preset.plant_type
    settings.species = preset.id
    if bpy.ops.floraforge.apply_species() != {"FINISHED"}:
        raise RuntimeError(f"Could not apply {species}")
    settings.quality.mode = "FINAL"
    settings.quality.geometry_detail = 2
    settings.quality.leaf_optimization = True
    return settings, preset


def render_current(camera, name, height, width):
    frame(camera, height, width)
    bpy.context.scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print(f"WROTE {OUT / name}.png", flush=True)


def main():
    ensure_registered()
    camera = prepare_scene()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    shots = (
        "oak",
        "birch",
        "maple",
        "poplar",
        "pine",
        "spruce",
        "fir",
        "round_bush",
        "spreading_bush",
        "dense_shrub",
    )
    if argv:
        shots = tuple(name for name in shots if name in argv)
    for species in shots:
        bpy.ops.floraforge.clear()
        _settings, preset = apply(species)
        if bpy.ops.floraforge.generate() != {"FINISHED"}:
            raise RuntimeError(f"Could not generate {species}")
        render_current(
            camera,
            species,
            float(preset.structure["height"]),
            float(preset.structure["crown_width"]),
        )

    want_weeping = not argv or "weeping_autumn" in argv
    want_lineup = not argv or "lineup" in argv
    if want_weeping:
        bpy.ops.floraforge.clear()
        settings, _preset = apply("oak")
        settings.structure.crown_shape = "WEEPING"
        settings.branches.curvature = 0.85
        settings.branches.angle = math.radians(74.0)
        settings.foliage.foliage_material = "AUTUMN"
        if bpy.ops.floraforge.generate() != {"FINISHED"}:
            raise RuntimeError("Could not generate weeping oak")
        render_current(camera, "weeping_autumn", 10.0, 12.0)
    if not want_lineup:
        return

    bpy.ops.floraforge.clear()
    lineup = (
        ("round_bush", 0.0),
        ("birch", 6.0),
        ("oak", 16.0),
        ("pine", 28.0),
        ("spruce", 36.0),
        ("poplar", 44.0),
    )
    for species, x_pos in lineup:
        settings, _preset = apply(species)
        bpy.context.scene.cursor.location = (x_pos, 0.0, 0.0)
        if species == "oak":
            settings.seeds.global_seed = 12
            settings.seeds.use_subsystem_seeds = False
        if species == "pine":
            settings.roots.enabled = True
            settings.seeds.trunk_seed = 8
        if bpy.ops.floraforge.generate() != {"FINISHED"}:
            raise RuntimeError(f"Could not generate lineup {species}")
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 58
    camera.location = (22.0, -40.0, 14.0)
    look_at(camera, (22.0, 0.0, 7.0))
    bpy.context.scene.render.resolution_x = 1400
    bpy.context.scene.render.resolution_y = 560
    bpy.context.scene.render.filepath = str(OUT / "lineup.png")
    bpy.ops.render.render(write_still=True)
    print(f"WROTE {OUT / 'lineup.png'}", flush=True)


if __name__ == "__main__":
    main()
