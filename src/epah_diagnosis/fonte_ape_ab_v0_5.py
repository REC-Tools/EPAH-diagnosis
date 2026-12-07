"""Preview of residential EPC in the best classes (A4-A1, and A4-B) per Comune.

Reader: the EPAH expert and Enercade, who asked for the Handbook 1 additional
Facilities/Housing indicator "EPC bands of dwelling higher than B" ("percentage
of dwellings with EPC higher than B out of total dwellings with certificate").
The wording is ambiguous: "higher than B" may exclude B (A4-A1) or include it
(A4-B). Both shares are shown side by side until the working group decides.

Same source and cautions as H05 (`ape_fg_bridge_v0_5`, imported unchanged): the
audited `epah sources acquire ape` snapshot, counting only certificates marked
`eligible` (producer residential flag S, active, not expired, valid class and
dates). The residential filter is the producer's and stays unverified;
certificates are not dwellings. By default the newest completed APE snapshot
already under `work/fonti/` (for example the one saved by `epah fonti ape-fg`)
is verified offline and reused; `--run` names one, `--scarica` forces a new
download. A Comune without eligible certificates is a missing value, never
zero. Dashboard per Comune preview only: not an atlas slot, no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from . import fonti_output_v0_5 as out
from .ape_fg_bridge_v0_5 import CLASSES, STATUS, normalise
from .review_workflow_v0_4 import ROOT

HELP = "APE residenziali in classe migliore di B (A4-A1 e A4-B), da snapshot APE (online)"
PREFIX = "ape-ab"
TABLE = "ape_ab_per_comune.csv"
SOURCE = "Regione Piemonte, APE (SICEE) tramite epah sources acquire ape"
COMPLETED = ("ready_for_source_review", "incomplete_source_review")
BETTER_THAN_B = ("A4", "A3", "A2", "A1")
B_OR_BETTER = BETTER_THAN_B + ("B",)
COMMON_NOTE = ("Descrive certificati APE, non abitazioni: un edificio può averne più d'uno e molte "
               "abitazioni non ne hanno. Filtro residenziale del produttore (flag S) non verificato; "
               "solo APE validi alla data della fotografia. Approssima l'indicatore aggiuntivo EPAH "
               "\"EPC bands of dwelling higher than B\" (Handbook 1, Facilities/Housing). "
               "Decisione del manutentore del 2026-12-07 (registro docs/v0_5_decisioni_indicatori.json): "
               "si usa solo la quota A4–A1, classe B esclusa (lettura letterale di \"higher than B\"); "
               "la quota A4–B resta calcolata nella tabella solo per trasparenza e non è approvata. "
               "Bozza tecnica, nessuna graduatoria.")
ITEMS = [
    {"id": "APE_A", "label": "APE residenziali validi in classe A4–A1 (migliori di B)",
     "note": "Lettura \"higher than B\" = B esclusa. " + COMMON_NOTE},
    {"id": "APE_AB", "label": "APE residenziali validi in classe A4–B (B o migliori)",
     "note": "Lettura \"higher than B\" = B inclusa. " + COMMON_NOTE},
]
GROUPS = {"APE_A": BETTER_THAN_B, "APE_AB": B_OR_BETTER}


def _run_json(path: Path) -> dict | None:
    try:
        manifest = json.loads((path / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) else None


def resolve_run(path: Path) -> Path:
    """Accept the acquisition folder itself or an `epah fonti ape-fg` package containing `acquisizione/`."""
    return path / "acquisizione" if (path / "acquisizione" / "run.json").is_file() else path


def find_snapshot(fonti_dir: Path) -> Path | None:
    """Newest completed APE acquisition under `work/fonti/` (by `acquired_at`), or None."""
    if not fonti_dir.is_dir():
        return None
    best = None
    for receipt in [*fonti_dir.glob("*/run.json"), *fonti_dir.glob("*/acquisizione/run.json")]:
        manifest = _run_json(receipt.parent)
        if not manifest or manifest.get("source") != "ape" or manifest.get("phase") not in COMPLETED:
            continue
        key = (str(manifest.get("acquired_at", "")), receipt.parent.as_posix())
        if best is None or key > best[0]:
            best = (key, receipt.parent)
    return best[1] if best else None


def _share(numerator: int, denominator: int) -> str:
    return f"{100 * numerator / denominator:.1f}".replace(".", ",") + " %"


def compute(run: Path) -> tuple[str, dict[str, dict], list[str], bytes]:
    """Per-Comune counts from `coverage.csv`; return date, rows by code, gaps and normalised CSV.

    The class counts and the single-date check come from `ape_fg_bridge_v0_5.normalise`, the
    same reading used for H05; coverage states say which Comuni have no eligible certificate.
    """
    with tempfile.TemporaryDirectory(prefix="epah-ape-ab-") as temporary:
        target = Path(temporary) / "ape_classi_normalizzate.csv"
        reference_date, _ = normalise(run / "coverage.csv", target)
        normalised = target.read_bytes()
        with target.open(encoding="utf-8", newline="") as stream:
            counts: dict[str, dict[str, int]] = {}
            for row in csv.DictReader(stream):
                counts.setdefault(row["municipality_code"].zfill(6), {})[row["group"]] = int(row["count"])
    with (run / "coverage.csv").open(encoding="utf-8-sig", newline="") as stream:
        coverage = {row["municipality_code"].zfill(6): row for row in csv.DictReader(stream)}
    rows, gaps = {}, []
    for code, row in sorted(coverage.items()):
        groups = counts.get(code, {})
        if row["coverage_state"] != "eligible_records_present":
            if any(groups.get(c, 0) for c in CLASSES):
                raise ValueError(f"Fonte incoerente: {row['municipality']} senza certificati validi ma con conteggi")
            gaps.append(f"{row['municipality']} ({row['coverage_state']})")
            continue
        total = sum(groups.get(c, 0) for c in CLASSES)
        if total <= 0:
            raise ValueError(f"Fonte incoerente: {row['municipality']} con certificati validi ma totale zero")
        rows[code] = {"totale": total, "quarantena": int(row.get("quarantined_records") or 0),
                      **{key: sum(groups.get(c, 0) for c in group) for key, group in GROUPS.items()}}
    return reference_date, rows, gaps, normalised


def build(out_dir: Path, *, run: Path | None = None, download: bool = False,
          fonti_dir: Path = ROOT / "work" / "fonti", registry_path: Path = ROOT / "data" / "municipalities.csv",
          fetch=None, now: datetime | None = None) -> dict:
    """Write the preview folder; return its manifest."""
    from .open_energy_intake import acquire, audit
    clock = now or datetime.now(timezone.utc)
    if run is not None:
        run, origin = resolve_run(run), "acquisizione_indicata"
    elif not download and (found := find_snapshot(fonti_dir)) is not None:
        run, origin = found, "acquisizione_esistente"
    else:
        run, origin = fonti_dir / f"ape-acquisizione-{clock.astimezone():%Y%m%d-%H%M%S}", "download"
        print("Download APE Regione Piemonte (fotografia corrente, a pagine)", flush=True)
        acquire("ape", registry_path, run, fetch=fetch, now=clock)
    receipt = _run_json(run)
    if not receipt or receipt.get("source") != "ape" or receipt.get("phase") not in COMPLETED:
        raise ValueError(f"{run.name}: non è un'acquisizione APE completata (manca run.json valido)")
    if origin != "download":
        print(f"Verifica offline della fotografia APE in {run.name}", flush=True)
        audit(run)   # hashes and offline replay of the archived responses
    reference_date, rows, gaps, normalised = compute(run)
    municipalities = out.registry(registry_path)
    if not rows:
        raise ValueError("Nessun Comune ha certificati APE validi: anteprima non costruita")
    values, extra = {}, {}
    for code, row in rows.items():
        flag = row["quarantena"] > 0
        note = (f"{row['quarantena']} certificati in quarantena (dati non validi) esclusi dal conteggio."
                if flag else "")
        values[code] = {key: out.item(_share(row[key], row["totale"]), f"{row[key]} su {row['totale']} APE validi",
                                      reference_date, note, flag) for key in GROUPS}
        extra[code] = {"ape_validi": str(row["totale"]), "ape_a4_a1": str(row["APE_A"]),
                       "ape_a4_b": str(row["APE_AB"]), "ape_quarantena": str(row["quarantena"])}
    manifest = {
        "source_command": "epah fonti ape-ab", "origin": origin, "ape_run": run.name,
        "ape_acquired_at": receipt.get("acquired_at"), "reference_date": reference_date,
        "epah_indicator": {"handbook": "EPAH Handbook 1, indicatori aggiuntivi Facilities/Housing",
                           "name": "EPC bands of dwelling higher than B",
                           "relation": "approssima (certificati, non abitazioni)",
                           "decision": "solo A4-A1 (APE_A, classe B esclusa): decisione del manutentore del 2026-12-07 "
                                       "nel registro docs/v0_5_decisioni_indicatori.json; APE_AB (A4-B) "
                                       "calcolata solo per trasparenza, non approvata"},
        "residential_filter_verified": False, "unit_of_count": "certificati APE validi, non abitazioni",
        "municipalities_without_eligible_certificates": gaps,
    }
    raw = {name: (run / name).read_bytes() for name in ("run.json", "coverage.csv", "qa.json")}
    raw["ape_classi_normalizzate.csv"] = normalised
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=reference_date,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files=raw, now=clock)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti ape-ab", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/ape-ab-<data>")
    parser.add_argument("--run", type=Path, help="Acquisizione APE già fatta (o pacchetto di 'epah fonti ape-fg')")
    parser.add_argument("--scarica", action="store_true",
                        help="Scarica una nuova fotografia invece di riusare l'ultima in work/fonti")
    args = parser.parse_args(argv)
    if args.run and args.scarica:
        parser.exit(2, "BLOCKED: usare --run oppure --scarica, non entrambi\n")
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, run=args.run, download=args.scarica)
    except (ValueError, OSError, RuntimeError, csv.Error, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE ({STATUS}): {out_dir / TABLE}")
    print(f"Fotografia APE del {manifest['reference_date']} ({manifest['origin']}: {manifest['ape_run']}); "
          f"copertura {manifest['coverage']}. Approvata solo la quota A4-A1 (decisione del 2026-12-07); A4-B calcolata per trasparenza.")
    if manifest["municipalities_without_eligible_certificates"]:
        print("Dato mancante (non zero) per " + ", ".join(manifest["municipalities_without_eligible_certificates"]))
    return 0
