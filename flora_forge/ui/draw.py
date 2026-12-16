# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar layout.

Draw functions only call the layout API. They are covered by tests that do not
open a window, and by the registered panels inside Blender.
"""


def _prepare(layout):
    layout.use_property_split = True
    layout.use_property_decorate = False
    return layout.column(align=True)


def draw_generator(layout, settings):
    column = _prepare(layout)
    column.prop(settings, "plant_type")
    column.prop(settings, "species")
    column.operator("floraforge.apply_species", text="Apply Species", icon="CHECKMARK")
    column.separator()
    row = column.row(align=True)
    row.operator("floraforge.generate", text="Generate", icon="ADD")
    row.operator("floraforge.regenerate", text="Regenerate", icon="FILE_REFRESH")
    column.operator("floraforge.clear", text="Clear", icon="TRASH")
    column.separator()
    seeds = settings.seeds
    column.prop(seeds, "global_seed")
    column.operator("floraforge.randomize_seeds", text="Randomize", icon="FILE_REFRESH")
    column.prop(seeds, "use_subsystem_seeds")
    if seeds.use_subsystem_seeds:
        for prop_name in (
            "trunk_seed",
            "lock_trunk",
            "branch_seed",
            "lock_branch",
            "leaf_seed",
            "lock_leaf",
            "detail_seed",
            "lock_detail",
        ):
            column.prop(seeds, prop_name)
    else:
        column.label(text="Trunk, branch, foliage, and detail follow the global seed")
    column.separator()
    column.operator("floraforge.reset_settings", text="Reset Settings")


def draw_structure(layout, settings):
    column = _prepare(layout)
    structure = settings.structure
    column.label(text="Trunk")
    for prop_name in (
        "height",
        "base_radius",
        "top_radius",
        "taper",
        "curvature",
        "lean_angle",
        "irregularity",
        "surface_detail",
        "base_flare",
    ):
        column.prop(structure, prop_name)
    column.separator()
    column.label(text="Crown")
    for prop_name in (
        "crown_shape",
        "crown_height",
        "crown_width",
        "asymmetry",
        "bark_style",
    ):
        column.prop(structure, prop_name)


def draw_branches(layout, settings):
    column = _prepare(layout)
    branches = settings.branches
    for prop_name in (
        "count",
        "levels",
        "angle",
        "length",
        "thickness",
        "curvature",
        "distribution",
        "density",
        "taper",
    ):
        column.prop(branches, prop_name)


def draw_foliage(layout, settings):
    column = _prepare(layout)
    foliage = settings.foliage
    column.prop(foliage, "leaf_type")
    body = column.column(align=True)
    body.enabled = foliage.leaf_type != "NONE"
    if foliage.leaf_type == "BROADLEAF":
        body.prop(foliage, "leaf_shape")
    if foliage.leaf_type == "NEEDLE":
        body.prop(foliage, "needle_grouping")
        if foliage.needle_grouping == "CLUSTER":
            body.prop(foliage, "needles_per_cluster")
    for prop_name in (
        "leaf_size",
        "density",
        "variation",
        "orientation",
        "distribution",
        "clustering",
        "color_variation",
        "foliage_material",
    ):
        body.prop(foliage, prop_name)


def draw_roots(layout, settings):
    column = _prepare(layout)
    roots = settings.roots
    column.prop(roots, "enabled")
    body = column.column(align=True)
    body.enabled = bool(roots.enabled)
    for prop_name in (
        "root_type",
        "count",
        "length",
        "thickness",
        "spread",
        "curvature",
        "irregularity",
    ):
        body.prop(roots, prop_name)


def draw_quality(layout, settings):
    column = _prepare(layout)
    quality = settings.quality
    column.prop(quality, "mode")
    column.prop(quality, "geometry_detail")
    column.prop(quality, "leaf_optimization")
    if quality.mode == "PREVIEW":
        column.label(text="Preview caps branch levels at 3 and reduces the leaf budget")
    else:
        column.label(text="Final uses the requested branch levels and the full leaf budget")


def draw_presets(layout, settings):
    column = _prepare(layout)
    column.prop(settings, "preset_name")
    column.prop(settings, "preset_overwrite")
    column.operator("floraforge.save_preset", text="Save Preset", icon="PRESET")
    column.separator()
    column.prop(settings, "user_preset")
    row = column.row(align=True)
    row.operator("floraforge.load_preset", text="Load", icon="IMPORT")
    row.operator("floraforge.delete_preset", text="Delete", icon="TRASH")
    row = column.row(align=True)
    row.operator("floraforge.import_preset", text="Import", icon="IMPORT")
    row.operator("floraforge.export_preset", text="Export", icon="EXPORT")
