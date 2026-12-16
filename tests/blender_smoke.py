# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Register FloraForge inside Blender and exercise the interface and scene rules.

Run with:
    blender --background --python tests/blender_smoke.py -- /path/to/blender
"""

import json
import sys
import tempfile
import traceback
from pathlib import Path

import bpy

EXPECTED_SEED = 24601
EXPECTED_TRUNK_SEED = 13579
EXPECTED_SPECIES = "maple"
EXPECTED_HEIGHT = 9.0
PANEL_IDS = (
    "VIEW3D_PT_flora_forge",
    "VIEW3D_PT_flora_forge_structure",
    "VIEW3D_PT_flora_forge_branches",
    "VIEW3D_PT_flora_forge_foliage",
    "VIEW3D_PT_flora_forge_roots",
    "VIEW3D_PT_flora_forge_quality",
    "VIEW3D_PT_flora_forge_presets",
)
OPERATOR_IDS = (
    "apply_species",
    "generate",
    "regenerate",
    "clear",
    "randomize_seeds",
    "reset_settings",
    "save_preset",
    "load_preset",
    "delete_preset",
    "import_preset",
    "export_preset",
)


def fail(message):
    raise AssertionError(message)


def check(condition, message):
    if not condition:
        fail(message)


def cancelled(operation):
    """True when an operator stops and reports an error.

    Blender raises ``RuntimeError`` for an operator that reports an error when
    it is called from Python. A quiet cancel returns ``{'CANCELLED'}``.
    """
    try:
        result = operation()
    except RuntimeError:
        return True
    return result == {"CANCELLED"}


def addon_module():
    for name in bpy.context.preferences.addons.keys():
        if name == "flora_forge" or name.endswith(".flora_forge"):
            return name
    enabled = list(bpy.context.preferences.addons.keys())
    fail(f"FloraForge is not enabled. Enabled add-ons: {enabled}")


def import_submodule(package, suffix):
    import importlib

    return importlib.import_module(f"{package}.{suffix}")


def assert_interface(package):
    check(bpy.context.screen is not None, "Background Blender has no screen")
    areas = [area.type for area in bpy.context.screen.areas]
    check("VIEW_3D" in areas, f"No 3D Viewport in the default screen: {areas}")
    area = next(item for item in bpy.context.screen.areas if item.type == "VIEW_3D")
    regions = [region.type for region in area.regions]
    check("UI" in regions, f"No sidebar region in the 3D Viewport: {regions}")

    parent = getattr(bpy.types, PANEL_IDS[0])
    check(parent.bl_category == "FloraForge", parent.bl_category)
    check(parent.bl_label == "Generator", parent.bl_label)
    with bpy.context.temp_override(area=area, region=next(region for region in area.regions if region.type == "UI")):
        for panel_id in PANEL_IDS:
            panel = getattr(bpy.types, panel_id)
            check(panel.bl_space_type == "VIEW_3D", panel_id)
            check(panel.bl_region_type == "UI", panel_id)
            check(panel.poll(bpy.context), f"{panel_id} poll failed")
        for panel_id in PANEL_IDS[1:]:
            panel = getattr(bpy.types, panel_id)
            check(panel.bl_parent_id == PANEL_IDS[0], panel_id)
            check("DEFAULT_CLOSED" in panel.bl_options, panel_id)

    floraforge = bpy.ops.floraforge
    for operator_id in OPERATOR_IDS:
        check(hasattr(floraforge, operator_id), operator_id)

    preferences = bpy.context.preferences.addons[package].preferences
    # The instance RNA value of bl_idname is not the package string in Blender 5.3.
    # The class attribute is what registration uses.
    check(preferences.__class__.bl_idname == package, repr(preferences.__class__.bl_idname))


def assert_schema_defaults(package):
    schema = import_submodule(package, "core.schema")
    settings = bpy.context.scene.flora_forge
    groups = {
        "structure": (settings.structure, schema.STRUCTURE_FIELDS),
        "branches": (settings.branches, schema.BRANCH_FIELDS),
        "foliage": (settings.foliage, schema.FOLIAGE_FIELDS),
        "roots": (settings.roots, schema.ROOT_FIELDS),
        "quality": (settings.quality, schema.QUALITY_FIELDS),
        "seeds": (settings.seeds, schema.SEED_FIELDS),
    }
    for group_name, (group, fields) in groups.items():
        for field in fields:
            current = getattr(group, field.name)
            default = group.bl_rna.properties[field.name].default
            if field.kind == "float":
                check(abs(current - field.default) < 1e-5, f"{group_name}.{field.name} value")
                check(abs(default - field.default) < 1e-5, f"{group_name}.{field.name} default")
            else:
                check(current == field.default, f"{group_name}.{field.name} value {current}")
                check(default == field.default, f"{group_name}.{field.name} default {default}")


def assert_species_and_seeds():
    settings = bpy.context.scene.flora_forge
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply oak")
    settings.plant_type = "CONIFEROUS"
    check(settings.species == "pine", f"Species after switching type: {settings.species}")
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply pine")
    check(abs(settings.structure.height - 16.0) < 1e-4, settings.structure.height)
    check(settings.foliage.leaf_type == "NEEDLE", settings.foliage.leaf_type)
    check(settings.branches.distribution == "WHORLED", settings.branches.distribution)
    settings.seeds.global_seed = 42
    settings.quality.mode = "FINAL"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Reapply pine")
    check(settings.seeds.global_seed == 42, "Apply changed the seed")
    check(settings.quality.mode == "FINAL", "Apply changed quality")

    settings.plant_type = "DECIDUOUS"
    check(settings.species == "oak", settings.species)
    settings.species = "birch"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply birch")
    check(abs(settings.structure.height - 14.0) < 1e-4, settings.structure.height)
    check(settings.structure.bark_style == "LIGHT", settings.structure.bark_style)
    check(settings.structure.crown_shape == "OVAL", settings.structure.crown_shape)

    settings.seeds.use_subsystem_seeds = False
    settings.seeds.trunk_seed = 12345
    check(bpy.ops.floraforge.randomize_seeds() == {"FINISHED"}, "Randomize derived")
    check(settings.seeds.trunk_seed == 12345, "Derived mode changed a subsystem seed")
    check(settings.seeds.global_seed != 42, "Randomize did not change the global seed")

    settings.seeds.use_subsystem_seeds = True
    settings.seeds.lock_trunk = True
    settings.seeds.trunk_seed = 222
    before = settings.seeds.global_seed
    check(bpy.ops.floraforge.randomize_seeds() == {"FINISHED"}, "Randomize locked")
    check(settings.seeds.trunk_seed == 222, "Locked trunk seed changed")
    if settings.seeds.global_seed == before:
        check(bpy.ops.floraforge.randomize_seeds() == {"FINISHED"}, "Randomize retry")
    check(settings.seeds.global_seed != before, "Global seed stayed unchanged twice")
    check(settings.seeds.trunk_seed == 222, "Retry changed the locked seed")

    settings.species = "maple"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply maple")
    check(abs(settings.structure.height - EXPECTED_HEIGHT) < 1e-4, settings.structure.height)
    settings.seeds.global_seed = EXPECTED_SEED
    settings.seeds.trunk_seed = EXPECTED_TRUNK_SEED
    settings.seeds.lock_branch = True

    check(bpy.ops.floraforge.reset_settings() == {"FINISHED"}, "Reset")
    check(settings.species == "oak", settings.species)
    check(abs(settings.structure.height - 10.0) < 1e-4, settings.structure.height)
    check(settings.seeds.global_seed == 1, settings.seeds.global_seed)
    settings.species = "maple"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply maple again")
    settings.seeds.global_seed = EXPECTED_SEED
    settings.seeds.trunk_seed = EXPECTED_TRUNK_SEED
    settings.seeds.use_subsystem_seeds = True
    settings.seeds.lock_branch = True


def assert_presets():
    settings = bpy.context.scene.flora_forge
    settings.preset_name = "   "
    check(cancelled(bpy.ops.floraforge.save_preset), "Blank preset name was accepted")
    settings.preset_name = "Market Oak"
    settings.preset_overwrite = False
    check(bpy.ops.floraforge.save_preset() == {"FINISHED"}, "Save preset")
    check(settings.user_preset == "market_oak", settings.user_preset)
    settings.structure.height = 3.0
    check(cancelled(bpy.ops.floraforge.save_preset), "Overwrite was not required")
    check(bpy.ops.floraforge.load_preset() == {"FINISHED"}, "Load preset")
    check(abs(settings.structure.height - EXPECTED_HEIGHT) < 1e-4, settings.structure.height)
    check(settings.seeds.global_seed == EXPECTED_SEED, settings.seeds.global_seed)

    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "exported.json"
        check(
            bpy.ops.floraforge.export_preset("EXEC_DEFAULT", filepath=str(path)) == {"FINISHED"},
            "Export preset",
        )
        document = json.loads(path.read_text(encoding="utf-8"))
        check(document["format"] == "floraforge-preset", document["format"])
        check(document["settings"]["species"] == "maple", document["settings"]["species"])
        settings.structure.height = 4.0
        settings.user_preset = "NONE"
        check(
            bpy.ops.floraforge.import_preset("EXEC_DEFAULT", filepath=str(path)) == {"FINISHED"},
            "Import preset",
        )
        check(abs(settings.structure.height - EXPECTED_HEIGHT) < 1e-4, settings.structure.height)
        check(settings.user_preset == "market_oak", settings.user_preset)

    check(bpy.ops.floraforge.delete_preset("EXEC_DEFAULT") == {"FINISHED"}, "Delete preset")
    check(settings.user_preset == "NONE", settings.user_preset)
    check(cancelled(bpy.ops.floraforge.load_preset), "Load after delete was accepted")


def assert_scene_rules(package):
    scene_manager = import_submodule(package, "core.scene_manager")
    identifiers = import_submodule(package, "core.identifiers")
    scene = bpy.context.scene
    camera_name = bpy.data.objects["Camera"].name if "Camera" in bpy.data.objects else None
    light_name = bpy.data.objects["Light"].name if "Light" in bpy.data.objects else None

    user_collection = bpy.data.collections.new(identifiers.ROOT_COLLECTION_NAME)
    scene.collection.children.link(user_collection)
    user_marker = bpy.data.objects.new("UserMarker", None)
    user_collection.objects.link(user_marker)

    hierarchy = scene_manager.ensure_hierarchy(scene)
    check(hierarchy.root != user_collection, "FloraForge reused a user collection")
    check(bool(hierarchy.root.get(identifiers.MANAGED)), "Root is not marked")
    again = scene_manager.ensure_hierarchy(scene)
    check(again.root == hierarchy.root, "ensure_hierarchy created a second root")
    for role in identifiers.CHILD_ROLES:
        check(hierarchy.roles[role].get(identifiers.ROLE) == role, role)

    generation = scene_manager.new_generation_id()
    trunk_mesh = bpy.data.meshes.new("FFTrunk")
    trunk = bpy.data.objects.new("FFTrunk", trunk_mesh)
    hierarchy.roles["trunk"].objects.link(trunk)
    scene_manager.tag_object(trunk, role="trunk", generation_id=generation)
    scene_manager.tag_datablock(trunk_mesh, generation_id=generation)

    visitor_mesh = bpy.data.meshes.new("VisitorMesh")
    visitor = bpy.data.objects.new("Visitor", visitor_mesh)
    hierarchy.roles["trunk"].objects.link(visitor)

    shared = bpy.data.meshes.new("SharedMesh")
    scene_manager.tag_datablock(shared, generation_id=generation)
    owned = bpy.data.objects.new("OwnedShared", shared)
    hierarchy.roles["branches"].objects.link(owned)
    scene_manager.tag_object(owned, role="branches", generation_id=generation)
    keeper = bpy.data.objects.new("KeeperShared", shared)
    scene.collection.objects.link(keeper)

    outside_mesh = bpy.data.meshes.new("OutsideMesh")
    scene_manager.tag_datablock(outside_mesh, generation_id=generation)
    outside = bpy.data.objects.new("Outside", outside_mesh)
    hierarchy.roles["foliage"].objects.link(outside)
    scene.collection.objects.link(outside)
    scene_manager.tag_object(outside, role="foliage", generation_id=generation)

    curve = bpy.data.curves.new("FFCurve", type="CURVE")
    curve_object = bpy.data.objects.new("FFCurve", curve)
    hierarchy.roles["details"].objects.link(curve_object)
    scene_manager.tag_object(curve_object, role="details", generation_id=generation)
    scene_manager.tag_datablock(curve, generation_id=generation)

    partial = scene_manager.clear_generated(scene, roles=("foliage",))
    check(partial.removed_objects == 0, f"Linked-out foliage was removed: {partial}")
    check(bpy.data.objects.get("FFTrunk") is not None, "Partial clear removed the trunk")
    check(bpy.data.objects.get("Outside") is not None, "Partial clear removed a linked-out object")

    full = scene_manager.clear_generated(scene)
    check(bpy.data.objects.get("FFTrunk") is None, "Trunk object leaked")
    check(bpy.data.meshes.get("FFTrunk") is None, "Trunk mesh leaked")
    check(bpy.data.objects.get("OwnedShared") is None, "Owned shared object leaked")
    check(bpy.data.objects.get("FFCurve") is None, "Curve object leaked")
    check(bpy.data.curves.get("FFCurve") is None, "Curve datablock leaked")
    check(bpy.data.objects.get("Visitor") is not None, "Untagged object was removed")
    check(bpy.data.objects.get("KeeperShared") is not None, "User object sharing a mesh was removed")
    check(bpy.data.meshes.get("SharedMesh") is not None, "Shared mesh was removed while still used")
    check(bpy.data.objects.get("Outside") is not None, "Object linked outside the hierarchy was removed")
    check(bpy.data.objects.get("UserMarker") is not None, "Object in a user collection was removed")
    check(full.preserved_objects >= 2, full)
    if camera_name:
        check(bpy.data.objects.get(camera_name) is not None, "Camera was removed")
    if light_name:
        check(bpy.data.objects.get(light_name) is not None, "Light was removed")

    trunk_collection = scene_manager._find_role(hierarchy.root, "trunk")
    check(trunk_collection is not None, "Trunk collection was removed while it held a user object")

    for collection in list(outside.users_collection):
        if collection.get(identifiers.MANAGED):
            collection.objects.unlink(outside)
    bpy.data.objects.remove(visitor, do_unlink=True)
    bpy.data.meshes.remove(visitor_mesh)
    root_name = hierarchy.root.name
    scene_manager.clear_generated(scene)
    check(bpy.data.collections.get(root_name) is None, "Empty managed root was kept")
    check(user_collection.name in bpy.data.collections, "User collection was removed")

    bpy.data.objects.remove(keeper, do_unlink=True)
    scene_manager.clear_generated(scene)
    check(bpy.data.meshes.get("SharedMesh") is None, "Orphan managed mesh was kept")
    bpy.data.objects.remove(outside, do_unlink=True)
    if outside_mesh.users == 0:
        bpy.data.meshes.remove(outside_mesh)
    bpy.data.objects.remove(user_marker, do_unlink=True)
    bpy.data.collections.remove(user_collection)

    for obj in bpy.data.objects:
        check(not obj.get(identifiers.MANAGED), f"Managed object remained: {obj.name}")
    for collection in bpy.data.collections:
        check(not collection.get(identifiers.MANAGED), f"Managed collection remained: {collection.name}")
    for mesh in bpy.data.meshes:
        check(not mesh.get(identifiers.MANAGED), f"Managed mesh remained: {mesh.name}")


def assert_roundtrip(blender):
    directory = Path(tempfile.mkdtemp(prefix="floraforge-blend-"))
    blend = directory / "roundtrip.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.save_userpref()
    completed = subprocess_blender(blender, blend)
    check(completed == 0, f"Reopen check failed with code {completed}")


def subprocess_blender(blender, blend):
    import subprocess

    return subprocess.run(
        [blender, "--background", str(blend), "--python", __file__, "--", "--reopen"],
        check=False,
    ).returncode


def assert_reopened_file():
    settings = bpy.context.scene.flora_forge
    check(settings.species == EXPECTED_SPECIES, settings.species)
    check(abs(settings.structure.height - EXPECTED_HEIGHT) < 1e-4, settings.structure.height)
    check(settings.seeds.global_seed == EXPECTED_SEED, settings.seeds.global_seed)
    check(settings.seeds.trunk_seed == EXPECTED_TRUNK_SEED, settings.seeds.trunk_seed)
    check(settings.seeds.use_subsystem_seeds, "Independent seeds were not saved")
    check(settings.seeds.lock_branch, "Branch lock was not saved")
    check(settings.branches.distribution == "OPPOSITE", settings.branches.distribution)


def disable_and_enable(package):
    check(bpy.ops.preferences.addon_disable(module=package) == {"FINISHED"}, "Disable")
    check(not hasattr(bpy.types, PANEL_IDS[0]), "Panel remained after disable")
    failed = False
    try:
        getattr(bpy.context.scene, "flora_forge")
    except AttributeError:
        failed = True
    check(failed, "Scene property remained after disable")
    check(bpy.ops.preferences.addon_enable(module=package) == {"FINISHED"}, "Enable")
    check(hasattr(bpy.types, PANEL_IDS[0]), "Panel did not return")
    check(bpy.context.scene.flora_forge.species != "", "Scene settings did not return")


def main():
    if "--reopen" in sys.argv:
        assert_reopened_file()
        print("FLORAFORGE_REOPEN_OK")
        return

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1:
        fail("Pass the Blender executable after --")
    blender = argv[0]
    package = addon_module()
    assert_interface(package)
    assert_schema_defaults(package)
    assert_species_and_seeds()
    assert_presets()
    assert_scene_rules(package)
    assert_roundtrip(blender)
    disable_and_enable(package)
    print("FLORAFORGE_BLENDER_OK")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
