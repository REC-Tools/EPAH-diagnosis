"""Fixed local folder for real inputs, with a read-only source/gap inventory.

Reader: the expert and Enercade, who place verified local inputs once in a
standard layout (default ``work/dati-reali/``) and then run the output chain
with ``--data-dir`` instead of listing every path. Supports workplan Task 1
(source/gap inventory).

Nothing here validates contents, downloads data or changes canonical files.
Presence is only presence: builders and independent audits still decide.
The ``riservato/`` subfolder is for personal material (surveys, contacts):
it is never passed to the output chain, hashed or listed by file name.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path

from .review_workflow_v0_4 import ROOT, ReviewInputs

SCHEMA_VERSION = "0.5-local-data-inventory-1"
STATUS = "technical_draft_do_not_publish"
DEFAULT_DIR = Path("work/dati-reali")
RESERVED = "riservato"
# Template filled in by hand: read by `epah fonti patto-sindaci`, never by the run.
PATTO_DIR = "patto-sindaci"
# Aggregated questionnaire counts (no row-level data); written by ``epah questionario aggrega``.
AGGREGATE_DIR = "questionario-aggregato"
# Files the v0.3/v0.4 atlas builders read directly from the pilot bundle root.
PILOT_ROOT_FILES = ("release_manifest.json", "municipality_profile.csv",
                    "municipality_profile.geojson")
_IGNORED_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "LEGGIMI.txt"}


@dataclass(frozen=True)
class Slot:
    field: str
    folder: str
    kind: str  # "dir" or "zip"
    label: str
    required: bool = False


SLOTS = (
    Slot("bundle", "pilota", "dir", "Bundle pilota v0.1 verificato (9 indicatori canonici)", True),
    Slot("h47_zip", "h47", "zip", "H47 residenti 0-11 anni: un solo ZIP di revisione"),
    Slot("h50_dir", "h50", "dir", "H50 adulti 25-64 senza licenza media: anteprima"),
    Slot("h46_dir", "h46", "dir", "H46 disoccupazione 15+: anteprima"),
    Slot("h03_dir", "h03", "dir", "H03 HDD climatici: anteprima (insieme a H04)"),
    Slot("h04_dir", "h04", "dir", "H04 CDD climatici: anteprima (insieme a H03)"),
    Slot("h05_dir", "h05", "dir", "H05 APE residenziali F/G: anteprima"),
    Slot("housing_dir", "abitazioni", "dir", "Abitazioni non occupate da residenti: anteprima"),
)

README = """CARTELLA DATI REALI - EPAH Diagnosis (BOZZA TECNICA, NON PUBBLICARE)

Questa cartella resta sul tuo computer: non va caricata su GitHub.
Copia in ogni sottocartella gli input gia' verificati:

{slots}
  riservato/   questionari, contatti e altro materiale personale (GDPR).
               Non viene mai usato dalla catena degli output ne' elencato.

Poi, dal repository:
  uv run --locked epah dati inventario --dir {folder}
  uv run --locked epah outputs run --data-dir {folder} --allow-incomplete

Ogni run crea una nuova cartella in work/runs/; quelle precedenti restano.
"""


def _resolve(folder: Path, root: Path = ROOT) -> Path:
    return (root / folder if not folder.is_absolute() else folder).resolve()


def _check_location(folder: Path, root: Path) -> None:
    root = root.resolve()
    if folder.is_relative_to(root) and not folder.is_relative_to(root / "work"):
        raise ValueError("Dentro il repository la cartella dati deve stare sotto work/ "
                         "(esclusa da Git); altrimenti usare una cartella esterna")


def _visible_files(directory: Path) -> list[Path]:
    files = []
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory)
        if any(part.startswith(".") for part in relative.parts) or path.name in _IGNORED_NAMES:
            continue
        if path.is_symlink():
            raise ValueError(f"Collegamento simbolico non ammesso: {path}")
        if path.is_file():
            files.append(path)
    return files


def _count_reserved(directory: Path) -> int:
    """Count files in riservato/ only: never hashed, never named, never raising with a path."""
    if not directory.is_dir():
        return 0
    return sum(1 for p in directory.rglob("*")
               if p.is_file() and not p.is_symlink() and p.name not in _IGNORED_NAMES
               and not any(part.startswith(".") for part in p.relative_to(directory).parts))


def _digest(directory: Path, files: list[Path]) -> str:
    total = hashlib.sha256()
    for path in files:
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        total.update(f"{path.relative_to(directory).as_posix()}\0{file_hash}\n".encode())
    return total.hexdigest()


def init(folder: Path = DEFAULT_DIR, *, root: Path = ROOT) -> dict:
    """Create the standard layout; existing files are never modified."""
    target = _resolve(folder, root)
    _check_location(target, root)
    created = []
    for name in (*(slot.folder for slot in SLOTS), RESERVED):
        path = target / name
        if not path.exists():
            path.mkdir(parents=True)
            created.append(name)
    readme = target / "LEGGIMI.txt"
    if not readme.exists():
        lines = "\n".join(f"  {s.folder + '/':<12} {s.label}" for s in SLOTS)
        shown = folder.as_posix() if not folder.is_absolute() else str(target)
        with readme.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(README.format(slots=lines, folder=shown))
        created.append("LEGGIMI.txt")
    return {"folder": str(target), "created": created}


def inventory(folder: Path = DEFAULT_DIR, *, root: Path = ROOT) -> dict:
    """Read-only inventory: presence, file counts, sizes and SHA-256 per slot."""
    target = _resolve(folder, root)
    _check_location(target, root)
    if not target.is_dir():
        raise FileNotFoundError(f"Cartella dati assente: {target}. Crearla con 'epah dati init'")
    slots = []
    for slot in SLOTS:
        path = target / slot.folder
        entry = {"field": slot.field, "folder": slot.folder, "label": slot.label,
                 "required": slot.required, "files": 0, "bytes": 0, "sha256": None}
        files = _visible_files(path) if path.is_dir() else []
        entry["files"] = len(files)
        entry["bytes"] = sum(p.stat().st_size for p in files)
        if not path.is_dir():
            entry["state"] = "assente"
        elif not files:
            entry["state"] = "vuota"
        elif slot.kind == "zip":
            zips = [p for p in files if p.suffix.lower() == ".zip" and p.parent == path]
            entry["state"] = "presente" if len(zips) == 1 and len(files) == 1 else "non_valida"
            if entry["state"] == "non_valida":
                entry["problem"] = "Serve esattamente un file .zip e nient'altro"
        elif slot.field == "bundle" and not all((path / n).is_file() for n in PILOT_ROOT_FILES):
            entry["state"] = "non_valida"
            nested = [p for p in path.iterdir() if p.is_dir()
                      and all((p / n).is_file() for n in PILOT_ROOT_FILES)]
            entry["problem"] = (
                f"I file del bundle sono nella sottocartella '{nested[0].name}': spostare il "
                f"suo contenuto direttamente in {slot.folder}/" if nested else
                "Mancano i file del bundle in cima alla cartella: " + ", ".join(PILOT_ROOT_FILES))
        else:
            entry["state"] = "presente"
        if entry["state"] == "presente":
            entry["sha256"] = _digest(path, files)
        slots.append(entry)
    h03, h04 = (next(s for s in slots if s["field"] == f) for f in ("h03_dir", "h04_dir"))
    if (h03["state"] == "presente") != (h04["state"] == "presente"):
        for item in (h03, h04):
            if item["state"] == "presente":
                item["state"] = "non_valida"
                item["problem"] = "H03 e H04 vanno forniti insieme dalla stessa estrazione"
                item["sha256"] = None
    reserved = target / RESERVED
    reserved_count = _count_reserved(reserved)
    known = {s.folder for s in SLOTS} | {RESERVED, AGGREGATE_DIR, PATTO_DIR}
    unknown = sorted(p.name for p in target.iterdir()
                     if p.name not in known and not p.name.startswith(".")
                     and p.name not in _IGNORED_NAMES)
    present = [s for s in slots if s["state"] == "presente"]
    fingerprint = hashlib.sha256("".join(
        f"{s['field']}\0{s['sha256']}\n" for s in present).encode()).hexdigest()
    return {"schema_version": SCHEMA_VERSION, "status": STATUS,
            "scientific_approval": False, "publication_allowed": False,
            "content_validation": "presence_only; builders and audits still decide",
            "folder": str(target), "slots": slots,
            "required_missing": [s["folder"] for s in slots
                                 if s["required"] and s["state"] in ("assente", "vuota")],
            "invalid": [s["folder"] for s in slots if s["state"] == "non_valida"],
            "pending": [s["folder"] for s in slots
                        if not s["required"] and s["state"] in ("assente", "vuota")],
            "reserved_files": reserved_count, "unrecognised_entries": unknown,
            "patto_sindaci_folder": (target / PATTO_DIR).is_dir(),
            "fingerprint": fingerprint}


def resolve_inputs(folder: Path = DEFAULT_DIR, *, root: Path = ROOT) -> tuple[ReviewInputs, dict]:
    """Map the standard layout to ReviewInputs; refuse invalid or missing pilot."""
    report = inventory(folder, root=root)
    if report["required_missing"]:
        raise ValueError("Manca il bundle pilota in pilota/: impossibile costruire gli output")
    if report["invalid"]:
        raise ValueError("Sottocartelle non valide: " + ", ".join(report["invalid"])
                         + ". Controllare con 'epah dati inventario'")
    target = Path(report["folder"])
    values = {"registry": root / "data/municipalities.csv",
              "release_config": root / "config/release_v0_1.json"}
    for slot, entry in zip(SLOTS, report["slots"]):
        if entry["state"] != "presente":
            continue
        path = target / slot.folder
        values[slot.field] = (next(p for p in path.iterdir() if p.suffix.lower() == ".zip")
                              if slot.kind == "zip" else path)
    # Previews of `epah fonti`: the approved open-source indicators enter the atlas (v0.6).
    if (root / "work" / "fonti").is_dir():
        values["fonti_dir"] = root / "work" / "fonti"
    configuration = {"data_folder": report["folder"], "inventory_schema": SCHEMA_VERSION,
                     "inventory_fingerprint": report["fingerprint"],
                     "relative_paths_base": "data_folder_layout"}
    return ReviewInputs(**values), configuration


def default_run_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    return root / "work" / "runs" / stamp


def format_inventory(report: dict) -> str:
    symbol = {"presente": "OK ", "vuota": "-- ", "assente": "-- ", "non_valida": "!! "}
    lines = ["INVENTARIO DATI LOCALI - BOZZA TECNICA, NON PUBBLICARE",
             f"Cartella: {report['folder']}", ""]
    for s in report["slots"]:
        size = f"{s['bytes']:,}".replace(",", ".")
        detail = f"{s['files']} file, {size} byte" if s["files"] else s["state"]
        lines.append(f"{symbol[s['state']]}{s['folder'] + '/':<12} {detail}  ·  {s['label']}")
        if s.get("problem"):
            lines.append(f"   -> {s['problem']}")
    lines += ["", f"Materiale riservato (GDPR): {report['reserved_files']} file, "
              "esclusi dalla catena e non elencati"]
    if report.get("patto_sindaci_folder"):
        lines.append(f"{PATTO_DIR}/: raccolta a mano di 'epah fonti patto-sindaci', non usata dalla run")
    if report["unrecognised_entries"]:
        lines.append("Elementi non riconosciuti (ignorati): "
                     + ", ".join(report["unrecognised_entries"]))
    if report["required_missing"]:
        lines.append("BLOCCANTE: manca il bundle pilota in pilota/")
    elif report["invalid"]:
        lines.append("BLOCCANTE: correggere le sottocartelle segnate con !!")
    else:
        mode = " --allow-incomplete" if report["pending"] else ""
        lines.append(f"Pronto: epah outputs run --data-dir \"{report['folder']}\"{mode}")
    lines.append("La presenza dei file non ne verifica il contenuto.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah dati",
                                     description="Cartella fissa dei dati reali locali")
    actions = parser.add_subparsers(dest="action", required=True)
    for name, text in (("init", "Crea le sottocartelle standard e LEGGIMI.txt"),
                       ("inventario", "Elenca fonti presenti e lacune, senza modificare nulla")):
        action = actions.add_parser(name, help=text)
        action.add_argument("--dir", type=Path, default=DEFAULT_DIR)
        if name == "inventario":
            action.add_argument("--json", action="store_true", help="Output JSON per audit")
    args = parser.parse_args(argv)
    try:
        if args.action == "init":
            result = init(args.dir)
            print(f"Cartella dati pronta: {result['folder']}")
            print("Creati: " + (", ".join(result["created"]) or "nulla, era già presente"))
            return 0
        report = inventory(args.dir)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json
          else format_inventory(report))
    return 0
