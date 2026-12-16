# SPDX-FileCopyrightText: 2026 FloraForge Contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""JSON preset files.

User presets are stored outside the add-on directory. Blender may replace that
directory on upgrade, and a system repository is not writable. The caller
chooses the directory. This module checks names and paths so a preset id cannot
escape that directory.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import PresetError
from .settings_io import validate_settings

PRESET_FORMAT = "floraforge-preset"
PRESET_FORMAT_VERSION = 1
MAX_PRESET_BYTES = 256 * 1024
_ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_-]{0,62})$")


@dataclass(frozen=True)
class PresetInfo:
    """One file in a preset directory."""

    preset_id: str
    name: str
    path: Path
    error: str | None = None


def clean_name(name: object) -> str:
    """Collapse whitespace and reject a name that cannot be saved."""
    if not isinstance(name, str):
        raise PresetError("Preset name must be text")
    cleaned = " ".join(name.split())
    if cleaned == "":
        raise PresetError("Enter a preset name before saving")
    if len(cleaned) > 64:
        raise PresetError("Preset name must be 64 characters or fewer")
    if any(ord(character) < 32 for character in cleaned):
        raise PresetError("Preset name contains unsupported characters")
    if re.search(r"[0-9A-Za-z]", cleaned) is None:
        raise PresetError("Preset name must include a letter or number")
    return cleaned


def slugify(name: str) -> str:
    """Build a filesystem id from a display name."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    slug = slug[:48].strip("_")
    if slug == "" or slug.upper() == "NONE":
        slug = "preset"
    return slug


def _path_for(directory: Path, preset_id: str) -> Path:
    if not isinstance(preset_id, str) or _ID_RE.fullmatch(preset_id) is None:
        raise PresetError("Preset id contains unsupported characters")
    root = directory.resolve()
    path = (root / f"{preset_id}.json").resolve()
    if path.parent != root:
        raise PresetError("Preset id is not allowed")
    return path


def _read_json(path: Path) -> object:
    if not path.is_file():
        raise PresetError("Preset could not be found")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise PresetError("Preset could not be read") from exc
    if size > MAX_PRESET_BYTES:
        raise PresetError("Preset file is too large")
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PresetError("Preset file is not valid JSON") from exc


def _write_atomic(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(document, indent=2, sort_keys=True) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(path)
    except OSError as exc:
        try:
            if temporary.exists():
                temporary.unlink()
        except OSError:
            pass
        raise PresetError("Preset could not be written") from exc


def parse_document(raw: object) -> tuple[str, dict]:
    """Return the display name and raw settings object from a preset document."""
    if not isinstance(raw, dict):
        raise PresetError("Preset file must contain a JSON object")
    if raw.get("format") != PRESET_FORMAT:
        raise PresetError("This file is not a FloraForge preset")
    if raw.get("format_version") != PRESET_FORMAT_VERSION:
        raise PresetError("This preset uses an unsupported FloraForge format")
    name = clean_name(raw.get("name"))
    settings = raw.get("settings")
    if not isinstance(settings, dict):
        raise PresetError("Preset settings are missing")
    return name, settings


def document_for(name: str, settings: object) -> dict:
    """Validate settings and wrap them in the preset file format."""
    cleaned = clean_name(name)
    return {
        "format": PRESET_FORMAT,
        "format_version": PRESET_FORMAT_VERSION,
        "name": cleaned,
        "settings": validate_settings(settings),
    }


def save_preset(directory: Path, name: str, settings: object, *, overwrite: bool) -> PresetInfo:
    """Write a user preset. Existing files are kept unless ``overwrite`` is set."""
    document = document_for(name, settings)
    preset_id = slugify(document["name"])
    path = _path_for(directory, preset_id)
    if path.exists() and not overwrite:
        raise PresetError(
            f"Preset '{document['name']}' already exists. Enable Overwrite to replace it"
        )
    _write_atomic(path, document)
    return PresetInfo(preset_id, document["name"], path, None)


def load_preset(directory: Path, preset_id: str) -> tuple[str, dict]:
    """Read and validate a user preset."""
    path = _path_for(directory, preset_id)
    name, settings = parse_document(_read_json(path))
    return name, validate_settings(settings)


def delete_preset(directory: Path, preset_id: str) -> None:
    """Delete a user preset file. This cannot be undone from Blender's undo stack."""
    path = _path_for(directory, preset_id)
    if not path.is_file():
        raise PresetError("Preset could not be found")
    try:
        path.unlink()
    except OSError as exc:
        raise PresetError("Preset could not be deleted") from exc


def list_presets(directory: Path) -> list[PresetInfo]:
    """List preset files. Unreadable files are returned with an error message."""
    if not directory.exists():
        return []
    infos: list[PresetInfo] = []
    for path in sorted(directory.glob("*.json")):
        preset_id = path.stem
        if _ID_RE.fullmatch(preset_id) is None:
            continue
        try:
            name, _settings = load_preset(directory, preset_id)
        except PresetError as exc:
            infos.append(PresetInfo(preset_id, preset_id, path, str(exc)))
        else:
            infos.append(PresetInfo(preset_id, name, path, None))
    return infos


def read_preset_file(path: Path) -> tuple[str, dict]:
    """Import a preset from an arbitrary JSON path chosen by the user."""
    name, settings = parse_document(_read_json(path))
    return name, validate_settings(settings)


def write_preset_file(path: Path, name: str, settings: object) -> None:
    """Export the current settings to a JSON path chosen by the user."""
    _write_atomic(path, document_for(name, settings))
