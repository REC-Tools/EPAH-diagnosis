"""Registry of the `epah fonti` commands.

Reader: whoever adds a new public source. The eight original commands are
listed in `BUILTIN`. A new source only needs a module named
`fonte_<comando>_v0_5.py` (underscores become dashes in the command name) that
defines `HELP` (one line, Italian) and `main(argv) -> int`: it is found without
editing `workflow_cli.py`, so several new sources can be developed in parallel
without touching the same file.
"""
from __future__ import annotations

import ast
from pathlib import Path

BUILTIN = {
    "istat-famiglie": "istat_household_intake_v0_5",
    "gas": "gas_summary_v0_5",
    "ape-fg": "ape_fg_bridge_v0_5",
    "abitazioni": "housing_sections_bridge_v0_5",
    "fermate": "bus_stops_v0_5",
    "fermate-1km": "bus_stops_1km_v0_5",
    "clima": "clima_nwioi_bridge_v0_5",
    "frequenza-bus": "bus_frequency_v0_5",
}
PREFIX, SUFFIX = "fonte_", "_v0_5"
PACKAGE_DIR = Path(__file__).resolve().parent


def _command(stem: str) -> str:
    return stem[len(PREFIX):-len(SUFFIX)].replace("_", "-")


def discovered(package_dir: Path = PACKAGE_DIR) -> dict[str, str]:
    """{command: module} for every fonte_*_v0_5.py next to this file."""
    found = {}
    for path in sorted(package_dir.glob(f"{PREFIX}*{SUFFIX}.py")):
        command = _command(path.stem)
        if command and command not in BUILTIN:
            found[command] = path.stem
    return found


def sources(package_dir: Path = PACKAGE_DIR) -> dict[str, str]:
    return {**BUILTIN, **discovered(package_dir)}


def help_lines(package_dir: Path = PACKAGE_DIR) -> list[str]:
    """`epah fonti <comando>  <HELP>` for the discovered modules, read without importing them."""
    lines = []
    for command, module in discovered(package_dir).items():
        text = ""
        tree = ast.parse((package_dir / f"{module}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "HELP" for t in node.targets):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    text = node.value.value
        lines.append(f"  epah fonti {command:<25} {text}".rstrip())
    return lines
