# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the FloraForge core that do not need Blender."""

import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flora_forge.core.crown_profiles import (  # noqa: E402
    crown_interval,
    envelope_radius,
    supported_shapes,
)
from flora_forge.core.errors import PresetError  # noqa: E402
from flora_forge.core.preset_store import (  # noqa: E402
    clean_name,
    delete_preset,
    list_presets,
    load_preset,
    read_preset_file,
    save_preset,
    write_preset_file,
)
from flora_forge.core.quality import resolve_quality  # noqa: E402
from flora_forge.core.random_utils import (  # noqa: E402
    SEED_MAX,
    FloraRandom,
    derived_seed,
    effective_seed,
)
from flora_forge.core.schema import (  # noqa: E402
    BRANCH_FIELDS,
    FOLIAGE_FIELDS,
    ROOT_FIELDS,
    STRUCTURE_FIELDS,
    field_map,
)
from flora_forge.core.settings_io import (  # noqa: E402
    apply_settings,
    apply_species,
    capture_settings,
    default_settings,
    reset_settings,
    validate_settings,
)
from flora_forge.core.species_presets import PRESETS, get_preset  # noqa: E402
from flora_forge.core.trunk_profile import (  # noqa: E402
    trunk_offset,
    trunk_radius_at,
    trunk_radius_displaced,
)
from flora_forge.runtime import ADDON_VERSION  # noqa: E402
from flora_forge.ui.draw import (  # noqa: E402
    draw_branches,
    draw_foliage,
    draw_generator,
    draw_presets,
    draw_quality,
    draw_roots,
    draw_structure,
)


def _group(values):
    return SimpleNamespace(**values)


def _settings(data=None):
    data = default_settings() if data is None else data
    settings = SimpleNamespace(
        plant_type=data["plant_type"],
        species=data["species"],
        preset_name="",
        preset_overwrite=False,
        user_preset="NONE",
    )
    for name, values in data.items():
        if isinstance(values, dict):
            setattr(settings, name, _group(values))
    return settings


class RecordingLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"props": [], "ops": [], "labels": []}
        self.enabled = True
        self.use_property_split = False
        self.use_property_decorate = False

    def column(self, align=False):
        del align
        return RecordingLayout(self.log)

    def row(self, align=False):
        del align
        return RecordingLayout(self.log)

    def prop(self, data, prop, **kwargs):
        del kwargs
        if not hasattr(data, prop):
            raise AssertionError(f"Missing property {prop}")
        self.log["props"].append(prop)

    def operator(self, operator, **kwargs):
        del kwargs
        self.log["ops"].append(operator)

    def label(self, text="", **kwargs):
        del kwargs
        self.log["labels"].append(text)

    def separator(self, **kwargs):
        del kwargs


class SchemaAndSpeciesTests(unittest.TestCase):
    def test_version_matches_manifest(self):
        import tomllib

        with (ROOT / "flora_forge" / "blender_manifest.toml").open("rb") as handle:
            manifest = tomllib.load(handle)
        self.assertEqual(manifest["version"], ADDON_VERSION)
        self.assertEqual(manifest["schema_version"], "1.0.0")
        self.assertEqual(manifest["id"], "flora_forge")
        self.assertEqual(manifest["type"], "add-on")
        self.assertEqual(manifest["blender_version_min"], "4.2.0")
        self.assertEqual(manifest["license"], ["SPDX:GPL-3.0-or-later"])
        self.assertLessEqual(len(manifest["tagline"]), 64)
        self.assertNotIn(manifest["tagline"][-1], ".!?")
        reason = manifest["permissions"]["files"]
        self.assertLessEqual(len(reason), 64)
        self.assertFalse(reason.endswith("."))

    def test_oak_is_the_schema_default(self):
        oak = get_preset("oak")
        for fields, values in (
            (STRUCTURE_FIELDS, oak.structure),
            (BRANCH_FIELDS, oak.branches),
            (FOLIAGE_FIELDS, oak.foliage),
            (ROOT_FIELDS, oak.roots),
        ):
            for field in fields:
                self.assertEqual(values[field.name], field.default)

    def test_species_are_unique_and_named(self):
        blobs = set()
        for preset in PRESETS:
            blob = json.dumps(
                {
                    "structure": dict(preset.structure),
                    "branches": dict(preset.branches),
                    "foliage": dict(preset.foliage),
                    "roots": dict(preset.roots),
                },
                sort_keys=True,
            )
            self.assertNotIn(blob, blobs)
            blobs.add(blob)
            self.assertEqual(get_preset(preset.id).label, preset.label)

    def test_crown_shapes_match_the_profile_functions(self):
        choices = field_map(STRUCTURE_FIELDS)["crown_shape"].choices
        self.assertEqual(tuple(choice.id for choice in choices), supported_shapes())

    def test_unknown_species_is_rejected(self):
        with self.assertRaises(PresetError):
            get_preset("sequoia")


class ProfileTests(unittest.TestCase):
    def test_trunk_radius_follows_taper_and_flare(self):
        self.assertAlmostEqual(trunk_radius_at(0.0, 0.35, 0.08, 0.5, 0.0), 0.35)
        self.assertAlmostEqual(trunk_radius_at(1.0, 0.35, 0.08, 0.5, 1.0), 0.08)
        thick = trunk_radius_at(0.5, 0.35, 0.08, 1.0, 0.0)
        thin = trunk_radius_at(0.5, 0.35, 0.08, 0.0, 0.0)
        self.assertGreater(thick, thin)
        flared = trunk_radius_at(0.0, 0.35, 0.08, 0.5, 1.0)
        self.assertAlmostEqual(flared, 0.35 + 0.35 * 0.9)
        self.assertAlmostEqual(trunk_radius_at(0.2, 0.35, 0.08, 0.5, 1.0), trunk_radius_at(0.2, 0.35, 0.08, 0.5, 0.0))

    def test_displacement_stays_positive(self):
        radius = trunk_radius_displaced(0.4, 0.2, 0.05, 0.5, 0.2, 1.0, 1.0, -1.0, -5.0)
        self.assertGreater(radius, 0.0)
        smooth = trunk_radius_at(0.4, 0.2, 0.05, 0.5, 0.2)
        self.assertGreaterEqual(radius, smooth * 0.35 - 1e-9)

    def test_centerline_lean_and_bow(self):
        self.assertEqual(trunk_offset(0.4, 10.0, 0.0, 0.0, 1.0, 0.0), (0.0, 0.0))
        self.assertEqual(trunk_offset(0.0, 10.0, 1.0, math.radians(20.0), 1.0, 0.0), (0.0, 0.0))
        top = trunk_offset(1.0, 10.0, 0.0, math.radians(35.0), 1.0, 0.0)
        self.assertAlmostEqual(top[0], math.tan(math.radians(35.0)) * 10.0)
        self.assertAlmostEqual(top[1], 0.0)
        bow = trunk_offset(0.5, 10.0, 1.0, 0.0, 0.0, 2.0)
        self.assertAlmostEqual(bow[0], 0.0)
        self.assertAlmostEqual(bow[1], 1.2)
        ends = trunk_offset(1.0, 10.0, 1.0, 0.0, 1.0, 0.0)
        self.assertAlmostEqual(ends[0], 0.0)
        self.assertAlmostEqual(ends[1], 0.0)

    def test_crown_envelopes(self):
        self.assertAlmostEqual(envelope_radius("ROUND", 0.0, 2.0), 0.0)
        self.assertAlmostEqual(envelope_radius("ROUND", 0.5, 2.0), 2.0)
        self.assertAlmostEqual(envelope_radius("ROUND", 1.0, 2.0), 0.0)
        self.assertAlmostEqual(envelope_radius("ROUND", 0.25, 2.0), 2.0 * math.sqrt(0.75))
        self.assertGreater(envelope_radius("OVAL", 0.2, 2.0), envelope_radius("ROUND", 0.2, 2.0))
        self.assertAlmostEqual(envelope_radius("CONICAL", 0.0, 4.0), 4.0)
        self.assertAlmostEqual(envelope_radius("CONICAL", 1.0, 4.0), 0.0)
        self.assertGreater(envelope_radius("COLUMNAR", 0.5, 3.0), 2.4)
        self.assertGreater(
            envelope_radius("SPREADING", 0.34, 3.0),
            envelope_radius("SPREADING", 0.9, 3.0),
        )
        self.assertGreater(
            envelope_radius("WEEPING", 0.18, 3.0),
            envelope_radius("WEEPING", 0.9, 3.0),
        )
        self.assertAlmostEqual(
            envelope_radius("IRREGULAR", 0.4, 2.0, asymmetry=0.0, sample=1.0),
            envelope_radius("OVAL", 0.4, 2.0),
        )
        self.assertNotAlmostEqual(
            envelope_radius("IRREGULAR", 0.4, 2.0, asymmetry=1.0, sample=1.0),
            envelope_radius("OVAL", 0.4, 2.0),
        )
        self.assertAlmostEqual(
            envelope_radius("IRREGULAR", 0.4, 2.0, asymmetry=1.0, sample=5.0),
            envelope_radius("IRREGULAR", 0.4, 2.0, asymmetry=1.0, sample=1.0),
        )
        self.assertEqual(crown_interval(10.0, 4.0), (6.0, 10.0))
        self.assertEqual(crown_interval(10.0, 12.0), (0.0, 10.0))

    def test_profiles_reject_bad_input(self):
        with self.assertRaises(ValueError):
            envelope_radius("CUBE", 0.5, 1.0)
        with self.assertRaises(ValueError):
            envelope_radius("ROUND", 0.5, -1.0)
        with self.assertRaises(ValueError):
            trunk_radius_at(0.0, -1.0, 0.1, 0.5, 0.0)
        with self.assertRaises(ValueError):
            trunk_offset(0.5, 10.0, 0.0, math.radians(50.0), 1.0, 0.0)
        with self.assertRaises(ValueError):
            crown_interval(0.0, 1.0)


class RandomAndQualityTests(unittest.TestCase):
    def test_streams_are_reproducible_and_isolated(self):
        first = FloraRandom(42)
        second = FloraRandom(42)
        self.assertEqual([first.random() for _ in range(6)], [second.random() for _ in range(6)])
        self.assertNotEqual(FloraRandom(1).random(), FloraRandom(2).random())

        parent = FloraRandom(8)
        other = FloraRandom(8)
        child = other.fork("branch-3")
        self.assertEqual([parent.random() for _ in range(5)], [other.random() for _ in range(5)])
        self.assertEqual(child.seed, FloraRandom(8).fork("branch-3").seed)
        self.assertNotEqual(child.seed, FloraRandom(8).fork("branch-4").seed)

    def test_global_random_state_is_untouched(self):
        before = random.getstate()
        FloraRandom(5).random()
        FloraRandom.from_system_entropy().randint(0, 10)
        derived_seed(4, "floraforge.trunk.v1")
        self.assertEqual(random.getstate(), before)

    def test_effective_seeds(self):
        derived = effective_seed(
            global_seed=42,
            subsystem_seed=7,
            salt="floraforge.trunk.v1",
            use_subsystem=False,
        )
        self.assertEqual(derived, derived_seed(42, "floraforge.trunk.v1"))
        self.assertEqual(
            effective_seed(
                global_seed=42,
                subsystem_seed=7,
                salt="floraforge.trunk.v1",
                use_subsystem=True,
            ),
            7,
        )
        self.assertNotEqual(derived_seed(42, "floraforge.trunk.v1"), derived_seed(42, "floraforge.leaf.v1"))
        with self.assertRaises(ValueError):
            derived_seed(-1, "salt")
        self.assertLessEqual(derived_seed(1, "salt"), SEED_MAX)

    def test_quality_budgets(self):
        preview = resolve_quality("PREVIEW", 4, 5, True)
        final = resolve_quality("FINAL", 4, 5, False)
        self.assertEqual(preview.branch_levels, 3)
        self.assertEqual(preview.radial_segments, 8)
        self.assertEqual(preview.max_leaf_instances, 500)
        self.assertTrue(preview.instance_foliage)
        self.assertEqual(final.branch_levels, 5)
        self.assertEqual(final.radial_segments, 16)
        self.assertEqual(final.max_leaf_instances, 5000)
        self.assertFalse(final.instance_foliage)
        self.assertLess(preview.foliage_density_scale, final.foliage_density_scale)
        with self.assertRaises(ValueError):
            resolve_quality("DRAFT", 2, 2, True)
        with self.assertRaises(ValueError):
            resolve_quality("FINAL", 0, 2, True)


class SettingsAndPresetTests(unittest.TestCase):
    def test_apply_species_keeps_seeds_and_quality(self):
        settings = _settings()
        settings.seeds.global_seed = 99
        settings.quality.mode = "FINAL"
        apply_species(settings, get_preset("birch"))
        self.assertEqual(settings.species, "birch")
        self.assertEqual(settings.plant_type, "DECIDUOUS")
        self.assertEqual(settings.structure.height, 14.0)
        self.assertEqual(settings.structure.bark_style, "LIGHT")
        self.assertEqual(settings.branches.distribution, "ALTERNATE")
        self.assertEqual(settings.foliage.leaf_shape, "LANCEOLATE")
        self.assertEqual(settings.seeds.global_seed, 99)
        self.assertEqual(settings.quality.mode, "FINAL")

        apply_species(settings, get_preset("pine"))
        self.assertEqual(settings.plant_type, "CONIFEROUS")
        self.assertEqual(settings.foliage.leaf_type, "NEEDLE")
        self.assertEqual(settings.branches.distribution, "WHORLED")
        self.assertFalse(settings.roots.enabled)
        apply_species(settings, get_preset("surface_roots"))
        self.assertTrue(settings.roots.enabled)
        self.assertEqual(settings.foliage.leaf_type, "NONE")
        self.assertEqual(settings.branches.count, 0)

    def test_validate_ignores_unknown_and_defaults_missing(self):
        data = default_settings()
        data["future_group"] = {"anything": 1}
        data["structure"] = dict(data["structure"])
        data["structure"]["future_field"] = 5
        del data["structure"]["height"]
        normalized = validate_settings(data)
        self.assertNotIn("future_group", normalized)
        self.assertNotIn("future_field", normalized["structure"])
        self.assertEqual(normalized["structure"]["height"], 10.0)
        data["foliage"] = dict(data["foliage"])
        data["foliage"]["leaf_type"] = "METAL"
        with self.assertRaises(PresetError):
            validate_settings(data)

    def test_reset_restores_oak(self):
        settings = _settings()
        apply_species(settings, get_preset("poplar"))
        settings.seeds.global_seed = 50
        settings.preset_name = "Keep"
        reset_settings(settings)
        self.assertEqual(settings.species, "oak")
        self.assertEqual(settings.structure.height, 10.0)
        self.assertEqual(settings.seeds.global_seed, 1)
        self.assertEqual(settings.quality.mode, "PREVIEW")
        self.assertEqual(settings.preset_name, "")
        self.assertEqual(capture_settings(settings)["species"], "oak")

    def test_preset_files_round_trip_and_reject_bad_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            saved = save_preset(directory, "  Market   Oak  ", default_settings(), overwrite=False)
            self.assertEqual(saved.preset_id, "market_oak")
            self.assertEqual(saved.name, "Market Oak")
            with self.assertRaises(PresetError):
                save_preset(directory, "Market Oak", default_settings(), overwrite=False)
            changed = default_settings()
            changed["structure"] = dict(changed["structure"])
            changed["structure"]["height"] = 6.5
            save_preset(directory, "Market Oak", changed, overwrite=True)
            name, loaded = load_preset(directory, "market_oak")
            self.assertEqual(name, "Market Oak")
            self.assertEqual(loaded["structure"]["height"], 6.5)

            listed = list_presets(directory)
            self.assertEqual([item.preset_id for item in listed], ["market_oak"])
            broken = directory / "broken.json"
            broken.write_text("{", encoding="utf-8")
            broken_info = next(item for item in list_presets(directory) if item.preset_id == "broken")
            self.assertIsNotNone(broken_info.error)

            with self.assertRaises(PresetError):
                load_preset(directory, "../secret")
            with self.assertRaises(PresetError):
                load_preset(directory, "NONE")
            with self.assertRaises(PresetError):
                clean_name("   ")
            with self.assertRaises(PresetError):
                clean_name("!!!")

    def test_export_file_and_format_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            destination = directory / "pine.json"
            settings = _settings()
            apply_species(settings, get_preset("pine"))
            write_preset_file(destination, "North Pine", capture_settings(settings))
            name, loaded = read_preset_file(destination)
            self.assertEqual(name, "North Pine")
            self.assertEqual(loaded["species"], "pine")
            self.assertEqual(loaded["foliage"]["needle_grouping"], "CLUSTER")

            payload = json.loads(destination.read_text(encoding="utf-8"))
            payload["format_version"] = 99
            destination.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(PresetError):
                read_preset_file(destination)

            huge = directory / "huge.json"
            huge.write_bytes(b"{" + b" " * (256 * 1024))
            with self.assertRaises(PresetError):
                read_preset_file(huge)

            delete_preset(directory, "does_not_exist") if False else None
            save_preset(directory, "Temp", default_settings(), overwrite=False)
            delete_preset(directory, "temp")
            self.assertFalse((directory / "temp.json").exists())
            with self.assertRaises(PresetError):
                delete_preset(directory, "temp")


class InterfaceContractTests(unittest.TestCase):
    def _draw(self, function, settings):
        layout = RecordingLayout()
        function(layout, settings)
        return layout.log

    def test_panels_reference_real_properties_and_operators(self):
        settings = _settings()
        generator = self._draw(draw_generator, settings)
        self.assertIn("floraforge.apply_species", generator["ops"])
        self.assertIn("floraforge.generate", generator["ops"])
        self.assertIn("floraforge.regenerate", generator["ops"])
        self.assertIn("floraforge.clear", generator["ops"])
        self.assertIn("floraforge.randomize_seeds", generator["ops"])
        self.assertIn("floraforge.reset_settings", generator["ops"])
        self.assertIn("trunk_seed", generator["props"])
        self.assertIn("lock_leaf", generator["props"])

        settings.seeds.use_subsystem_seeds = False
        derived = self._draw(draw_generator, settings)
        self.assertNotIn("trunk_seed", derived["props"])
        self.assertTrue(any("global seed" in label for label in derived["labels"]))

        structure = self._draw(draw_structure, settings)
        self.assertIn("crown_shape", structure["props"])
        self.assertIn("base_flare", structure["props"])
        branches = self._draw(draw_branches, settings)
        self.assertEqual(branches["props"].count("density"), 1)
        presets = self._draw(draw_presets, settings)
        for operator in (
            "floraforge.save_preset",
            "floraforge.load_preset",
            "floraforge.delete_preset",
            "floraforge.import_preset",
            "floraforge.export_preset",
        ):
            self.assertIn(operator, presets["ops"])

    def test_foliage_and_quality_layout_follow_the_settings(self):
        settings = _settings()
        broadleaf = self._draw(draw_foliage, settings)
        self.assertIn("leaf_shape", broadleaf["props"])
        self.assertNotIn("needle_grouping", broadleaf["props"])

        settings.foliage.leaf_type = "NEEDLE"
        settings.foliage.needle_grouping = "SINGLE"
        needles = self._draw(draw_foliage, settings)
        self.assertIn("needle_grouping", needles["props"])
        self.assertNotIn("leaf_shape", needles["props"])
        self.assertNotIn("needles_per_cluster", needles["props"])
        settings.foliage.needle_grouping = "CLUSTER"
        clustered = self._draw(draw_foliage, settings)
        self.assertIn("needles_per_cluster", clustered["props"])

        settings.foliage.leaf_type = "NONE"
        bare = self._draw(draw_foliage, settings)
        self.assertNotIn("leaf_shape", bare["props"])
        self.assertNotIn("needle_grouping", bare["props"])
        self.assertIn("density", bare["props"])

        roots = self._draw(draw_roots, settings)
        self.assertIn("enabled", roots["props"])
        self.assertIn("root_type", roots["props"])

        preview = self._draw(draw_quality, settings)
        self.assertTrue(any("caps branch levels" in label for label in preview["labels"]))
        settings.quality.mode = "FINAL"
        final = self._draw(draw_quality, settings)
        self.assertTrue(any("full leaf budget" in label for label in final["labels"]))


if __name__ == "__main__":
    unittest.main()
