# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The parameter schema shared by the interface, presets, and generators.

Property definitions in Blender read their defaults and limits from these
fields. A preset that drifts outside the schema is rejected before it can
change the scene.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .errors import PresetError
from .random_utils import SEED_MAX

# Float32 values read back from Blender can sit a hair outside a bound.
_FLOAT_EPSILON = 1.0e-5


@dataclass(frozen=True)
class Choice:
    """One entry of an enumeration property."""

    id: str
    label: str
    description: str


@dataclass(frozen=True)
class FieldSpec:
    """One persisted FloraForge parameter."""

    name: str
    label: str
    description: str
    kind: str
    default: object
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[Choice, ...] = ()

    def __post_init__(self) -> None:
        if self.kind not in {"float", "int", "bool", "enum"}:
            raise ValueError(f"Unsupported field kind: {self.kind}")
        self.coerce(self.default)

    def coerce(self, value: object) -> object:
        """Return a schema-legal value or raise ``PresetError``."""
        try:
            return self._coerce(value)
        except ValueError as exc:
            raise PresetError(str(exc)) from exc

    def _coerce(self, value: object) -> object:
        if self.kind == "bool":
            if not isinstance(value, bool):
                raise ValueError(f"{self.label} must be true or false")
            return value
        if self.kind == "int":
            return self._coerce_int(value)
        if self.kind == "float":
            return self._coerce_float(value)
        if self.kind == "enum":
            return self._coerce_enum(value)
        raise ValueError(f"Unsupported field kind: {self.kind}")

    def _coerce_int(self, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{self.label} must be an integer")
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{self.label} must be an integer")
        number = int(value)
        if self.minimum is not None and number < self.minimum:
            raise ValueError(f"{self.label} must be at least {int(self.minimum)}")
        if self.maximum is not None and number > self.maximum:
            raise ValueError(f"{self.label} must be at most {int(self.maximum)}")
        return number

    def _coerce_float(self, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{self.label} must be a number")
        number = float(value)
        if self.minimum is not None and number < self.minimum - _FLOAT_EPSILON:
            raise ValueError(f"{self.label} must be at least {self.minimum:g}")
        if self.maximum is not None and number > self.maximum + _FLOAT_EPSILON:
            raise ValueError(f"{self.label} must be at most {self.maximum:g}")
        if self.minimum is not None and number < self.minimum:
            number = float(self.minimum)
        if self.maximum is not None and number > self.maximum:
            number = float(self.maximum)
        return number

    def _coerce_enum(self, value: object) -> str:
        allowed = {choice.id: choice for choice in self.choices}
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f"{self.label} has an unsupported value")
        if self.default not in allowed:
            raise ValueError(f"{self.label} default is not a choice")
        return value


def _enum_items(field: FieldSpec) -> list[tuple[str, str, str]]:
    return [(choice.id, choice.label, choice.description) for choice in field.choices]


PLANT_TYPE_FIELD = FieldSpec(
    name="plant_type",
    label="Plant Type",
    description="Category of vegetation to generate",
    kind="enum",
    default="DECIDUOUS",
    choices=(
        Choice("DECIDUOUS", "Deciduous Tree", "Broadleaf trees such as oak, birch, maple, and poplar"),
        Choice("CONIFEROUS", "Coniferous Tree", "Needle-bearing trees such as pine, spruce, and fir"),
        Choice("BUSH", "Bush", "Woody shrubs with foliage close to the ground"),
        Choice("PLANT", "Plant", "A small herbaceous plant"),
        Choice("ROOTS", "Roots", "A root system with a short stump"),
    ),
)

STRUCTURE_FIELDS = (
    FieldSpec(
        "height",
        "Height",
        "Total height from the ground to the tip",
        "float",
        10.0,
        0.2,
        80.0,
    ),
    FieldSpec(
        "base_radius",
        "Base Radius",
        "Trunk radius at the ground, before the base flare is added",
        "float",
        0.35,
        0.01,
        3.0,
    ),
    FieldSpec(
        "top_radius",
        "Top Radius",
        "Trunk radius at the tip",
        "float",
        0.08,
        0.002,
        1.5,
    ),
    FieldSpec(
        "taper",
        "Taper",
        "How long the trunk stays thick before it narrows. Higher values keep more of the base radius",
        "float",
        0.72,
        0.0,
        1.0,
    ),
    FieldSpec(
        "curvature",
        "Curvature",
        "Strength of the smooth bend along the trunk",
        "float",
        0.18,
        0.0,
        1.0,
    ),
    FieldSpec(
        "lean_angle",
        "Lean",
        "Tilt of the trunk away from vertical",
        "float",
        math.radians(4.0),
        0.0,
        math.radians(35.0),
    ),
    FieldSpec(
        "irregularity",
        "Irregularity",
        "Low-frequency variation of the trunk path and cross-section",
        "float",
        0.28,
        0.0,
        1.0,
    ),
    FieldSpec(
        "surface_detail",
        "Surface Detail",
        "Fine unevenness of the bark surface",
        "float",
        0.22,
        0.0,
        1.0,
    ),
    FieldSpec(
        "base_flare",
        "Base Flare",
        "Extra widening where the trunk meets the ground",
        "float",
        0.45,
        0.0,
        1.0,
    ),
    FieldSpec(
        "crown_height",
        "Crown Height",
        "Vertical size of the leafy or needle crown. A taller crown is clamped to the plant height",
        "float",
        7.5,
        0.05,
        80.0,
    ),
    FieldSpec(
        "crown_width",
        "Crown Width",
        "Widest horizontal size of the crown",
        "float",
        12.0,
        0.05,
        60.0,
    ),
    FieldSpec(
        "crown_shape",
        "Crown Shape",
        "Silhouette that guides how far branches and foliage may reach",
        "enum",
        "SPREADING",
        choices=(
            Choice("ROUND", "Round", "A circular crown, widest at the middle"),
            Choice("OVAL", "Oval", "A tall rounded crown that stays wide away from the middle"),
            Choice("CONICAL", "Conical", "Wide at the bottom of the crown and pointed at the top"),
            Choice("COLUMNAR", "Columnar", "A narrow upright crown with a rounded top"),
            Choice("SPREADING", "Spreading", "A wide crown whose bulk sits below the middle"),
            Choice("IRREGULAR", "Irregular", "An oval crown pushed off-center by the detail seed"),
            Choice("WEEPING", "Weeping", "A crown that is narrow on top and widest low down"),
        ),
    ),
    FieldSpec(
        "asymmetry",
        "Asymmetry",
        "How far an irregular crown may depart from a symmetric silhouette",
        "float",
        0.22,
        0.0,
        1.0,
    ),
    FieldSpec(
        "bark_style",
        "Bark",
        "Bark material family for the trunk and branches",
        "enum",
        "BARK",
        choices=(
            Choice("BARK", "Bark", "A neutral mid-tone bark"),
            Choice("LIGHT", "Light Bark", "A pale bark, as on birch or poplar"),
            Choice("DARK", "Dark Bark", "A dark, rough bark"),
        ),
    ),
)

BRANCH_FIELDS = (
    FieldSpec(
        "count",
        "Branch Count",
        "Primary branches attached to the trunk. Zero keeps a trunk without branches",
        "int",
        7,
        0,
        48,
    ),
    FieldSpec(
        "levels",
        "Branch Levels",
        "Generations of child branches. Preview generation caps this at 3",
        "int",
        4,
        1,
        6,
    ),
    FieldSpec(
        "angle",
        "Branch Angle",
        "Angle between a child branch and the direction of its parent",
        "float",
        math.radians(58.0),
        0.0,
        math.radians(150.0),
    ),
    FieldSpec(
        "length",
        "Branch Length",
        "Child length as a fraction of the parent length",
        "float",
        0.62,
        0.05,
        1.25,
    ),
    FieldSpec(
        "thickness",
        "Branch Thickness",
        "Child radius as a fraction of the parent radius at the joint",
        "float",
        0.48,
        0.05,
        0.95,
    ),
    FieldSpec(
        "curvature",
        "Branch Curvature",
        "Smooth bend along each branch",
        "float",
        0.35,
        0.0,
        1.0,
    ),
    FieldSpec(
        "distribution",
        "Distribution",
        "How attachment points are arranged around the parent",
        "enum",
        "SCATTERED",
        choices=(
            Choice("WHORLED", "Whorled", "A ring of branches at each level, typical of conifers"),
            Choice("ALTERNATE", "Alternate", "One branch at a time, alternating sides"),
            Choice("OPPOSITE", "Opposite", "Branches in facing pairs"),
            Choice("SCATTERED", "Scattered", "An uneven spread around the parent"),
        ),
    ),
    FieldSpec(
        "density",
        "Branch Density",
        "How much of the crown length carries branches",
        "float",
        0.62,
        0.0,
        1.0,
    ),
    FieldSpec(
        "taper",
        "Branch Taper",
        "How quickly a branch narrows toward its tip",
        "float",
        0.78,
        0.0,
        1.0,
    ),
)

FOLIAGE_FIELDS = (
    FieldSpec(
        "leaf_type",
        "Leaf Type",
        "Broad leaves, needles, or no foliage",
        "enum",
        "BROADLEAF",
        choices=(
            Choice("BROADLEAF", "Broadleaf", "Flat leaves for deciduous plants and shrubs"),
            Choice("NEEDLE", "Needle", "Needles for conifers"),
            Choice("NONE", "None", "Do not create foliage"),
        ),
    ),
    FieldSpec(
        "leaf_shape",
        "Leaf Shape",
        "Outline used for broad leaves",
        "enum",
        "ROUNDED",
        choices=(
            Choice("OVAL", "Oval", "A simple oval leaf"),
            Choice("ELLIPTICAL", "Elliptical", "A longer ellipse, pointed at both ends"),
            Choice("ROUNDED", "Rounded", "A broad leaf with a rounded tip"),
            Choice("LANCEOLATE", "Lanceolate", "A narrow lance-shaped leaf"),
        ),
    ),
    FieldSpec(
        "leaf_size",
        "Size",
        "Length of one leaf, or of one needle, in meters",
        "float",
        0.11,
        0.01,
        0.45,
    ),
    FieldSpec(
        "density",
        "Density",
        "How fully the crown is filled. Preview multiplies this by a smaller budget",
        "float",
        0.72,
        0.0,
        1.0,
    ),
    FieldSpec(
        "variation",
        "Variation",
        "Random differences in scale and rotation between leaves",
        "float",
        0.35,
        0.0,
        1.0,
    ),
    FieldSpec(
        "orientation",
        "Orientation",
        "How leaves or needles are aligned",
        "enum",
        "RANDOM",
        choices=(
            Choice("WORLD_UP", "World Up", "Tips point upward"),
            Choice("FOLLOW_BRANCH", "Follow Branch", "Follow the branch that carries them"),
            Choice("RANDOM", "Random", "A seeded scatter of directions"),
            Choice("DROOP", "Droop", "Hang below the branch"),
        ),
    ),
    FieldSpec(
        "distribution",
        "Distribution",
        "Where foliage is placed along a branch",
        "enum",
        "CLUSTERED",
        choices=(
            Choice("TIPS", "Tips", "Gather foliage near branch tips"),
            Choice("ALONG", "Along Branch", "Spread foliage along the branch"),
            Choice("CLUSTERED", "Clustered", "Gather foliage into clumps"),
        ),
    ),
    FieldSpec(
        "clustering",
        "Clustering",
        "How tightly foliage gathers into clumps",
        "float",
        0.7,
        0.0,
        1.0,
    ),
    FieldSpec(
        "color_variation",
        "Color Variation",
        "How far individual leaves may shift from the foliage color",
        "float",
        0.18,
        0.0,
        1.0,
    ),
    FieldSpec(
        "foliage_material",
        "Foliage Material",
        "Material family for leaves or needles",
        "enum",
        "GREEN",
        choices=(
            Choice("GREEN", "Green Leaves", "A living green"),
            Choice("AUTUMN", "Autumn Leaves", "Yellow, orange, and red leaves"),
            Choice("PINE", "Pine Needles", "A deep conifer green"),
            Choice("DRY", "Dry Leaves", "A brown, dried leaf color"),
        ),
    ),
    FieldSpec(
        "needle_grouping",
        "Needle Grouping",
        "Single needles, or a fascicle of several needles",
        "enum",
        "CLUSTER",
        choices=(
            Choice("SINGLE", "Single", "One needle at each attachment"),
            Choice("CLUSTER", "Cluster", "A fascicle of several needles"),
        ),
    ),
    FieldSpec(
        "needles_per_cluster",
        "Needles per Cluster",
        "Needles in one fascicle when grouping is set to Cluster",
        "int",
        3,
        2,
        8,
    ),
)

ROOT_FIELDS = (
    FieldSpec(
        "enabled",
        "Enable Roots",
        "Build a root system from the base of the trunk",
        "bool",
        False,
    ),
    FieldSpec(
        "count",
        "Root Count",
        "Number of primary roots",
        "int",
        5,
        1,
        24,
    ),
    FieldSpec(
        "length",
        "Root Length",
        "Length of a primary root",
        "float",
        2.4,
        0.05,
        40.0,
    ),
    FieldSpec(
        "thickness",
        "Root Thickness",
        "Radius of a primary root where it meets the trunk",
        "float",
        0.12,
        0.005,
        1.0,
    ),
    FieldSpec(
        "spread",
        "Root Spread",
        "Horizontal reach. Lower values grow more downward",
        "float",
        0.75,
        0.0,
        1.0,
    ),
    FieldSpec(
        "curvature",
        "Root Curvature",
        "Smooth bend along each root",
        "float",
        0.4,
        0.0,
        1.0,
    ),
    FieldSpec(
        "irregularity",
        "Root Irregularity",
        "Uneven thickness and direction along the roots",
        "float",
        0.35,
        0.0,
        1.0,
    ),
    FieldSpec(
        "root_type",
        "Root Type",
        "Growth habit of the root system",
        "enum",
        "SURFACE",
        choices=(
            Choice("SURFACE", "Surface", "Roots that stay near the ground and spread outward"),
            Choice("DEEP", "Deep", "Roots that descend under the trunk"),
            Choice("RADIAL", "Radial", "Roots spaced evenly around the trunk"),
            Choice("IRREGULAR", "Irregular", "Uneven roots with stronger bends"),
        ),
    ),
)

QUALITY_FIELDS = (
    FieldSpec(
        "mode",
        "Quality",
        "Preview uses a lighter mesh budget. Final uses the full budget",
        "enum",
        "PREVIEW",
        choices=(
            Choice("PREVIEW", "Preview", "Fewer segments, at most 3 branch levels, and a smaller leaf budget"),
            Choice("FINAL", "Final", "The requested branch levels and the full leaf budget"),
        ),
    ),
    FieldSpec(
        "geometry_detail",
        "Geometry Detail",
        "Resolution of trunks, branches, and roots. 1 is coarsest and 4 is finest",
        "int",
        2,
        1,
        4,
    ),
    FieldSpec(
        "leaf_optimization",
        "Leaf Optimization",
        "Reuse one mesh per leaf shape and instance it through the crown",
        "bool",
        True,
    ),
)

SEED_FIELDS = (
    FieldSpec(
        "global_seed",
        "Seed",
        "Reproduces the whole plant when independent subsystem seeds are off",
        "int",
        1,
        0,
        SEED_MAX,
    ),
    FieldSpec(
        "use_subsystem_seeds",
        "Independent Seeds",
        "Give the trunk, branches, foliage, and detail their own seeds. When off, those streams are derived from the global seed",
        "bool",
        True,
    ),
    FieldSpec(
        "trunk_seed",
        "Trunk Seed",
        "Seed for the trunk path and surface. Used when independent seeds are on",
        "int",
        1,
        0,
        SEED_MAX,
    ),
    FieldSpec(
        "lock_trunk",
        "Lock Trunk",
        "Keep the trunk seed when randomizing",
        "bool",
        False,
    ),
    FieldSpec(
        "branch_seed",
        "Branch Seed",
        "Seed for branch placement and shape. Used when independent seeds are on",
        "int",
        1,
        0,
        SEED_MAX,
    ),
    FieldSpec(
        "lock_branch",
        "Lock Branches",
        "Keep the branch seed when randomizing",
        "bool",
        False,
    ),
    FieldSpec(
        "leaf_seed",
        "Leaf Seed",
        "Seed for foliage placement. Used when independent seeds are on",
        "int",
        1,
        0,
        SEED_MAX,
    ),
    FieldSpec(
        "lock_leaf",
        "Lock Foliage",
        "Keep the foliage seed when randomizing",
        "bool",
        False,
    ),
    FieldSpec(
        "detail_seed",
        "Detail Seed",
        "Seed for bark noise and irregular crown offset. Used when independent seeds are on",
        "int",
        1,
        0,
        SEED_MAX,
    ),
    FieldSpec(
        "lock_detail",
        "Lock Detail",
        "Keep the detail seed when randomizing",
        "bool",
        False,
    ),
)

GROUPS = (
    ("seeds", SEED_FIELDS),
    ("structure", STRUCTURE_FIELDS),
    ("branches", BRANCH_FIELDS),
    ("foliage", FOLIAGE_FIELDS),
    ("roots", ROOT_FIELDS),
    ("quality", QUALITY_FIELDS),
)


def field_map(fields: tuple[FieldSpec, ...]) -> dict[str, FieldSpec]:
    return {field.name: field for field in fields}


def enum_items(field: FieldSpec) -> list[tuple[str, str, str]]:
    """Blender enum items for a schema field."""
    return _enum_items(field)
