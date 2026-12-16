# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural materials for bark and foliage.

A material is created once. If it already exists, FloraForge leaves its node
tree alone so a manual edit survives the next generation. Geometry only
references these materials by name.
"""

import bpy

from .core.identifiers import MANAGED

_BARK = {
    "BARK": ("FloraForge Bark", (0.11, 0.055, 0.028), (0.34, 0.20, 0.10), 5.5, 0.32),
    "LIGHT": ("FloraForge Light Bark", (0.55, 0.50, 0.40), (0.86, 0.82, 0.72), 9.0, 0.18),
    "DARK": ("FloraForge Dark Bark", (0.035, 0.022, 0.016), (0.14, 0.075, 0.04), 4.0, 0.4),
}

_FOLIAGE = {
    "GREEN": ("FloraForge Green Leaves", (0.09, 0.24, 0.05), (0.36, 0.52, 0.10)),
    "AUTUMN": ("FloraForge Autumn Leaves", (0.55, 0.16, 0.03), (0.90, 0.62, 0.08)),
    "PINE": ("FloraForge Pine Needles", (0.03, 0.12, 0.04), (0.16, 0.30, 0.07)),
    "DRY": ("FloraForge Dry Leaves", (0.32, 0.20, 0.08), (0.58, 0.42, 0.18)),
}

COLOR_ATTRIBUTE = "flora_color"


def bark_material(style: str) -> bpy.types.Material:
    """Return the bark material for a style id, creating it on first use."""
    name, dark, light, scale, bump = _BARK.get(style, _BARK["BARK"])
    return _ensure(name, lambda material: _build_bark(material, dark, light, scale, bump), diffuse=light)


def foliage_material(style: str) -> bpy.types.Material:
    """Return the foliage material for a style id, creating it on first use."""
    name, low, high = _FOLIAGE.get(style, _FOLIAGE["GREEN"])
    return _ensure(name, lambda material: _build_foliage(material, low, high), diffuse=high)


def _ensure(name: str, build, *, diffuse: tuple[float, float, float]) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    material = bpy.data.materials.new(name)
    material[MANAGED] = True
    material.diffuse_color = (diffuse[0], diffuse[1], diffuse[2], 1.0)
    if material.node_tree is None and hasattr(material, "use_nodes"):
        material.use_nodes = True
    build(material)
    return material


def _reset_tree(material: bpy.types.Material):
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (480, 0)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (160, 0)
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return tree, bsdf


def _build_bark(material, dark, light, noise_scale: float, bump_strength: float) -> None:
    tree, bsdf = _reset_tree(material)
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.location = (-520, 40)
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.55
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-220, 80)
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (*dark, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*light, 1.0)
    bump = tree.nodes.new("ShaderNodeBump")
    bump.location = (-40, -160)
    bump.inputs["Strength"].default_value = bump_strength
    tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.84


def _build_foliage(material, low, high) -> None:
    tree, bsdf = _reset_tree(material)
    attribute = tree.nodes.new("ShaderNodeAttribute")
    attribute.location = (-520, 40)
    attribute.attribute_name = COLOR_ATTRIBUTE
    attribute.attribute_type = "GEOMETRY"
    mix = tree.nodes.new("ShaderNodeMix")
    mix.location = (-220, 40)
    mix.data_type = "RGBA"
    factor = _input(mix, "Factor", "Factor_Float")
    color_a = _input(mix, "A", "A_Color")
    color_b = _input(mix, "B", "B_Color")
    factor.default_value = 0.5
    color_a.default_value = (*low, 1.0)
    color_b.default_value = (*high, 1.0)
    tree.links.new(attribute.outputs["Fac"], factor)
    result = mix.outputs["Result"] if "Result" in mix.outputs else mix.outputs[0]
    tree.links.new(result, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.46
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.16
        bsdf.inputs["Subsurface Radius"].default_value = (0.4, 0.8, 0.2)


def _input(node, *names):
    for name in names:
        if name in node.inputs:
            return node.inputs[name]
    found = ", ".join(socket.identifier for socket in node.inputs)
    raise RuntimeError(f"{node.bl_idname} is missing {names}. It has: {found}")
