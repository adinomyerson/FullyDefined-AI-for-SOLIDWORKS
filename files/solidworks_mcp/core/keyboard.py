"""Import and resolve the user's SolidWorks keyboard shortcuts.

SolidWorks lets users customize keyboard shortcuts.  The copied list from
Tools > Customize > Keyboard is persisted separately from server settings so
package updates cannot overwrite it.
"""

import csv
import json
import logging
import os
import re
import tempfile
from pathlib import Path

from . import settings

logger = logging.getLogger(__name__)
FILE_NAME = "keyboard_shortcuts.json"


def normalize_shortcut(value: str) -> str:
    """Normalize spellings such as ``Ctrl + B`` and ``control+b`` alike."""
    text = str(value or "").strip()
    if not text:
        return ""
    tokens = [re.sub(r"\s+", "", part).casefold() for part in text.split("+")]
    aliases = {"control": "ctrl", "ctl": "ctrl", "option": "alt"}
    tokens = [aliases.get(token, token) for token in tokens if token]
    if not tokens:
        return ""
    modifiers = [name for name in ("ctrl", "alt", "shift") if name in tokens]
    keys = [token for token in tokens if token not in {"ctrl", "alt", "shift"}]
    return "+".join(modifiers + keys)


def normalize_name(value: str) -> str:
    """Normalize a command label for lookup, including copied enum-style names."""
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def shortcut_file() -> Path:
    return settings.home() / FILE_NAME


def load_shortcuts() -> dict:
    """Return {authoritative: bool, shortcuts: {normalized shortcut: command key}}."""
    path = shortcut_file()
    try:
        with path.open(encoding="utf-8") as stream:
            saved = json.load(stream)
        if not isinstance(saved, dict) or not isinstance(saved.get("shortcuts", {}), dict):
            raise ValueError("expected a JSON object with a shortcuts object")
        shortcuts = {}
        for shortcut, command in saved.get("shortcuts", {}).items():
            key = normalize_shortcut(shortcut)
            if key and isinstance(command, str) and command.strip():
                shortcuts[key] = command.strip()
        return {"authoritative": bool(saved.get("authoritative", False)), "shortcuts": shortcuts}
    except FileNotFoundError:
        return {"authoritative": False, "shortcuts": {}}
    except Exception as exc:
        logger.warning("Ignoring %s: %s", path, exc)
        return {"authoritative": False, "shortcuts": {}}


def save_shortcuts(shortcuts: dict, authoritative: bool = True) -> None:
    """Atomically replace the imported map, leaving a valid file if interrupted."""
    path = shortcut_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "authoritative": bool(authoritative), "shortcuts": shortcuts}
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False,
                                         prefix=f"{path.name}.", suffix=".tmp") as stream:
            temp_path = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _command_lookup(commands: dict) -> dict:
    lookup = {}
    for key, entry in commands.items():
        for name in (key, entry["name"], *entry.get("aliases", ())):
            normalized = normalize_name(name)
            if normalized:
                lookup[normalized] = key
    return lookup


def parse_shortcut_list(text: str, commands: dict) -> dict:
    """Parse a tab/comma-separated Copy List table, keeping supported commands only.

    SolidWorks copies Category, Command, and Shortcut(s) columns.  Two-column
    Command/Shortcut tables are accepted as well.  Returns imported mappings
    and a short summary; duplicate shortcut assignments are rejected.
    """
    lookup = _command_lookup(commands)
    raw_rows = [line for line in str(text or "").splitlines() if line.strip()]
    if not raw_rows:
        return {"shortcuts": {}, "matched": 0, "unmatched": 0, "unmatched_commands": []}

    delimiter = "\t" if any("\t" in line for line in raw_rows) else ","
    rows = list(csv.reader(raw_rows, delimiter=delimiter))
    rows = [[cell.strip().strip('"') for cell in row] for row in rows]
    header = [normalize_name(cell) for cell in rows[0]]
    command_col = next((i for i, name in enumerate(header) if name in {"command", "commands"}), None)
    shortcut_col = next((i for i, name in enumerate(header) if name in {"shortcut", "shortcuts"}), None)
    if command_col is not None and shortcut_col is not None:
        data_rows = rows[1:]
    else:
        command_col, shortcut_col = (1, 2) if len(rows[0]) >= 3 else (0, 1)
        data_rows = rows

    imported, sources, unmatched_commands = {}, {}, []
    matched = 0
    for row in data_rows:
        if max(command_col, shortcut_col) >= len(row):
            continue
        command_text, shortcut_text = row[command_col], row[shortcut_col]
        command = lookup.get(normalize_name(command_text))
        if command is None:
            if command_text and shortcut_text:
                unmatched_commands.append(command_text)
            continue
        shortcuts = [normalize_shortcut(part) for part in re.split(r"\s*[;,]\s*", shortcut_text) if part.strip()]
        shortcuts = [shortcut for shortcut in shortcuts if shortcut]
        if not shortcuts:
            continue
        matched += 1
        for shortcut in shortcuts:
            previous = imported.get(shortcut)
            if previous and previous != command:
                raise ValueError(f"shortcut {shortcut!r} is assigned to both {sources[shortcut]!r} and "
                                 f"{command_text!r}")
            imported[shortcut] = command
            sources[shortcut] = command_text

    return {"shortcuts": imported, "matched": matched, "unmatched": len(unmatched_commands),
            "unmatched_commands": list(dict.fromkeys(unmatched_commands))[:20]}
