# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a plant model into Blender objects inside the FloraForge collection.

One plant is a trunk object plus, when present, one object each for branches,
foliage, and roots. Leaves reuse a template mesh. With leaf optimization they
are instances; without it they are stamped into a single mesh for export.
"""

import math

import bpy

from .core.foliage_mesh import template_mesh
from .core.identifiers import (
    ACTIVE,
    GENERATION,
    MANAGED,
    ROLE,
    ROLE_BRANCHES,
    ROLE_DETAILS,
    ROLE_FOLIAGE,
    ROLE_ROOTS,
    ROLE_TRUNK,
    SHARED_GENERATION,
)
from .core.plant_generator import FoliageInstance, PlantModel
from .core.scene_manager import ensure_hierarchy, new_generation_id, tag_datablock, tag_object
from .core.species_presets import get_preset
from .core.tube_mesh import MeshData
from .core.vec import Vec3, add
from .materials import COLOR_ATTRIBUTE, bark_material, foliage_material

_GROUP_PREFIX = "FloraForge Instances v1"


def new_plant_id() -> str:
    return new_generation_id()


def active_generation(context) -> str | None:
    """The plant Regenerate should replace, if one is selected or was last built."""
    view_layer = getattr(context, "view_layer", None)
    active = view_layer.objects.active if view_layer is not None else None
    if active is not None and active.get(MANAGED) and active.get(GENERATION) not in (None, SHARED_GENERATION):
        return str(active.get(GENERATION))
    for collection in bpy.data.collections:
        if collection.get(MANAGED) and collection.get(ACTIVE):
            return str(collection.get(ACTIVE))
    return None


def generation_matrix(scene: bpy.types.Scene, generation_id: str):
    """World matrix of a plant's trunk, so regeneration keeps a moved tree in place."""
    for obj in scene.objects:
        if obj.get(MANAGED) and obj.get(GENERATION) == generation_id and obj.get(ROLE) == ROLE_TRUNK:
            return obj.matrix_world.copy()
    return None


def build_in_scene(
    scene: bpy.types.Scene,
    model: PlantModel,
    *,
    generation_id: str,
    matrix,
) -> dict[str, bpy.types.Object]:
    """Create the plant objects. ``matrix`` is the trunk world matrix."""
    hierarchy = ensure_hierarchy(scene)
    hierarchy.root[ACTIVE] = generation_id
    label = get_preset(model.species).label
    bark = bark_material(model.bark_style)
    created: dict[str, bpy.types.Object] = {}

    trunk = _object_from_mesh(
        scene,
        hierarchy.roles[ROLE_TRUNK],
        f"FloraForge {label} Trunk",
        model.trunk,
        bark,
        role=ROLE_TRUNK,
        generation_id=generation_id,
        matrix=matrix,
    )
    created["trunk"] = trunk
    if not model.branches.is_empty:
        branches = _object_from_mesh(
            scene,
            hierarchy.roles[ROLE_BRANCHES],
            f"FloraForge {label} Branches",
            model.branches,
            bark,
            role=ROLE_BRANCHES,
            generation_id=generation_id,
            matrix=matrix,
        )
        _parent(branches, trunk)
        created["branches"] = branches
    if not model.roots.is_empty:
        roots = _object_from_mesh(
            scene,
            hierarchy.roles[ROLE_ROOTS],
            f"FloraForge {label} Roots",
            model.roots,
            bark,
            role=ROLE_ROOTS,
            generation_id=generation_id,
            matrix=matrix,
        )
        _parent(roots, trunk)
        created["roots"] = roots
    if model.foliage:
        leaves = foliage_material(model.foliage_material)
        shape = model.foliage[0].shape
        if model.instance_foliage:
            foliage_object = _instanced_foliage(
                scene,
                hierarchy.roles[ROLE_FOLIAGE],
                hierarchy.roles[ROLE_DETAILS],
                f"FloraForge {label} Foliage",
                model.foliage,
                shape,
                leaves,
                generation_id=generation_id,
                matrix=matrix,
            )
        else:
            foliage_object = _realized_foliage(
                scene,
                hierarchy.roles[ROLE_FOLIAGE],
                f"FloraForge {label} Foliage",
                model.foliage,
                shape,
                leaves,
                generation_id=generation_id,
                matrix=matrix,
            )
        _parent(foliage_object, trunk)
        created["foliage"] = foliage_object
    return created


def _object_from_mesh(
    scene,
    collection,
    name: str,
    data: MeshData,
    material,
    *,
    role: str,
    generation_id: str,
    matrix,
) -> bpy.types.Object:
    mesh = _mesh(name, data)
    mesh.materials.append(material)
    tag_datablock(mesh, generation_id=generation_id)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if obj.name in scene.collection.objects:
        scene.collection.objects.unlink(obj)
    tag_object(obj, role=role, generation_id=generation_id)
    obj.matrix_world = matrix
    return obj


def _mesh(name: str, data: MeshData) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(vertex) for vertex in data.vertices], [], [list(face) for face in data.faces])
    mesh.update()
    if hasattr(mesh, "shade_smooth"):
        mesh.shade_smooth()
    else:
        for polygon in mesh.polygons:
            polygon.use_smooth = True
    return mesh


def _parent(child: bpy.types.Object, trunk: bpy.types.Object) -> None:
    world = child.matrix_world.copy()
    child.parent = trunk
    child.matrix_world = world


def _instanced_foliage(
    scene,
    collection,
    details,
    name: str,
    instances: tuple[FoliageInstance, ...],
    shape: str,
    material,
    *,
    generation_id: str,
    matrix,
) -> bpy.types.Object:
    prototype = _prototype(details, shape, material)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(item.position) for item in instances], [], [])
    _write_instance_attributes(mesh, instances)
    mesh.materials.append(material)
    mesh.update()
    tag_datablock(mesh, generation_id=generation_id)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if obj.name in scene.collection.objects:
        scene.collection.objects.unlink(obj)
    tag_object(obj, role=ROLE_FOLIAGE, generation_id=generation_id)
    obj.matrix_world = matrix
    modifier = obj.modifiers.new("FloraForge Foliage", "NODES")
    modifier.node_group = _instance_group(shape, prototype, material)
    return obj


def _realized_foliage(
    scene,
    collection,
    name: str,
    instances: tuple[FoliageInstance, ...],
    shape: str,
    material,
    *,
    generation_id: str,
    matrix,
) -> bpy.types.Object:
    template = template_mesh(shape)
    vertices: list[Vec3] = []
    faces: list[list[int]] = []
    colors: list[float] = []
    for instance in instances:
        offset = len(vertices)
        for vertex in template.vertices:
            vertices.append(add(_rotate_euler(_scale_vertex(vertex, instance.scale), instance.rotation), instance.position))
            colors.append(instance.color)
        for face in template.faces:
            faces.append([index + offset for index in face])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    color = mesh.attributes.new(COLOR_ATTRIBUTE, "FLOAT", "POINT")
    color.data.foreach_set("value", colors)
    mesh.materials.append(material)
    mesh.update()
    if hasattr(mesh, "shade_smooth"):
        mesh.shade_smooth()
    tag_datablock(mesh, generation_id=generation_id)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if obj.name in scene.collection.objects:
        scene.collection.objects.unlink(obj)
    tag_object(obj, role=ROLE_FOLIAGE, generation_id=generation_id)
    obj.matrix_world = matrix
    return obj


def _write_instance_attributes(mesh: bpy.types.Mesh, instances: tuple[FoliageInstance, ...]) -> None:
    rotation = mesh.attributes.new("flora_rotation", "FLOAT_VECTOR", "POINT")
    scale = mesh.attributes.new("flora_scale", "FLOAT_VECTOR", "POINT")
    color = mesh.attributes.new(COLOR_ATTRIBUTE, "FLOAT", "POINT")
    rotation.data.foreach_set("vector", [component for item in instances for component in item.rotation])
    scale.data.foreach_set("vector", [component for item in instances for component in item.scale])
    color.data.foreach_set("value", [item.color for item in instances])


def _prototype(collection, shape: str, material) -> bpy.types.Object:
    name = f"FloraForge Template {shape} {material.name}"
    existing = bpy.data.objects.get(name)
    if existing is not None and existing.get(MANAGED) and existing.get(GENERATION) == SHARED_GENERATION:
        if material.name not in existing.data.materials:
            existing.data.materials.append(material)
        return existing
    mesh = _mesh(name, template_mesh(shape))
    mesh.materials.append(material)
    tag_datablock(mesh, generation_id=SHARED_GENERATION)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    tag_object(obj, role=ROLE_DETAILS, generation_id=SHARED_GENERATION)
    obj.hide_render = True
    obj.hide_viewport = True
    try:
        obj.hide_set(True)
    except RuntimeError:
        pass
    return obj


def _instance_group(shape: str, prototype: bpy.types.Object, material) -> bpy.types.NodeTree:
    name = f"{_GROUP_PREFIX} {shape} {material.name}"
    existing = bpy.data.node_groups.get(name)
    if existing is not None:
        _point_group_at(existing, prototype)
        return existing
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group_input = group.nodes.new("NodeGroupInput")
    group_output = group.nodes.new("NodeGroupOutput")
    to_points = group.nodes.new("GeometryNodeMeshToPoints")
    info = group.nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "ORIGINAL"
    info.inputs["As Instance"].default_value = True
    info.inputs["Object"].default_value = prototype
    instances = group.nodes.new("GeometryNodeInstanceOnPoints")
    rotation_attribute = group.nodes.new("GeometryNodeInputNamedAttribute")
    rotation_attribute.data_type = "FLOAT_VECTOR"
    rotation_attribute.inputs["Name"].default_value = "flora_rotation"
    scale_attribute = group.nodes.new("GeometryNodeInputNamedAttribute")
    scale_attribute.data_type = "FLOAT_VECTOR"
    scale_attribute.inputs["Name"].default_value = "flora_scale"
    euler = group.nodes.new("FunctionNodeEulerToRotation")
    group_input.location = (-640, 0)
    to_points.location = (-420, 0)
    info.location = (-420, -220)
    rotation_attribute.location = (-420, 220)
    euler.location = (-200, 220)
    scale_attribute.location = (-420, 420)
    instances.location = (-40, 0)
    group_output.location = (240, 0)
    group.links.new(group_input.outputs[0], to_points.inputs["Mesh"])
    group.links.new(to_points.outputs["Points"], instances.inputs["Points"])
    group.links.new(info.outputs["Geometry"], instances.inputs["Instance"])
    group.links.new(rotation_attribute.outputs["Attribute"], euler.inputs["Euler"])
    group.links.new(euler.outputs["Rotation"], instances.inputs["Rotation"])
    group.links.new(scale_attribute.outputs["Attribute"], instances.inputs["Scale"])
    group.links.new(instances.outputs["Instances"], group_output.inputs[0])
    group[MANAGED] = True
    return group


def _point_group_at(group: bpy.types.NodeTree, prototype: bpy.types.Object) -> None:
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeObjectInfo":
            node.inputs["Object"].default_value = prototype


def _scale_vertex(vertex: Vec3, scale: Vec3) -> Vec3:
    return (vertex[0] * scale[0], vertex[1] * scale[1], vertex[2] * scale[2])


def _rotate_euler(vertex: Vec3, euler: Vec3) -> Vec3:
    """Apply an intrinsic XYZ Euler rotation, matching Blender's rotation order."""
    x_angle, y_angle, z_angle = euler
    cx, sx = math.cos(x_angle), math.sin(x_angle)
    cy, sy = math.cos(y_angle), math.sin(y_angle)
    cz, sz = math.cos(z_angle), math.sin(z_angle)
    x1 = vertex[0]
    y1 = vertex[1] * cx - vertex[2] * sx
    z1 = vertex[1] * sx + vertex[2] * cx
    x2 = x1 * cy + z1 * sy
    y2 = y1
    z2 = -x1 * sy + z1 * cy
    return (x2 * cz - y2 * sz, x2 * sz + y2 * cz, z2)
