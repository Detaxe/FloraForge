# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate plants inside Blender and check the scene, materials, and operators.

The extension installed by scripts/run_tests.sh is preferred. A source checkout
on PYTHONPATH is used when the extension is not enabled, so the same file can
be run while iterating.
"""

import sys
import traceback

import bpy

ROOT_MARKERS = ("flora_forge_managed", "flora_forge_role", "flora_forge_generation")


def fail(message):
    raise AssertionError(message)


def check(condition, message):
    if not condition:
        fail(message)


def addon_package():
    for name in bpy.context.preferences.addons.keys():
        if name == "flora_forge" or name.endswith(".flora_forge"):
            return name
    return None


def ensure_registered():
    package = addon_package()
    if package is not None:
        return package
    workspace = str(__import__("pathlib").Path(__file__).resolve().parents[1])
    if workspace not in sys.path:
        sys.path.insert(0, workspace)
    import flora_forge

    flora_forge.register()
    check(hasattr(bpy.context.scene, "flora_forge"), "Registering from source did not add scene settings")
    return flora_forge.__name__


def managed(obj):
    return bool(obj.get("flora_forge_managed"))


def role_objects(role):
    return [obj for obj in bpy.data.objects if managed(obj) and obj.get("flora_forge_role") == role]


def coords(obj):
    return [tuple(round(vertex.co[index], 5) for index in range(3)) for vertex in obj.data.vertices]


def assert_hierarchy(trunk):
    names = {obj.name for obj in trunk.users_collection}
    check(names, "Trunk is not in a collection")
    root = None
    for collection in bpy.data.collections:
        if collection.get("flora_forge_role") == "root" and collection.get("flora_forge_managed"):
            root = collection
    check(root is not None, "FloraForge_Generated is missing")
    check(root.name == "FloraForge_Generated", root.name)
    for role in ("trunk", "branches", "foliage", "roots", "details"):
        found = [
            collection
            for collection in root.children
            if collection.get("flora_forge_role") == role and collection.get("flora_forge_managed")
        ]
        check(len(found) == 1, f"Missing role collection {role}")
    check(trunk.name not in bpy.context.scene.collection.objects, "Trunk was linked into the scene collection")
    for marker in ROOT_MARKERS:
        check(trunk.get(marker), f"Trunk is missing {marker}")
    check(trunk.data.materials, "Trunk has no material")
    check(trunk.data.materials[0].name == "FloraForge Bark", trunk.data.materials[0].name)


def run():
    package = ensure_registered()
    check(bpy.ops.floraforge.generate.poll(), "Generate is not available")
    cube = bpy.data.objects.get("Cube")
    check(cube is not None and not managed(cube), "Startup cube is missing")

    settings = bpy.context.scene.flora_forge
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply oak")
    settings.quality.mode = "PREVIEW"
    check(bpy.ops.floraforge.generate() == {"FINISHED"}, "Generate oak")
    trunks = role_objects("trunk")
    check(len(trunks) == 1, trunks)
    trunk = trunks[0]
    assert_hierarchy(trunk)
    branches = role_objects("branches")
    check(len(branches) == 1, "Oak has no branches")
    check(branches[0].parent == trunk, "Branches are not parented to the trunk")
    check(len(trunk.data.vertices) > 8, "Trunk mesh is empty")
    check(len(trunk.data.polygons) > 8, "Trunk has no faces")
    foliage = role_objects("foliage")
    check(len(foliage) == 1, "Oak has no foliage")
    check(foliage[0].parent == trunk, "Foliage is not parented to the trunk")
    check(foliage[0].modifiers and foliage[0].modifiers[0].type == "NODES", "Foliage is not instanced")
    check(foliage[0].modifiers[0].node_group is not None, "Foliage node group is missing")
    check(len(foliage[0].data.vertices) > 0, "Foliage has no points")
    check(len(foliage[0].data.vertices) <= 500, len(foliage[0].data.vertices))
    templates = [obj for obj in bpy.data.objects if managed(obj) and obj.get("flora_forge_generation") == "shared"]
    check(templates, "Leaf template was not created")
    check(templates[0].hide_render and templates[0].hide_viewport, "Leaf template is visible")
    check(templates[0].parent is None, "Leaf template must not move with a plant")

    first_data = trunk.data
    bpy.context.scene.cursor.location = (12.0, 0.0, 0.0)
    check(bpy.ops.floraforge.generate() == {"FINISHED"}, "Generate second oak")
    check(len(role_objects("trunk")) == 2, "Generate removed the first plant")
    check(first_data.users > 0, "The first trunk mesh was removed")
    second = bpy.context.view_layer.objects.active
    check(managed(second) and second.get("flora_forge_role") == "trunk", "Active object is not the new trunk")
    before = coords(second)
    check(bpy.ops.floraforge.regenerate() == {"FINISHED"}, "Regenerate")
    check(len(role_objects("trunk")) == 2, "Regenerate changed the number of plants")
    active = bpy.context.view_layer.objects.active
    check(coords(active) == before, "The same seed did not rebuild the same trunk")
    check(first_data.users > 0, "Regenerate removed the other plant")

    bark = active.data.materials[0]
    principled = next(node for node in bark.node_tree.nodes if node.bl_idname == "ShaderNodeBsdfPrincipled")
    principled.inputs["Roughness"].default_value = 0.11
    settings.seeds.trunk_seed = 909
    check(bpy.ops.floraforge.regenerate() == {"FINISHED"}, "Regenerate with a new trunk seed")
    changed = bpy.context.view_layer.objects.active
    check(coords(changed) != before, "A new trunk seed rebuilt the same trunk")
    check(changed.data.materials[0] is bark, "Regenerate replaced the edited material")
    edited = next(node for node in bark.node_tree.nodes if node.bl_idname == "ShaderNodeBsdfPrincipled")
    check(abs(edited.inputs["Roughness"].default_value - 0.11) < 1e-6, "A material edit was overwritten")

    user_mesh = bpy.data.meshes.new("User Marker")
    user = bpy.data.objects.new("User Marker", user_mesh)
    changed.users_collection[0].objects.link(user)
    decoy = bpy.data.collections.new("FloraForge_Generated")
    bpy.context.scene.collection.children.link(decoy)
    check(bpy.ops.floraforge.clear() == {"FINISHED"}, "Clear")
    check(bpy.data.objects.get("Cube") is cube, "Clear removed the startup cube")
    check(bpy.data.objects.get("User Marker") is user, "Clear removed an untagged object")
    check(decoy.name in bpy.data.collections, "Clear removed an untagged collection")
    check(role_objects("trunk") == [], "Clear left a trunk behind")
    check(not any(obj.get("flora_forge_generation") == "shared" for obj in bpy.data.objects), "Clear left a template")

    settings.plant_type = "CONIFEROUS"
    settings.species = "pine"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply pine")
    settings.quality.mode = "PREVIEW"
    settings.roots.enabled = True
    check(bpy.ops.floraforge.generate() == {"FINISHED"}, "Generate pine")
    pine_foliage = role_objects("foliage")
    check(pine_foliage, "Pine has no needles")
    check(pine_foliage[0].data.materials[0].name == "FloraForge Pine Needles", pine_foliage[0].data.materials[0].name)
    check(any("NEEDLE" in obj.name for obj in role_objects("details")), "Needle template is missing")
    check(role_objects("roots"), "Enabled roots were not created")
    preview_branches = len(role_objects("branches")[0].data.vertices)

    check(bpy.ops.floraforge.clear() == {"FINISHED"}, "Clear pine")
    settings.quality.mode = "FINAL"
    settings.quality.geometry_detail = 2
    settings.roots.enabled = False
    check(bpy.ops.floraforge.generate() == {"FINISHED"}, "Generate final pine")
    final_branches = len(role_objects("branches")[0].data.vertices)
    check(final_branches > preview_branches, (preview_branches, final_branches))
    check(role_objects("roots") == [], "Disabled roots were created")

    check(bpy.ops.floraforge.clear() == {"FINISHED"}, "Clear before realized foliage")
    settings.plant_type = "DECIDUOUS"
    settings.species = "maple"
    check(bpy.ops.floraforge.apply_species() == {"FINISHED"}, "Apply maple")
    settings.quality.mode = "PREVIEW"
    settings.quality.leaf_optimization = False
    check(bpy.ops.floraforge.generate() == {"FINISHED"}, "Generate realized maple")
    realized = role_objects("foliage")[0]
    check(not realized.modifiers, "Realized foliage still has a modifier")
    check(len(realized.data.polygons) > len(realized.data.vertices) / 8, "Realized foliage has no leaf faces")
    check(realized.data.attributes.get("flora_color") is not None, "Leaf color attribute is missing")

    print(f"FLORAFORGE_GENERATE_OK {package}")


if __name__ == "__main__":
    try:
        run()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
