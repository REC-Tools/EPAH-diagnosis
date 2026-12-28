"""H05 technical preview (residential EPC in classes F/G) from the open APE source.

Reader: the expert and Enercade, who need the H05 atlas slot filled without
hand-written normalised files. This bridge connects two parts that already
exist and stay unchanged: the audited `epah sources acquire ape` snapshot and
`scripts/prepare_v0_3_housing_candidates.py --indicator h05_ape_fg`.

Counts come from certificates the acquisition marks `eligible` (residential
flag S, active, not expired, valid class and dates). The residential filter is
the producer's flag and stays unverified, as the atlas requires. A municipality
with no eligible certificate becomes an explicit gap ("dato mancante", never a
zero): maintainer decision of 2026-12-03 for Levone and Locana. The run stops
only if a gap has counts (inconsistent source) or every municipality is a gap.
Candidate preview only, no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import shutil

from .directory_publication import staged_directory
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
CLASSES = ("A4", "A3", "A2", "A1", "B", "C", "D", "E", "F", "G")
SCOPE = "valid_residential_ape"


def _prepare_module():
    path = ROOT / "scripts" / "prepare_v0_3_housing_candidates.py"
    spec = importlib.util.spec_from_file_location("prepare_v0_3_housing_candidates", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalise(coverage_csv: Path, target: Path) -> tuple[str, list[str]]:
    """Write the normalised class counts; return reference date and gaps."""
    with coverage_csv.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    dates = {row["as_of"] for row in rows}
    if len(dates) != 1:
        raise ValueError(f"La fotografia APE ha più date di riferimento: {sorted(dates)}")
    gaps = [f"{row['municipality']} ({row['coverage_state']})" for row in rows
            if row["coverage_state"] != "eligible_records_present"]
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, lineterminator="\n", fieldnames=(
            "municipality_code", "municipality", "reference_date", "data_scope", "group", "count"))
        writer.writeheader()
        for row in rows:
            counts = {c: int(row[f"class_{c}"] or 0) for c in CLASSES}
            for group, count in (*counts.items(), ("total", sum(counts.values()))):
                writer.writerow({"municipality_code": row["municipality_code"],
                                 "municipality": row["municipality"], "reference_date": row["as_of"],
                                 "data_scope": SCOPE, "group": group, "count": count})
    return dates.pop(), gaps


def build(out_dir: Path, *, ape_run: Path | None = None, registry: Path = ROOT / "data/municipalities.csv",
          fetch=None, now: datetime | None = None) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete.

    Missing municipalities are a finished outcome, not a crash: the folder is
    published with the download and ``riepilogo.json`` explaining the gaps,
    and only then the ValueError is raised.
    """
    with staged_directory(out_dir) as stage:
        summary = _fill(stage, ape_run=ape_run, registry=registry, fetch=fetch, now=now)
    if summary["result"] == "not_built_missing_municipalities":
        raise ValueError("H05: nessun Comune ha certificati validi; anteprima non costruita")
    return summary


def _fill(out_dir: Path, *, ape_run: Path | None, registry: Path, fetch, now: datetime | None) -> dict:
    # A download inside the package is recorded by its folder name, not by the stage path.
    ape_run_label = str(ape_run)
    if ape_run is None:
        from .open_energy_intake import acquire
        ape_run = out_dir / "acquisizione"
        ape_run_label = "acquisizione"
        print("Download APE Regione Piemonte (fotografia corrente, a pagine)", flush=True)
        acquire("ape", registry, ape_run, fetch=fetch, now=now or datetime.now(timezone.utc))
    normalised = out_dir / "ape_classi_normalizzate.csv"
    reference_date, gaps = normalise(ape_run / "coverage.csv", normalised)
    summary = {"status": STATUS, "reference_date": reference_date, "ape_run": ape_run_label,
               "original_export": "run.json dell'acquisizione (hash di tutte le risposte API)",
               "municipalities_without_eligible_certificates": gaps,
               "residential_filter_verified": False, "scientific_approval": False,
               "publication_allowed": False}
    if len(gaps) == 27:
        summary["result"] = "not_built_missing_municipalities"
        (out_dir / "riepilogo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8")
        return summary
    prepare = _prepare_module()
    code = prepare.main(["--indicator", "h05_ape_fg", "--normalized-csv", str(normalised),
                         "--original-export", str(ape_run / "run.json"),
                         "--registry", str(registry), "--out-dir", str(out_dir / "h05"),
                         *(["--allow-missing"] if gaps else [])])
    if code != 0:
        raise RuntimeError("Lo script H05 non ha prodotto l'anteprima")
    qa = json.loads((out_dir / "h05" / "qa.json").read_text(encoding="utf-8"))["qa"]
    summary.update(result="h05_preview_ready_partial" if gaps else "h05_preview_ready",
                   coverage=qa["coverage"], weighted_share_pct=qa["weighted_share_pct"],
                   total_certificates=qa["total_denominator"])
    (out_dir / "riepilogo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    return summary


def install(package: Path, slot: Path) -> Path:
    """Copy the H05 files into an empty data-folder slot; never overwrite."""
    if not slot.is_dir():
        raise FileNotFoundError(f"Cartella {slot} assente: creare la cartella dati con 'epah dati init'")
    if any(p for p in slot.iterdir() if not p.name.startswith(".")):
        raise FileExistsError(f"{slot} non è vuota: svuotarla a mano prima di installare un nuovo pacchetto")
    for item in package.iterdir():
        shutil.copy2(item, slot / item.name)
    return slot


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"ape-fg-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti ape-fg", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/ape-fg-<data>")
    parser.add_argument("--run", type=Path, help="Usa un'acquisizione APE già fatta (offline)")
    parser.add_argument("--installa", action="store_true",
                        help="Copia il pacchetto in work/dati-reali/h05 se la cartella è vuota")
    parser.add_argument("--dati-dir", type=Path, default=ROOT / "work" / "dati-reali")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        summary = build(out_dir, ape_run=args.run)
        print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'h05'}")
        print(f"APE validi residenziali al {summary['reference_date']}: {summary['total_certificates']}; "
              f"quota F/G complessiva {summary['weighted_share_pct']}% (filtro residenziale non verificato)")
        if summary["municipalities_without_eligible_certificates"]:
            print(f"Copertura {summary['coverage']}: dato mancante (non zero) per "
                  + ", ".join(summary["municipalities_without_eligible_certificates"]))
        if args.installa:
            print(f"Installato in {install(out_dir / 'h05', args.dati_dir / 'h05')}")
    except (ValueError, OSError, RuntimeError, csv.Error, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    return 0
