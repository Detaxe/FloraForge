# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry tests for the plant generator. These do not need Blender."""

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flora_forge.core.plant_generator import generate_plant  # noqa: E402
from flora_forge.core.settings_io import default_settings  # noqa: E402
from flora_forge.core.species_presets import PRESETS, get_preset  # noqa: E402
from flora_forge.core.tube_mesh import MeshData  # noqa: E402


def settings_for(species: str, mode: str = "FINAL", **quality) -> dict:
    preset = get_preset(species)
    data = default_settings()
    data["plant_type"] = preset.plant_type
    data["species"] = preset.id
    data["structure"] = dict(preset.structure)
    data["branches"] = dict(preset.branches)
    data["foliage"] = dict(preset.foliage)
    data["roots"] = dict(preset.roots)
    data["quality"]["mode"] = mode
    data["quality"].update(quality)
    return data


def _finite_mesh(test: unittest.TestCase, mesh: MeshData) -> None:
    for vertex in mesh.vertices:
        for coord in vertex:
            test.assertTrue(math.isfinite(coord))
    for face in mesh.faces:
        test.assertGreaterEqual(len(face), 3)
        test.assertEqual(len(face), len(set(face)))
        for index in face:
            test.assertGreaterEqual(index, 0)
            test.assertLess(index, len(mesh.vertices))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _band_mean(tips: tuple, start: int, end: int) -> float:
    rows = sorted(tips)[start:end]
    return _mean([row[2] for row in rows])


class GeneratorTests(unittest.TestCase):
    def test_same_settings_rebuild_the_same_plant(self):
        first = generate_plant(settings_for("oak"))
        second = generate_plant(settings_for("oak"))
        self.assertEqual(first.trunk.vertices, second.trunk.vertices)
        self.assertEqual(first.branches.vertices, second.branches.vertices)
        self.assertEqual(first.foliage, second.foliage)

    def test_trunk_seed_changes_the_trunk_when_seeds_are_independent(self):
        base = settings_for("oak", "PREVIEW")
        other = settings_for("oak", "PREVIEW")
        other["seeds"]["trunk_seed"] = 4400
        first = generate_plant(base)
        second = generate_plant(other)
        # Branches are attached to the trunk, so a new trunk moves them too.
        self.assertTrue(first.trunk.vertices != second.trunk.vertices)

    def test_leaf_seed_does_not_change_the_wood(self):
        base = settings_for("oak", "PREVIEW")
        other = settings_for("oak", "PREVIEW")
        other["seeds"]["leaf_seed"] = 55
        first = generate_plant(base)
        second = generate_plant(other)
        self.assertTrue(first.trunk.vertices == second.trunk.vertices)
        self.assertTrue(first.branches.vertices == second.branches.vertices)
        self.assertTrue(first.foliage != second.foliage)

    def test_branch_seed_does_not_move_the_trunk(self):
        base = settings_for("oak", "PREVIEW")
        other = settings_for("oak", "PREVIEW")
        other["seeds"]["branch_seed"] = 2200
        first = generate_plant(base)
        second = generate_plant(other)
        self.assertTrue(first.trunk.vertices == second.trunk.vertices)
        self.assertTrue(first.branches.vertices != second.branches.vertices)

    def test_global_seed_drives_every_part_when_independent_seeds_are_off(self):
        base = settings_for("birch", "PREVIEW")
        base["seeds"]["use_subsystem_seeds"] = False
        other = settings_for("birch", "PREVIEW")
        other["seeds"]["use_subsystem_seeds"] = False
        other["seeds"]["global_seed"] = 77
        first = generate_plant(base)
        second = generate_plant(other)
        self.assertTrue(first.trunk.vertices != second.trunk.vertices)
        self.assertTrue(first.foliage != second.foliage)

    def test_preview_is_lighter_than_final(self):
        preview = generate_plant(settings_for("oak", "PREVIEW"))
        final = generate_plant(settings_for("oak", "FINAL"))
        preview_verts = preview.stats["trunk_vertices"] + preview.stats["branch_vertices"]
        final_verts = final.stats["trunk_vertices"] + final.stats["branch_vertices"]
        self.assertLess(preview_verts, final_verts)
        self.assertLess(preview.stats["leaf_count"], final.stats["leaf_count"])
        self.assertLessEqual(preview.stats["leaf_count"], 500)
        self.assertLessEqual(final.stats["leaf_count"], 5000)
        self.assertLessEqual(preview.stats["branch_levels"], 3)
        self.assertGreater(final.stats["radial_segments"], preview.stats["radial_segments"])

    def test_species_silhouettes_differ(self):
        oak = generate_plant(settings_for("oak"))
        birch = generate_plant(settings_for("birch"))
        poplar = generate_plant(settings_for("poplar"))
        oak_reach = _mean([tip[2] for tip in oak.stats["primary_tips"]])
        birch_reach = _mean([tip[2] for tip in birch.stats["primary_tips"]])
        poplar_reach = _mean([tip[2] for tip in poplar.stats["primary_tips"]])
        self.assertGreater(oak_reach, birch_reach)
        self.assertGreater(birch_reach, poplar_reach)
        self.assertGreater(oak.stats["base_radius"], birch.stats["base_radius"] * 2.0)
        self.assertEqual(birch.bark_style, "LIGHT")
        self.assertEqual(poplar.bark_style, "LIGHT")

    def test_conifer_whorls_taper_toward_the_tip(self):
        for species in ("pine", "spruce", "fir"):
            model = generate_plant(settings_for(species))
            tips = model.stats["primary_tips"]
            third = max(len(tips) // 3, 1)
            lower = _band_mean(tips, 0, third)
            upper = _band_mean(tips, len(tips) - third, len(tips))
            self.assertGreater(lower, upper * 1.25, species)
            self.assertEqual(model.leaf_shape, "NEEDLE")
            self.assertEqual(model.foliage_material, "PINE")

    def test_zero_branches_and_disabled_roots_add_no_extra_mesh(self):
        data = settings_for("oak", "PREVIEW")
        data["branches"]["count"] = 0
        data["foliage"]["leaf_type"] = "NONE"
        model = generate_plant(data)
        self.assertEqual(model.stats["branch_vertices"], 0)
        self.assertEqual(model.stats["leaf_count"], 0)
        self.assertEqual(model.stats["root_vertices"], 0)

    def test_surface_roots_have_no_crown(self):
        model = generate_plant(settings_for("surface_roots"))
        self.assertEqual(model.stats["branch_vertices"], 0)
        self.assertEqual(model.stats["leaf_count"], 0)
        self.assertGreater(model.stats["root_vertices"], 0)
        self.assertGreater(model.stats["root_limbs"], 1)

    def test_trunk_narrows_and_meshes_are_finite(self):
        model = generate_plant(settings_for("oak"))
        for mesh in (model.trunk, model.branches):
            _finite_mesh(self, mesh)
        low = _ring_radius(model.trunk.vertices, 0.15)
        high = _ring_radius(model.trunk.vertices, model.stats["tip_z"] * 0.9)
        self.assertGreater(low, high * 1.8)

    def test_every_preset_builds(self):
        for preset in PRESETS:
            model = generate_plant(settings_for(preset.id, "PREVIEW"))
            self.assertGreater(model.trunk.vertex_count, 8, preset.id)
            _finite_mesh(self, model.trunk)
            if model.stats["branch_vertices"]:
                _finite_mesh(self, model.branches)
            if model.stats["root_vertices"]:
                _finite_mesh(self, model.roots)
            self.assertLessEqual(model.stats["leaf_count"], 500)

    def test_leaf_optimization_flag_is_honored(self):
        instanced = generate_plant(settings_for("maple", "PREVIEW", leaf_optimization=True))
        realized = generate_plant(settings_for("maple", "PREVIEW", leaf_optimization=False))
        self.assertTrue(instanced.instance_foliage)
        self.assertFalse(realized.instance_foliage)
        self.assertEqual(instanced.foliage, realized.foliage)


def _ring_radius(vertices, z_value: float) -> float:
    band = [vertex for vertex in vertices if abs(vertex[2] - z_value) < max(0.35, z_value * 0.08)]
    if len(band) < 4:
        raise AssertionError(f"No trunk ring near z={z_value}")
    cx = _mean([vertex[0] for vertex in band])
    cy = _mean([vertex[1] for vertex in band])
    return max(math.hypot(vertex[0] - cx, vertex[1] - cy) for vertex in band)


if __name__ == "__main__":
    unittest.main()
