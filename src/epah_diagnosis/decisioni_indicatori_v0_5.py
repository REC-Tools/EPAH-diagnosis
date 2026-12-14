"""`epah decisioni`: versioned register of the maintainer's decisions on `epah fonti` indicators.

Reader: the maintainer who decides whether a new per-Comune indicator from
`epah fonti` may be used, and whoever builds the dashboard or atlas from it.
The register is `docs/v0_5_decisioni_indicatori.json`; the last entry for an
indicator is the one that counts. Actions:

- `elenco`: every discovered `epah fonti` indicator with its latest decision and newest preview;
- `mostra INDICATORE`: newest preview (folder, coverage, items, sample rows) and decision;
- `approva|respingi|sospendi INDICATORE --da NOME`: appends an entry with the SHA-256 of
  the newest complete preview table, after an interactive confirmation.

A decision is technical: outputs stay `technical_draft_do_not_publish`, nothing
here grants scientific approval, a ranking or a score.
"""
from __future__ import annotations

import argparse
import ast
import csv
from dataclasses import dataclass
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from . import fonti_registry_v0_5 as fonti_registry
from .online_previews_v0_5 import _manifest
from .review_workflow_v0_4 import ROOT

REGISTRY_PATH = ROOT / "docs" / "v0_5_decisioni_indicatori.json"
SCHEMA_VERSION = "0.5-decisioni-indicatori-1"
DECISIONS = ("approvato", "respinto", "sospeso")
FIELDS = ("indicatore", "decisione", "scelta", "voci_approvate", "atlante", "approvato_da", "ruolo",
          "data", "origine", "dati_verificati", "note", "limiti_aperti")
_ORIGIN = re.compile(r"^(chat|comando|issue GitHub #\d+)$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_ACTIONS = {"approva": "approvato", "respingi": "respinto", "sospendi": "sospeso"}
_YES = {"s", "si", "sì", "y", "yes"}


# --- register -----------------------------------------------------------------------------------

def validate(payload: object) -> list[str]:
    """Problems of a register, in Italian; an empty list means valid."""
    if not isinstance(payload, dict):
        return ["il registro deve essere un oggetto JSON"]
    errors = []
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version deve essere {SCHEMA_VERSION}")
    if payload.get("scientific_approval") is not False:
        errors.append("scientific_approval deve restare false: le decisioni sono tecniche")
    entries = payload.get("decisioni")
    if not isinstance(entries, list):
        return errors + ["'decisioni' deve essere una lista"]
    for index, entry in enumerate(entries, 1):
        where = f"voce {index}"
        if not isinstance(entry, dict):
            errors.append(f"{where}: deve essere un oggetto")
            continue
        where = f"voce {index} ({entry.get('indicatore', '?')})"
        if set(entry) != set(FIELDS):
            errors.append(f"{where}: campi attesi {', '.join(FIELDS)}")
            continue
        for key in ("indicatore", "scelta", "approvato_da", "ruolo", "note"):
            if not isinstance(entry[key], str):
                errors.append(f"{where}: '{key}' deve essere testo")
        if not (isinstance(entry["indicatore"], str) and entry["indicatore"].strip()):
            errors.append(f"{where}: 'indicatore' vuoto")
        if not (isinstance(entry["approvato_da"], str) and entry["approvato_da"].strip()):
            errors.append(f"{where}: 'approvato_da' vuoto")
        if entry["decisione"] not in DECISIONS:
            errors.append(f"{where}: 'decisione' deve essere {' | '.join(DECISIONS)}")
        if not isinstance(entry["atlante"], bool):
            errors.append(f"{where}: 'atlante' deve essere true o false")
        elif entry["atlante"] and entry["decisione"] != "approvato":
            errors.append(f"{where}: solo un indicatore approvato può entrare nell'atlante")
        for key in ("voci_approvate", "limiti_aperti"):
            if not (isinstance(entry[key], list) and all(isinstance(v, str) and v for v in entry[key])):
                errors.append(f"{where}: '{key}' deve essere una lista di testi")
        if not (isinstance(entry["data"], str) and _DATE.match(entry["data"]) and _valid_date(entry["data"])):
            errors.append(f"{where}: 'data' deve essere AAAA-MM-GG")
        if not (isinstance(entry["origine"], str) and _ORIGIN.match(entry["origine"])):
            errors.append(f"{where}: 'origine' deve essere chat | comando | issue GitHub #n")
        checked = entry["dati_verificati"]
        if checked is not None and not (
                isinstance(checked, dict) and set(checked) == {"cartella", "tabella_sha256"}
                and isinstance(checked["cartella"], str) and checked["cartella"]
                and isinstance(checked["tabella_sha256"], str) and _SHA.match(checked["tabella_sha256"])):
            errors.append(f"{where}: 'dati_verificati' deve essere null o {{cartella, tabella_sha256}}")
    return errors


def _valid_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def load(path: Path = REGISTRY_PATH) -> dict:
    """Read and validate the register; a missing file is an empty register."""
    if not path.is_file():
        return {"schema_version": SCHEMA_VERSION, "scientific_approval": False, "decisioni": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"Registro delle decisioni non leggibile ({path.name}): {error}") from error
    errors = validate(payload)
    if errors:
        raise ValueError(f"Registro delle decisioni non valido ({path.name}): " + "; ".join(errors))
    return payload


def latest(payload: dict) -> dict[str, dict]:
    """{indicatore: last entry}: the last entry for an indicator is the one that counts."""
    found = {}
    for entry in payload.get("decisioni", []):
        found[entry["indicatore"]] = entry
    return found


def approval_label(entry: dict) -> str:
    """Line shown under a preview card of an approved indicator."""
    label = f"Approvato da {entry['ruolo'] or 'manutentore'} il {entry['data']}"
    if entry.get("scelta"):
        label += f" · scelta: {entry['scelta']}"
    return label + " · indicatore tecnico, non approvazione scientifica"


def write(path: Path, payload: dict) -> None:
    """Atomic write: UTF-8, stable key order, final newline."""
    errors = validate(payload)
    if errors:
        raise ValueError("Registro non valido, non scritto: " + "; ".join(errors))
    ordered = {**{k: payload[k] for k in ("schema_version", "descrizione", "status", "scientific_approval")
                  if k in payload},
               **{k: v for k, v in payload.items() if k != "decisioni"},
               "decisioni": [{k: entry[k] for k in FIELDS} for entry in payload["decisioni"]]}
    text = json.dumps(ordered, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


# --- indicators and previews ----------------------------------------------------------------------

def indicators(package_dir: Path = fonti_registry.PACKAGE_DIR) -> dict[str, str]:
    """{comando: prefisso della cartella} for the discovered `epah fonti` modules.

    Includes the BUILTIN commands that write a "preview" block (`DECIDABLE_BUILTIN`, e.g. H28).
    """
    found = dict(fonti_registry.DECIDABLE_BUILTIN)
    for command, module in fonti_registry.discovered(package_dir).items():
        prefix = command
        tree = ast.parse((package_dir / f"{module}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PREFIX" for t in node.targets):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    prefix = node.value.value
        found[command] = prefix
    return found


def decisions_by_prefix(path: Path = REGISTRY_PATH) -> dict[str, dict]:
    """{prefisso delle cartelle work/fonti: last entry}, for the Dashboard per Comune."""
    prefixes = indicators()
    return {prefixes.get(name, name): entry for name, entry in latest(load(path)).items()}


@dataclass
class Preview:
    folder: Path
    manifest: dict
    table: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256((self.folder / self.table).read_bytes()).hexdigest()

    def rows(self) -> list[dict]:
        with (self.folder / self.table).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))


def _table_without_preview(folder: Path, manifest: dict) -> str | None:
    """Table of a folder whose manifest has no "preview" block (e.g. decessi-stagionali)."""
    for key, value in manifest.items():
        if key.endswith("_sha256") and key != "raw_sha256" and isinstance(value, str):
            name = key[:-len("_sha256")] + ".csv"
            if (folder / name).is_file():
                return name
    return None


def latest_preview(fonti_dir: Path | None, prefix: str) -> Preview | None:
    """Newest complete, nonpublishable `work/fonti/<prefisso>-*` folder."""
    if fonti_dir is None or not fonti_dir.is_dir():
        return None
    folders = sorted((p for p in fonti_dir.iterdir()
                      if p.is_dir() and p.name.startswith(prefix + "-") and not p.name.endswith(".parziale")),
                     reverse=True)
    for folder in folders:
        manifest = _manifest(folder)
        if manifest is None:
            continue
        preview = manifest.get("preview")
        if isinstance(preview, dict):
            if preview.get("prefix") != prefix or preview.get("complete") is not True:
                continue
            table = preview.get("table")
        else:
            table = _table_without_preview(folder, manifest)
        if isinstance(table, str) and table and (folder / table).is_file():
            return Preview(folder, manifest, table)
    return None


# --- actions --------------------------------------------------------------------------------------

def _shown(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _items(preview: Preview) -> list[dict]:
    block = preview.manifest.get("preview")
    if isinstance(block, dict):
        return [i for i in block.get("items", []) if isinstance(i, dict) and i.get("id")]
    return []


def _elenco(registry: Path, fonti_dir: Path) -> int:
    decided = latest(load(registry))
    known = indicators()
    names = sorted(set(known) | set(decided))
    header = ("INDICATORE", "DECISIONE", "DATA", "DA", "ATLANTE", "ULTIMA ANTEPRIMA")
    rows, previews = [], 0
    for name in names:
        entry = decided.get(name)
        preview = latest_preview(fonti_dir, known.get(name, name))
        previews += preview is not None
        rows.append((name + ("" if name in known else " (comando assente)"),
                     entry["decisione"] if entry else "nessuna",
                     entry["data"] if entry else "-",
                     entry["approvato_da"] if entry else "-",
                     ("sì" if entry["atlante"] else "no") if entry else "-",
                     preview.folder.name if preview else "nessuna"))
    widths = [max(len(str(r[i])) for r in (header, *rows)) for i in range(len(header))]
    print(f"Decisioni sugli indicatori di 'epah fonti' (registro: {_shown(registry)})")
    for row in (header, *rows):
        print("  ".join(str(cell).ljust(width) for cell, width in zip(row, widths)).rstrip())
    if not previews:
        print(f"\nNessuna anteprima in {_shown(fonti_dir)}: per crearne una, 'epah fonti <indicatore>'.")
    print("\nVale l'ultima decisione per indicatore. Le decisioni sono tecniche: le uscite restano "
          "bozze tecniche (BOZZA TECNICA), senza approvazione scientifica.")
    print("Prima di decidere: 'epah decisioni mostra <indicatore>'.")
    return 0


def _print_decision(entry: dict | None, history: int) -> None:
    if entry is None:
        print("Decisione registrata: nessuna.")
        return
    print(f"Decisione registrata: {entry['decisione']} il {entry['data']} da {entry['approvato_da']} "
          f"({entry['ruolo']}), origine: {entry['origine']}")
    if entry["scelta"]:
        print(f"  Scelta: {entry['scelta']}")
    print(f"  Voci ammesse: {', '.join(entry['voci_approvate']) or 'tutte'}")
    print(f"  Atlante (pagina 'Indicatori da fonti aperte'): {'sì' if entry['atlante'] else 'no'}")
    checked = entry["dati_verificati"]
    print("  Dati verificati: " + (f"{checked['cartella']} (SHA-256 {checked['tabella_sha256'][:12]}…)"
                                   if checked else "nessuna impronta registrata"))
    if entry["note"]:
        print(f"  Note: {entry['note']}")
    print("  Limiti aperti:" + ("" if entry["limiti_aperti"] else " nessuno"))
    for limit in entry["limiti_aperti"]:
        print(f"    - {limit}")
    if history > 1:
        print(f"  Decisioni precedenti nel registro: {history - 1}")


def _mostra(name: str, registry: Path, fonti_dir: Path) -> int:
    known = indicators()
    payload = load(registry)
    if name not in known and name not in latest(payload):
        print(f"BLOCKED: indicatore sconosciuto '{name}'. Disponibili: {', '.join(sorted(known))}",
              file=sys.stderr)
        return 2
    print(f"Indicatore: {name}")
    preview = latest_preview(fonti_dir, known.get(name, name))
    if preview is None:
        print(f"Ultima anteprima: nessuna in {_shown(fonti_dir)}. Lanciare prima 'epah fonti {name}'.")
    else:
        manifest = preview.manifest
        print(f"Ultima anteprima: {preview.folder.name}")
        print(f"  Creata (UTC): {manifest.get('created_at_utc', 'n.d.')}")
        print(f"  Copertura: {manifest.get('coverage') or manifest.get('comuni_presenti') or 'n.d.'}")
        print(f"  Tabella: {preview.table} (SHA-256 {preview.sha256[:12]}…)")
        items = _items(preview)
        rows = preview.rows()
        if items:
            print("  Voci:")
            for item in items:
                print(f"    {item['id']}: {item.get('label', item['id'])}")
            print("  Esempio (prime 3 righe):")
            for row in rows[:3]:
                cells = "; ".join(f"{i['id']} = {row.get(i['id'] + '_valore') or 'dato mancante'}"
                                  + (f" ({row[i['id'] + '_dettaglio']})" if row.get(i['id'] + '_dettaglio') else "")
                                  for i in items)
                print(f"    {row.get('comune', '')} {row.get('codice_istat', '')}: {cells}".rstrip())
        else:
            print("  Voci: nessuna voce per la Dashboard per Comune (tabella descrittiva).")
            print("  Esempio (prime 3 righe):")
            for row in rows[:3]:
                print("    " + "; ".join(f"{k} = {v}" for k, v in list(row.items())[:6]))
    entries = [e for e in payload["decisioni"] if e["indicatore"] == name]
    _print_decision(entries[-1] if entries else None, len(entries))
    print(f"Per decidere: epah decisioni approva {name} --da \"Nome Cognome\" (oppure respingi / sospendi)")
    return 0


def _decide(args, decision: str, registry: Path, fonti_dir: Path, ask, today: str) -> int:
    known = indicators()
    name = args.indicatore
    if name not in known:
        print(f"BLOCKED: indicatore sconosciuto '{name}'. Disponibili: {', '.join(sorted(known))}",
              file=sys.stderr)
        return 2
    who = (args.da or "").strip()
    if not who:
        print("BLOCKED: indicare chi decide con --da \"Nome Cognome\"", file=sys.stderr)
        return 2
    payload = load(registry)
    previous = latest(payload).get(name)
    preview = latest_preview(fonti_dir, known[name])
    if preview is None and not args.senza_dati:
        print(f"BLOCKED: nessuna anteprima completa di '{name}' in {_shown(fonti_dir)}. Lanciare prima "
              f"'epah fonti {name}' e controllarla con 'epah decisioni mostra {name}'; per registrare la "
              "decisione senza impronta dei dati aggiungere --senza-dati.", file=sys.stderr)
        return 2
    voci = list(dict.fromkeys(args.voci or [])) if decision == "approvato" else []
    if voci and preview is not None:
        available = {i["id"] for i in _items(preview)}
        unknown = [v for v in voci if v not in available]
        if unknown:
            print(f"BLOCKED: voci non presenti nell'anteprima {preview.folder.name}: {', '.join(unknown)}. "
                  f"Disponibili: {', '.join(sorted(available)) or 'nessuna'}", file=sys.stderr)
            return 2
    limits = list(args.limite) if args.limite else list(previous["limiti_aperti"]) if previous else []
    entry = {
        "indicatore": name, "decisione": decision, "scelta": (args.scelta or "").strip(),
        "voci_approvate": voci, "atlante": decision == "approvato" and not args.senza_atlante,
        "approvato_da": who, "ruolo": (args.ruolo or "").strip() or "manutentore", "data": today,
        "origine": "comando",
        "dati_verificati": ({"cartella": preview.folder.name, "tabella_sha256": preview.sha256}
                            if preview is not None else None),
        "note": (args.nota or "").strip(), "limiti_aperti": limits,
    }
    print("Riepilogo della decisione da registrare:")
    print(f"  Indicatore: {name}")
    print(f"  Decisione: {decision}")
    if entry["scelta"]:
        print(f"  Scelta: {entry['scelta']}")
    if decision == "approvato":
        print(f"  Voci ammesse: {', '.join(voci) or 'tutte'}")
    print(f"  Atlante: {'sì' if entry['atlante'] else 'no'}")
    print(f"  Chi decide: {who} ({entry['ruolo']}), data {today}")
    print("  Dati verificati: " + (f"{preview.folder.name}/{preview.table}, SHA-256 {preview.sha256}"
                                   if preview else "nessuna anteprima (--senza-dati)"))
    if entry["note"]:
        print(f"  Note: {entry['note']}")
    print("  Limiti aperti" + (" (ripresi dalla decisione precedente)" if limits and not args.limite else "")
          + ":" + ("" if limits else " nessuno"))
    for limit in limits:
        print(f"    - {limit}")
    print("La decisione è tecnica: la barra BOZZA TECNICA resta e non è un'approvazione scientifica.")
    if not args.si:
        try:
            answer = ask("Registrare questa decisione? [s/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in _YES:
            print("Annullato: registro non modificato.")
            return 1
    payload["decisioni"].append(entry)
    write(registry, payload)
    shown = _shown(registry)
    print(f"Decisione registrata in {shown}")
    print("Per salvarla nel repository esegui questi comandi, uno alla volta:")
    print(f"  git add {shown}")
    print(f"  git commit -m \"decisioni: {name} {decision} da {who}\"")
    print("  git push")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epah decisioni",
        description="Registro delle decisioni sugli indicatori di 'epah fonti' (decisioni tecniche, "
                    "non approvazione scientifica).")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--registro", type=Path, default=REGISTRY_PATH,
                        help="File del registro (predefinito docs/v0_5_decisioni_indicatori.json)")
    common.add_argument("--fonti-dir", type=Path, default=ROOT / "work" / "fonti",
                        help="Cartella delle anteprime (predefinita work/fonti)")
    actions = parser.add_subparsers(dest="azione", required=True, metavar="AZIONE")
    actions.add_parser("elenco", parents=[common], help="Indicatori, ultima decisione e ultima anteprima")
    show = actions.add_parser("mostra", parents=[common], help="Ultima anteprima e decisione di un indicatore")
    show.add_argument("indicatore")
    for action, decision in _ACTIONS.items():
        sub = actions.add_parser(action, parents=[common], help=f"Registra la decisione '{decision}'")
        sub.add_argument("indicatore")
        sub.add_argument("--da", required=True, help="Chi decide (nome e cognome)")
        sub.add_argument("--ruolo", default="manutentore", help="Ruolo di chi decide (predefinito manutentore)")
        sub.add_argument("--scelta", help="Variante scelta, testo libero")
        sub.add_argument("--nota", help="Nota libera")
        sub.add_argument("--limite", action="append",
                         help="Limite metodologico ancora aperto (ripetibile); senza, restano quelli precedenti")
        sub.add_argument("--senza-dati", action="store_true",
                         help="Registra anche senza anteprima completa (nessuna impronta dei dati)")
        sub.add_argument("--si", action="store_true", help="Non chiedere conferma")
        if action == "approva":
            sub.add_argument("--voci", nargs="+", metavar="ID",
                             help="Solo queste voci dell'anteprima (predefinito: tutte)")
            sub.add_argument("--senza-atlante", action="store_true",
                             help="Approvato, ma fuori dalla sezione dell'atlante")
        else:
            sub.set_defaults(voci=None, senza_atlante=True)
    return parser


def main(argv: list[str] | None = None, *, ask=input, today: str | None = None) -> int:
    args = _parser().parse_args(sys.argv[1:] if argv is None else list(argv))
    try:
        if args.azione == "elenco":
            return _elenco(args.registro, args.fonti_dir)
        if args.azione == "mostra":
            return _mostra(args.indicatore, args.registro, args.fonti_dir)
        return _decide(args, _ACTIONS[args.azione], args.registro, args.fonti_dir, ask,
                       today or date.today().isoformat())
    except (OSError, ValueError) as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
