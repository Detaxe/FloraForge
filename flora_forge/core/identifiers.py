# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stable names for data FloraForge owns inside a Blender file.

Custom properties are ordinary ID properties, not ``bpy.props``. Blender 5
split those two stores apart, so markers must be read and written with the
ID-property API (``id_block["flora_forge_managed"]``).
"""

MANAGED = "flora_forge_managed"
ROLE = "flora_forge_role"
GENERATION = "flora_forge_generation"
ACTIVE = "flora_forge_active"
# Hidden leaf templates are shared by every plant and are not part of one generation.
SHARED_GENERATION = "shared"

ROLE_ROOT = "root"
ROLE_TRUNK = "trunk"
ROLE_BRANCHES = "branches"
ROLE_FOLIAGE = "foliage"
ROLE_ROOTS = "roots"
ROLE_DETAILS = "details"

CHILD_ROLES = (
    ROLE_TRUNK,
    ROLE_BRANCHES,
    ROLE_FOLIAGE,
    ROLE_ROOTS,
    ROLE_DETAILS,
)

ROLE_LABELS = {
    ROLE_TRUNK: "Trunk",
    ROLE_BRANCHES: "Branches",
    ROLE_FOLIAGE: "Foliage",
    ROLE_ROOTS: "Roots",
    ROLE_DETAILS: "Details",
}

ROOT_COLLECTION_NAME = "FloraForge_Generated"
