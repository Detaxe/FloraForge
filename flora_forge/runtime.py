# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package identity shared by registration, preferences, and preset paths.

``ADDON_VERSION`` must match ``version`` in ``blender_manifest.toml``.
"""

ADDON_VERSION = "1.0.0"


def addon_package() -> str:
    """Return the add-on package name, including the extension repository prefix.

    ``runtime`` is a module, so its ``__package__`` is already the parent
    package and its ``__name__`` ends in ``.runtime``. The parent name differs
    between a user repository and a system repository, so it must not be
    hardcoded.
    """
    module_name = __name__
    parent, dot, name = module_name.rpartition(".")
    if not dot or name != "runtime" or parent == "":
        raise RuntimeError(f"Unexpected FloraForge module path: {module_name}")
    return parent
