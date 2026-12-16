# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seeded randomness that never touches Python's global random state.

The same seed always rebuilds the same stream. Subsystem streams are named
with a salt so their order of creation does not matter. Salts are part of the
reproducibility contract: changing one changes every plant that derives that
stream from the global seed.
"""

from __future__ import annotations

import hashlib
import random

SEED_MAX = 2_147_483_647

TRUNK_SALT = "floraforge.trunk.v1"
BRANCH_SALT = "floraforge.branch.v1"
LEAF_SALT = "floraforge.leaf.v1"
DETAIL_SALT = "floraforge.detail.v1"


def clamp_seed(seed: int) -> int:
    """Return ``seed`` when it fits in a Blender integer property."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("Seed must be an integer")
    if seed < 0 or seed > SEED_MAX:
        raise ValueError(f"Seed must be between 0 and {SEED_MAX}")
    return seed


def derived_seed(seed: int, salt: str) -> int:
    """Mix a seed and a salt into a new seed.

    The mix uses SHA-256 so the result does not depend on the process-wide
    random generator or on hash randomization.
    """
    base = clamp_seed(seed)
    if not isinstance(salt, str) or salt == "":
        raise ValueError("Salt must be a non-empty string")
    digest = hashlib.sha256(f"{base}:{salt}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & SEED_MAX


def effective_seed(
    *,
    global_seed: int,
    subsystem_seed: int,
    salt: str,
    use_subsystem: bool,
) -> int:
    """Resolve the seed a generator should actually consume.

    Independent subsystem seeds replace the global seed. Otherwise the
    subsystem value is ignored and the stream is derived from the global seed.
    """
    if use_subsystem:
        return clamp_seed(subsystem_seed)
    return derived_seed(global_seed, salt)


class FloraRandom:
    """A private random stream owned by one FloraForge generation step."""

    def __init__(self, seed: int):
        self.seed = clamp_seed(seed)
        self._rng = random.Random(self.seed)

    @classmethod
    def from_system_entropy(cls) -> FloraRandom:
        """Build a stream from OS entropy for the Randomize action.

        ``random.SystemRandom`` reads the operating system and does not advance
        Python's global ``random`` generator.
        """
        number = random.SystemRandom().randrange(0, SEED_MAX + 1)
        return cls(number)

    def fork(self, salt: str) -> FloraRandom:
        """Return a child stream that does not consume this stream."""
        return FloraRandom(derived_seed(self.seed, salt))

    def random(self) -> float:
        return self._rng.random()

    def uniform(self, low: float, high: float) -> float:
        return self._rng.uniform(low, high)

    def randint(self, low: int, high: int) -> int:
        return self._rng.randint(low, high)

    def choice(self, sequence):
        return self._rng.choice(sequence)

    def gauss(self, mu: float, sigma: float) -> float:
        return self._rng.gauss(mu, sigma)
