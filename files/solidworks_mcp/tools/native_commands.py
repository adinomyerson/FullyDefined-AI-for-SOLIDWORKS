"""A small, reviewed bridge to native SOLIDWORKS commands.

The command IDs below are members of swCommands_e from the SOLIDWORKS API
Help.  They are deliberately allow-listed: agents cannot pass an arbitrary
integer to ISldWorks.RunCommand.  Parameterized modeling requests should use
FullyDefined's measured feature tools instead of opening interactive pages.
"""

from ..core import keyboard, model
from ..core.api import Err, ToolError, doc_type, ok, tool


# IDs and context notes are from the official swCommands_e enumeration:
# https://help.solidworks.com/2025/english/api/swcommands/SolidWorks.Interop.swcommands~SolidWorks.Interop.swcommands.swCommands_e.html
# Keyboard defaults are from SOLIDWORKS Design Help's keyboard shortcut pages;
# each user's imported Keyboard-tab list supersedes these defaults.
COMMANDS = {
    "rebuild": {
        "name": "Rebuild",
        "aliases": ("rebuild model",),
        "default_shortcuts": ("Ctrl+B",),
        "method": "edit_rebuild",
        "description": "Rebuild changed features through IModelDoc2.EditRebuild3.",
        "documents": (1, 2, 3),
    },
    "force_rebuild": {
        "name": "Force Rebuild",
        "aliases": ("rebuild all",),
        "default_shortcuts": ("Ctrl+Q",),
        "method": "force_rebuild",
        "description": "Force a rebuild through IModelDoc2.ForceRebuild3.",
        "documents": (1, 2, 3),
    },
    "extruded_boss_base": {
        "name": "Extruded Boss/Base",
        "aliases": ("extrude", "boss extrude", "boss-extrude", "extrusion"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 8,
        "description": "Open the native Boss-Extrude PropertyManager; a selected part sketch is required.",
        "documents": (1,),
    },
    "extruded_cut": {
        "name": "Extruded Cut",
        "aliases": ("cut extrude", "cut-extrude", "extrude cut"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 10,
        "description": "Open the native Cut-Extrude PropertyManager in a part.",
        "documents": (1,),
    },
    "fillet": {
        "name": "Fillet",
        "aliases": ("edge fillet", "round edge", "round edges"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 9,
        "description": "Open the native Fillet PropertyManager in a part; select edges first.",
        "documents": (1,),
    },
    "chamfer": {
        "name": "Chamfer",
        "aliases": ("edge chamfer", "bevel edge", "bevel edges"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 11,
        "description": "Open the native Chamfer PropertyManager in a part; select edges or faces first.",
        "documents": (1,),
    },
    "shell": {
        "name": "Shell",
        "aliases": ("hollow part", "hollow out"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 32,
        "description": "Open the native Shell PropertyManager in a part.",
        "documents": (1,),
    },
    "sketch": {
        "name": "Sketch",
        "aliases": ("start sketch", "begin sketch"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 45,
        "description": "Start a sketch on the selected plane or planar face.",
        "documents": (1, 2),
    },
    "fully_define_sketch": {
        "name": "Fully Define Sketch",
        "aliases": ("fully define", "fully constrain sketch", "fully constrained sketch"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 600,
        "description": "Open Fully Define Sketch for the active sketch.",
        "documents": (1, 2),
    },
    "exit_sketch": {
        "name": "Exit Sketch",
        "aliases": ("close sketch", "finish sketch", "end sketch"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 862,
        "description": "Exit the active sketch.",
        "documents": (1, 2),
    },
    "front_view": {
        "name": "Front View",
        "aliases": ("front", "front orientation"),
        "default_shortcuts": (),
        "method": "run_command",
        "command_id": 161,
        "description": "Show the Front standard view.",
        "documents": (1, 2, 3),
    },
    "full_screen": {
        "name": "Full Screen",
        "aliases": ("fullscreen", "full screen mode"),
        "default_shortcuts": ("F11",),
        "method": "run_command",
        "command_id": 619,
        "description": "Toggle SOLIDWORKS full-screen mode.",
        "documents": (1, 2, 3),
    },
}


def _name_lookup():
    return {keyboard.normalize_name(name): key
            for key, item in COMMANDS.items()
            for name in (key, item["name"], *item["aliases"])}


def _default_shortcuts():
    return {keyboard.normalize_shortcut(shortcut): key
            for key, item in COMMANDS.items()
            for shortcut in item.get("default_shortcuts", ())}


def _resolve(command: str):
    names = _name_lookup()
    normalized_name = keyboard.normalize_name(command)
    if normalized_name in names:
        return names[normalized_name], None

    shortcut = keyboard.normalize_shortcut(command)
    imported = keyboard.load_shortcuts()
    key = imported["shortcuts"].get(shortcut)
    if key in COMMANDS:
        return key, "imported"
    if not imported["authoritative"]:
        key = _default_shortcuts().get(shortcut)
        if key:
            return key, "documented_default"
    return None, None


def _active_shortcuts():
    imported = keyboard.load_shortcuts()
    if imported["authoritative"]:
        active = {key: [] for key in COMMANDS}
        source = "imported"
        mapping = imported["shortcuts"]
    else:
        active = {key: [] for key in COMMANDS}
        for key, item in COMMANDS.items():
            active[key].extend(item.get("default_shortcuts", ()))
        source = "documented_defaults"
        mapping = {}
    for shortcut, key in mapping.items():
        if key in active:
            active[key].append(shortcut.upper().replace("CTRL", "Ctrl").replace("ALT", "Alt")
                               .replace("SHIFT", "Shift"))
    return active, source


@tool(
    group="native_commands",
    description="List FullyDefined's curated SOLIDWORKS command names, aliases, active keyboard shortcuts, and whether each command uses a direct API call or opens a native PropertyManager. This is a static catalog and does not connect to or change SOLIDWORKS. Import a copied Keyboard-tab list with import_solidworks_shortcuts to use customized shortcuts.",
    params={"query": {"type": "string", "description": "Optional command name, alias, or shortcut to filter by."}},
)
def list_solidworks_commands(ctx, query=None):
    active, shortcut_source = _active_shortcuts()
    needle = str(query or "").strip().casefold()
    rows = []
    for key, item in COMMANDS.items():
        search = " ".join((key, item["name"], item["description"], *item["aliases"],
                           *active[key])).casefold()
        if needle and needle not in search:
            # A normalized key chord such as "Ctrl + B" should match too.
            if keyboard.normalize_shortcut(query) not in {
                keyboard.normalize_shortcut(shortcut) for shortcut in active[key]
            }:
                continue
        rows.append({"key": key, "name": item["name"], "aliases": list(item["aliases"]),
                     "active_shortcuts": active[key],
                     "documented_default_shortcuts": list(item.get("default_shortcuts", ())),
                     "execution": item["method"], "description": item["description"]})
    if not rows:
        raise ToolError(f"No supported SOLIDWORKS command matches {query!r}.", Err.INPUT,
                        {"supported": [item["name"] for item in COMMANDS.values()]})
    note = ("Imported shortcuts are authoritative; shortcuts not present in the imported list are not assumed."
            if shortcut_source == "imported" else
            "Shortcuts shown are documented defaults; your SOLIDWORKS settings may differ until imported.")
    return ok(note, {"commands": rows, "shortcut_source": shortcut_source})


@tool(
    group="native_commands",
    description="Run a reviewed SOLIDWORKS command by its name, alias, or keyboard shortcut. Rebuild commands use the direct document API; other entries open a native SOLIDWORKS command through ISldWorks.RunCommand after checking IsCommandEnabled. Use FullyDefined's parameterized feature tools when the request specifies dimensions; these native commands open interactive UI and do not simulate keys or run macros.",
    params={"command": {"type": "string", "description": "Supported command name, alias, or keyboard shortcut (for example 'fillet', 'Ctrl+B', or an imported custom shortcut)."}},
    required=["command"],
    needs="any",
)
def run_solidworks_command(ctx, command):
    key, shortcut_source = _resolve(command)
    if key is None:
        raise ToolError(f"Unknown SOLIDWORKS command or shortcut {command!r}. Call list_solidworks_commands to see "
                        "the supported catalog and active shortcuts.", Err.INPUT,
                        {"supported": [item["name"] for item in COMMANDS.values()]})
    item = COMMANDS[key]
    doc = ctx.doc
    kind = doc_type(doc)
    if kind not in item["documents"]:
        labels = {1: "part", 2: "assembly", 3: "drawing"}
        allowed = ", ".join(labels.get(value, str(value)) for value in item["documents"])
        raise ToolError(f"{item['name']} is supported for {allowed} documents, not the active "
                        f"{labels.get(kind, 'unknown')} document.", Err.INPUT,
                        {"command": key, "allowed_documents": allowed, "active_document_type": kind})

    if item["method"] == "edit_rebuild":
        try:
            rebuilt = bool(doc.EditRebuild3())
        except Exception as exc:
            raise ToolError(f"SOLIDWORKS could not rebuild changed features: {type(exc).__name__}: {exc}",
                            Err.FEATURE, {"command": key, "api_method": "EditRebuild3"}) from exc
        if not rebuilt:
            raise ToolError("SOLIDWORKS did not report a successful rebuild of changed features.", Err.FEATURE,
                            {"command": key, "api_method": "EditRebuild3", "rebuilt": False})
        return ok("Rebuilt changed features with the SolidWorks document API (no macro or simulated keypress).",
                  {"command": key, "name": item["name"], "api_method": "EditRebuild3",
                   "shortcut_source": shortcut_source})

    if item["method"] == "force_rebuild":
        rebuilt = model.rebuild(doc)
        if not rebuilt:
            raise ToolError("SOLIDWORKS did not report a successful force rebuild.", Err.FEATURE,
                            {"command": key, "api_method": "ForceRebuild3", "rebuilt": False})
        return ok("Force-rebuilt the active document with the SolidWorks document API (no macro or simulated keypress).",
                  {"command": key, "name": item["name"], "api_method": "ForceRebuild3",
                   "shortcut_source": shortcut_source})

    try:
        enabled = bool(ctx.app.IsCommandEnabled(item["command_id"]))
    except Exception as exc:
        raise ToolError(f"Could not check whether {item['name']} is available: {type(exc).__name__}: {exc}",
                        Err.INPUT, {"command": key, "command_id": item["command_id"]}) from exc
    if not enabled:
        raise ToolError(f"SOLIDWORKS reports {item['name']} is unavailable in the current context. Check the active "
                        "document, selection, and sketch state, then try again.", Err.INPUT,
                        {"command": key, "command_id": item["command_id"], "enabled": False})
    try:
        ran = bool(ctx.app.RunCommand(item["command_id"], ""))
    except Exception as exc:
        raise ToolError(f"SOLIDWORKS could not start {item['name']}: {type(exc).__name__}: {exc}",
                        Err.FEATURE, {"command": key, "command_id": item["command_id"]}) from exc
    if not ran:
        raise ToolError(f"SOLIDWORKS declined to start {item['name']}.", Err.FEATURE,
                        {"command": key, "command_id": item["command_id"], "enabled": enabled})
    return ok(f"Started the native SOLIDWORKS command: {item['name']}. It may need a selection or further input in "
              "the SOLIDWORKS window.",
              {"command": key, "name": item["name"], "command_id": item["command_id"],
               "api_method": "ISldWorks.RunCommand", "shortcut_source": shortcut_source,
               "selection_cleared": False})


@tool(
    group="native_commands",
    description="Import the copied table from SOLIDWORKS Tools > Customize > Keyboard > Copy List. Paste the Category, Command, and Shortcut(s) rows as tab-separated text. The imported list replaces the prior imported map and becomes authoritative: FullyDefined will use only imported shortcuts, not assume factory defaults. Only commands in FullyDefined's reviewed native-command catalog are imported; unsupported rows are reported. Pass an empty string to clear the imported map and return to documented defaults.",
    params={"shortcut_list": {"type": "string", "description": "Copied, tab-separated SOLIDWORKS Keyboard list. An empty string clears the imported custom map."}},
    required=["shortcut_list"],
)
def import_solidworks_shortcuts(ctx, shortcut_list):
    if not str(shortcut_list or "").strip():
        keyboard.save_shortcuts({}, authoritative=False)
        return ok("Cleared the imported keyboard map; documented default shortcuts are active again.",
                  {"imported": 0, "shortcut_source": "documented_defaults"})
    try:
        result = keyboard.parse_shortcut_list(shortcut_list, COMMANDS)
    except ValueError as exc:
        raise ToolError(f"Shortcut list not imported: {exc}.", Err.INPUT) from exc
    if not result["shortcuts"]:
        raise ToolError("No supported command shortcuts were found. Paste the Keyboard tab's Copy List output "
                        "with Command and Shortcut(s) columns; the previous imported map was left unchanged.",
                        Err.INPUT, {"unmatched_commands": result["unmatched_commands"]})
    keyboard.save_shortcuts(result["shortcuts"], authoritative=True)
    details = {"imported_shortcuts": len(result["shortcuts"]), "matched_rows": result["matched"],
               "skipped_rows": result["unmatched"], "unmatched_commands": result["unmatched_commands"],
               "shortcut_source": "imported"}
    return ok(f"Imported {len(result['shortcuts'])} shortcut assignment(s) for FullyDefined-supported commands. "
              f"Skipped {result['unmatched']} command row(s) outside the current catalog.", details)
