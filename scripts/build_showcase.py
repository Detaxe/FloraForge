# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the public FloraForge showcase scene.

    blender --background --python scripts/build_showcase.py

The ground, camera, and sun are ordinary scene objects. Only the plants are
FloraForge objects, so Clear leaves the set dressing in place.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

DESTINATION = Path(__file__).resolve().parents[1] / "examples" / "floraforge_showcase.blend"


def ensure_registered():
    for name in bpy.context.preferences.addons.keys():
        if name == "flora_forge" or name.endswith(".flora_forge"):
            return
    workspace = str(Path(__file__).resolve().parents[1])
    if workspace not in sys.path:
        sys.path.insert(0, workspace)
    import flora_forge

    flora_forge.register()


def prepare_scene():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    if scene.world is None:
        scene.world = bpy.data.worlds.new("FloraForge Sky")
    if scene.world.node_tree is None:
        scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    if background is not None:
        background.inputs[0].default_value = (0.55, 0.70, 0.86, 1.0)
        background.inputs[1].default_value = 0.8

    bpy.ops.mesh.primitive_plane_add(size=180, location=(40.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "Showcase Ground"
    material = bpy.data.materials.new("Showcase Ground")
    material.diffuse_color = (0.30, 0.34, 0.20, 1.0)
    ground.data.materials.append(material)

    bpy.ops.object.light_add(type="SUN", location=(0.0, 0.0, 30.0))
    sun = bpy.context.active_object
    sun.name = "Showcase Sun"
    sun.data.energy = 3.5
    sun.rotation_euler = (math.radians(48.0), math.radians(8.0), math.radians(-35.0))

    bpy.ops.object.camera_add(location=(42.0, -62.0, 16.0))
    camera = bpy.context.active_object
    camera.name = "Showcase Camera"
    camera.data.lens = 40
    camera.data.clip_end = 500
    direction = Vector((36.0, 0.0, 6.5)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera


def apply(species):
    from flora_forge.core.species_presets import get_preset

    settings = bpy.context.scene.flora_forge
    preset = get_preset(species)
    settings.plant_type = preset.plant_type
    settings.species = preset.id
    if bpy.ops.floraforge.apply_species() != {"FINISHED"}:
        raise RuntimeError(species)
    settings.quality.mode = "FINAL"
    settings.quality.geometry_detail = 2
    settings.quality.leaf_optimization = True
    return settings, preset


def main():
    ensure_registered()
    prepare_scene()
    # species, extra spacing, tweaks applied after the preset.
    lineup = (
        ("round_bush", 1.2, {}),
        ("spreading_bush", 1.6, {}),
        ("dense_shrub", 2.2, {}),
        ("birch", 4.0, {"trunk_seed": 17}),
        ("oak", 7.5, {}),
        ("maple", 7.0, {"foliage_material": "AUTUMN", "global_seed": 23, "independent": False}),
        ("pine", 6.0, {"roots": True, "trunk_seed": 9}),
        ("spruce", 5.0, {"branch_seed": 41}),
        ("fir", 5.5, {}),
        ("poplar", 4.5, {}),
    )
    cursor_x = 0.0
    for species, gap, tweaks in lineup:
        settings, preset = apply(species)
        if tweaks.get("independent") is False:
            settings.seeds.use_subsystem_seeds = False
            settings.seeds.global_seed = int(tweaks.get("global_seed", 1))
        if "trunk_seed" in tweaks:
            settings.seeds.trunk_seed = tweaks["trunk_seed"]
        if "branch_seed" in tweaks:
            settings.seeds.branch_seed = tweaks["branch_seed"]
        if tweaks.get("roots"):
            settings.roots.enabled = True
        if "foliage_material" in tweaks:
            settings.foliage.foliage_material = tweaks["foliage_material"]
        bpy.context.scene.cursor.location = (cursor_x, 0.0, 0.0)
        if bpy.ops.floraforge.generate() != {"FINISHED"}:
            raise RuntimeError(f"Could not generate {species}")
        cursor_x += float(preset.structure["crown_width"]) * 0.62 + gap

    settings, _preset = apply("oak")
    settings.structure.crown_shape = "WEEPING"
    settings.branches.curvature = 0.85
    settings.branches.angle = math.radians(74.0)
    settings.foliage.foliage_material = "AUTUMN"
    settings.seeds.trunk_seed = 5
    settings.seeds.branch_seed = 8
    bpy.context.scene.cursor.location = (cursor_x + 2.0, -3.0, 0.0)
    if bpy.ops.floraforge.generate() != {"FINISHED"}:
        raise RuntimeError("Could not generate the weeping tree")

    settings, _preset = apply("surface_roots")
    bpy.context.scene.cursor.location = (6.0, 5.5, 0.0)
    if bpy.ops.floraforge.generate() != {"FINISHED"}:
        raise RuntimeError("Could not generate surface roots")

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(DESTINATION))
    managed = sum(1 for obj in bpy.data.objects if obj.get("flora_forge_managed"))
    print(f"WROTE {DESTINATION} objects={managed}", flush=True)


if __name__ == "__main__":
    main()
