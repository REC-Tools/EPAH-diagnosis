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
    "residenti-0-11": "h47_posas_v0_6",
}
# One-line descriptions of the BUILTIN commands (their modules have no HELP constant).
# Kept equal to the `epah --help` lines; a test checks that they do not drift apart.
BUILTIN_HELP = {
    "istat-famiglie": "famiglie per numero di componenti (ISTAT, online)",
    "gas": "rete e consumo gas per Comune (Regione Piemonte, online)",
    "ape-fg": "H05: APE residenziali F/G nella cartella dati (online)",
    "abitazioni": "abitazioni non occupate da residenti (ISTAT 2023, online)",
    "fermate": "fermate autobus per Comune (Regione Piemonte, online)",
    "fermate-1km": "residenti entro 1 km da una fermata (sezioni ISTAT 2021, online)",
    "clima": "H03/H04: gradi-giorno da griglie ARPA NWIOI (online)",
    "frequenza-bus": "H28 candidata: corse bus in un giorno feriale per Comune (GTFS, online)",
    "residenti-0-11": "H47: residenti 0-11 anni, ZIP di revisione per l'atlante (ISTAT POSAS, online)",
}
# BUILTIN commands that write a "preview" block like the `fonte_*` modules, so `epah decisioni`
# and the atlas can use them: {command: folder prefix in work/fonti}.
DECIDABLE_BUILTIN = {"frequenza-bus": "frequenza-bus", "gas": "gas", "fermate-1km": "distanza-fermate",
                     "istat-famiglie": "istat-famiglie"}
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


def _read_help(path: Path) -> str:
    """The module's `HELP` string, read without importing the module."""
    text = ""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "HELP" for t in node.targets):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                text = node.value.value
    return text


def help_lines(package_dir: Path = PACKAGE_DIR) -> list[str]:
    """`epah fonti <comando>  <HELP>` for the discovered modules, read without importing them."""
    return [f"  epah fonti {command:<25} {_read_help(package_dir / f'{module}.py')}".rstrip()
            for command, module in discovered(package_dir).items()]


def descriptions(package_dir: Path = PACKAGE_DIR) -> dict[str, str]:
    """{command: one-line description} for every source, in alphabetical order."""
    found = {command: _read_help(package_dir / f"{module}.py")
             for command, module in discovered(package_dir).items()}
    merged = {**BUILTIN_HELP, **found}
    return {command: merged[command] for command in sorted(merged)}


def listing(package_dir: Path = PACKAGE_DIR) -> str:
    """Plain-text list of every source with an example: `epah fonti` without arguments."""
    items = descriptions(package_dir)
    width = max(len(command) for command in items)
    lines = [f"Fonti pubbliche disponibili ({len(items)}):"]
    lines += [f"  {command:<{width}}  {text}".rstrip() for command, text in items.items()]
    lines += ["",
              "Uso:      epah fonti NOME [opzioni]",
              "Esempio:  epah fonti istat-famiglie",
              "Opzioni di una fonte:  epah fonti NOME --help"]
    return "\n".join(lines)
