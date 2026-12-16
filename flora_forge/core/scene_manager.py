# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collections and objects owned by FloraForge.

Rules, in the order the code applies them:

* A datablock is owned only when it carries ``flora_forge_managed``.
* Owned objects are removed only when every collection that uses them sits
  inside the managed hierarchy of the scene being cleared. Linking an object
  into a user collection keeps it.
* Objects and collections linked from another blend file are never removed.
* An untagged object inside a FloraForge collection is preserved, and that
  collection is preserved with it.
* Clearing can be limited to one or more roles. That is the hook later
  regeneration will use to replace foliage without touching a trunk the user
  has edited outside the managed set.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import bpy

from .errors import SceneError
from .identifiers import (
    CHILD_ROLES,
    GENERATION,
    MANAGED,
    ROLE,
    ROLE_LABELS,
    ROLE_ROOT,
    ROOT_COLLECTION_NAME,
)

_DATA_BANKS = {
    "Mesh": "meshes",
    "Curve": "curves",
}


@dataclass(frozen=True)
class ClearResult:
    """What a clear operation did and what it refused to touch."""

    removed_objects: int
    removed_datablocks: int
    removed_collections: int
    preserved_objects: int


@dataclass
class PlantCollections:
    """The managed collection tree for one scene."""

    root: bpy.types.Collection
    roles: dict[str, bpy.types.Collection]


def new_generation_id() -> str:
    """Return an id stored on objects from one generation pass."""
    return uuid.uuid4().hex


def _require_scene(scene: bpy.types.Scene | None) -> bpy.types.Scene:
    if scene is None:
        raise SceneError("No active scene is available")
    return scene


def _has_marker(id_block) -> bool:
    if id_block is None or getattr(id_block, "library", None) is not None:
        return False
    return bool(id_block.get(MANAGED))


def _scene_collection_set(scene: bpy.types.Scene) -> set[bpy.types.Collection]:
    found: set[bpy.types.Collection] = set()
    stack = [scene.collection]
    while stack:
        collection = stack.pop()
        found.add(collection)
        stack.extend(collection.children)
    return found


def _iter_collections(root: bpy.types.Collection):
    stack = [root]
    while stack:
        collection = stack.pop()
        yield collection
        stack.extend(collection.children)


def _find_roots(scene: bpy.types.Scene) -> list[bpy.types.Collection]:
    present = _scene_collection_set(scene)
    roots = []
    for collection in bpy.data.collections:
        if collection not in present:
            continue
        if collection.library is not None:
            continue
        if collection.get(ROLE) == ROLE_ROOT and _has_marker(collection):
            roots.append(collection)
    return roots


def _find_role(root: bpy.types.Collection, role: str) -> bpy.types.Collection | None:
    for collection in _iter_collections(root):
        if collection == root:
            continue
        if collection.library is not None:
            continue
        if collection.get(ROLE) == role and _has_marker(collection):
            return collection
    return None


def ensure_hierarchy(scene: bpy.types.Scene) -> PlantCollections:
    """Create or reuse the FloraForge collection tree in ``scene``.

    A user collection that happens to be named ``FloraForge_Generated`` is not
    reused. Ownership comes from the marker, not from the name.
    """
    scene = _require_scene(scene)
    roots = _find_roots(scene)
    if roots:
        root = roots[0]
    else:
        root = bpy.data.collections.new(ROOT_COLLECTION_NAME)
        root[MANAGED] = True
        root[ROLE] = ROLE_ROOT
        scene.collection.children.link(root)

    roles: dict[str, bpy.types.Collection] = {}
    for role, label in ROLE_LABELS.items():
        existing = _find_role(root, role)
        if existing is None:
            collection = bpy.data.collections.new(label)
            collection[MANAGED] = True
            collection[ROLE] = role
            root.children.link(collection)
            existing = collection
        roles[role] = existing
    return PlantCollections(root, roles)


def tag_object(obj: bpy.types.Object, *, role: str, generation_id: str) -> None:
    """Mark an object as FloraForge geometry for one role."""
    if obj.library is not None:
        raise SceneError("Linked objects cannot be marked as FloraForge geometry")
    if role not in CHILD_ROLES:
        raise SceneError(f"Unknown FloraForge role '{role}'")
    if not isinstance(generation_id, str) or generation_id == "":
        raise SceneError("A generation id is required")
    obj[MANAGED] = True
    obj[ROLE] = role
    obj[GENERATION] = generation_id


def tag_datablock(data, *, generation_id: str) -> None:
    """Mark mesh or curve data so it can be removed with the object that used it."""
    if data is None or getattr(data, "library", None) is not None:
        raise SceneError("Only local datablocks can be marked as FloraForge geometry")
    if not isinstance(generation_id, str) or generation_id == "":
        raise SceneError("A generation id is required")
    identifier = data.bl_rna.identifier
    if identifier not in _DATA_BANKS:
        raise SceneError(f"Unsupported datablock type '{identifier}'")
    data[MANAGED] = True
    data[GENERATION] = generation_id


def _only_inside(obj: bpy.types.Object, hierarchy: set[bpy.types.Collection]) -> bool:
    users = list(obj.users_collection)
    if not users:
        return False
    return all(collection in hierarchy for collection in users)


def _remove_owned_datablock(data) -> bool:
    if not _has_marker(data) or data.users != 0:
        return False
    bank_name = _DATA_BANKS.get(data.bl_rna.identifier)
    if bank_name is None:
        return False
    getattr(bpy.data, bank_name).remove(data)
    return True


def _purge_orphan_datablocks() -> int:
    """Remove managed meshes and curves that no longer have a user.

    A mesh shared with a user object is kept. Fake users count as users, so an
    explicitly protected datablock is kept as well.
    """
    removed = 0
    for bank_name in _DATA_BANKS.values():
        bank = getattr(bpy.data, bank_name)
        for data in list(bank):
            if data.users == 0 and _remove_owned_datablock(data):
                removed += 1
    return removed


def clear_generated(
    scene: bpy.types.Scene,
    *,
    roles: tuple[str, ...] | None = None,
    generation_id: str | None = None,
) -> ClearResult:
    """Remove owned FloraForge objects from ``scene``.

    ``roles`` limits the removal to those child collections. ``generation_id``
    limits it to one plant. Shared leaf templates stay until a full clear.
    The root collection is removed only when every role is cleared and nothing
    the user owns remains inside it.
    """
    scene = _require_scene(scene)
    selected: set[str] | None
    if roles is None:
        selected = None
    else:
        selected = set(roles)
        unknown = selected - set(CHILD_ROLES)
        if unknown:
            names = ", ".join(sorted(unknown))
            raise SceneError(f"Unknown FloraForge role: {names}")

    removed_objects = 0
    removed_datablocks = 0
    removed_collections = 0
    preserved_objects = 0

    for root in _find_roots(scene):
        hierarchy = set(_iter_collections(root))
        managed_objects = []
        seen: set[int] = set()
        for collection in hierarchy:
            collection_role = collection.get(ROLE)
            if selected is not None and collection_role not in selected:
                continue
            for obj in collection.objects:
                pointer = obj.as_pointer()
                if pointer in seen:
                    continue
                seen.add(pointer)
                object_role = obj.get(ROLE)
                generation_matches = generation_id is None or obj.get(GENERATION) == generation_id
                owned = (
                    _has_marker(obj)
                    and generation_matches
                    and (selected is None or object_role in selected)
                    and _only_inside(obj, hierarchy)
                )
                if owned:
                    managed_objects.append(obj)
                else:
                    preserved_objects += 1

        for obj in managed_objects:
            datablock = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            removed_objects += 1
            if datablock is not None and datablock.users == 0 and _remove_owned_datablock(datablock):
                removed_datablocks += 1

        ranked: list[tuple[int, bpy.types.Collection]] = []
        stack: list[tuple[bpy.types.Collection, int]] = [(root, 0)]
        while stack:
            collection, depth = stack.pop()
            ranked.append((depth, collection))
            for child in collection.children:
                stack.append((child, depth + 1))
        for _depth, collection in sorted(ranked, key=lambda item: item[0], reverse=True):
            if collection == root:
                continue
            role = collection.get(ROLE)
            if selected is not None and role not in selected:
                continue
            if (
                _has_marker(collection)
                and len(collection.objects) == 0
                and len(collection.children) == 0
            ):
                bpy.data.collections.remove(collection)
                removed_collections += 1

        if (
            selected is None
            and _has_marker(root)
            and len(root.objects) == 0
            and len(root.children) == 0
        ):
            bpy.data.collections.remove(root)
            removed_collections += 1

    removed_datablocks += _purge_orphan_datablocks()

    return ClearResult(
        removed_objects=removed_objects,
        removed_datablocks=removed_datablocks,
        removed_collections=removed_collections,
        preserved_objects=preserved_objects,
    )
