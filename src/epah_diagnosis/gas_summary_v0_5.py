"""Gas network and domestic gas by municipality from the public Piemonte source.

Reader: the expert and Enercade. EPAH Handbook 1 lists "households connected
to the gas grid" and households relying only on oil or wood among local
indicators; in mountain hamlets the absence of a gas network shapes heating
costs. This step reuses the audited `epah sources acquire gas` download and
adds a per-Comune table for the most recent year covered by the source.

Cautions carried from the source QA: units are still under review and a zero
does not prove the absence of a network or of households. The table therefore
reports whether the source names a distributor (yes / not named / unknown) and
keeps every numeric state explicit. The producer's own label "COMUNE NON IN
GAS" is reported as such (a declaration of the source, not a deduction from a
zero), with any contradiction against observed consumption listed. Candidate preview only: no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from .directory_publication import staged_directory
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-gas-municipal-summary-1"
DISTRIBUTORS = ("denomdistrib1", "denomdistrib2", "denomdistrib3")
NOT_IN_GAS = "COMUNE NON IN GAS"


def _normal(text: str) -> str:
    return " ".join((text or "").upper().split())


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def latest_household_run(root: Path = ROOT) -> Path | None:
    """Newest work/fonti/istat-famiglie-* with a complete table, if any."""
    base = root / "work" / "fonti"
    if not base.is_dir():
        return None
    for path in sorted(base.glob("istat-famiglie-*"), reverse=True):
        try:
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if manifest.get("coverage") == "27/27" and (path / "famiglie_per_comune.csv").is_file():
            return path
    return None


def summarize(gas_run: Path, households: Path | None = None) -> tuple[list[dict], dict]:
    records = _rows(gas_run / "records.csv")
    present = {}
    for row in records:
        if row.get("coverage_state") == "source_row_present":
            present.setdefault(row["anno"], []).append(row)
    if not present:
        raise ValueError("La fonte gas non contiene righe per i 27 Comuni negli anni richiesti")
    year = max(present, key=lambda y: (len(present[y]), y))
    by_code = {row["municipality_code"]: row for row in records if row["anno"] == year}
    families, families_year = {}, None
    if households is not None:
        for row in _rows(households / "famiglie_per_comune.csv"):
            if row.get("famiglie_totali"):
                families[row["codice_istat"]] = int(row["famiglie_totali"])
                families_year = row["anno"]
    # The producer fills distributor names only in some years (2020 in the real
    # source); use the most recent year that names one, for the same municipality.
    mentions: dict[str, tuple[str, list[str]]] = {}
    for row in sorted(records, key=lambda r: r["anno"]):
        named = [row.get(k).strip() for k in DISTRIBUTORS if (row.get(k) or "").strip()]
        if named:
            mentions[row["municipality_code"]] = (row["anno"], named)
    table, inconsistencies = [], []
    for code, row in sorted(by_code.items()):
        source = row.get("coverage_state") == "source_row_present"
        mention_year, names = mentions.get(code, ("", []))
        declared_none = any(_normal(n) == NOT_IN_GAS for n in names)
        names = [n for n in names if _normal(n) != NOT_IN_GAS]
        if names:
            network = "distributore_indicato"
        elif declared_none:
            network = "comune_non_in_gas_secondo_la_fonte"
        else:
            network = "nessun_distributore_nella_fonte" if source else "sconosciuto"
        state = row.get("domesticosm3_state") or "missing_source_row"
        if declared_none and state == "observed" and int(row.get("domesticosm3_value") or 0) > 0:
            inconsistencies.append(code)
        value = row.get("domesticosm3_value") or ""
        per_family = ""
        if state == "observed" and families.get(code):
            per_family = round(int(value) / families[code])
        table.append({
            "codice_istat": code, "comune": row.get("municipality", ""), "anno": year,
            "rete_gas": network, "distributori": " | ".join(names), "anno_distributore": mention_year,
            "citygate_snam": row.get("citygatesnam") or "",
            "consumo_domestico": value, "stato_consumo_domestico": state,
            "famiglie": families.get(code, ""), "anno_famiglie": families_year or "",
            "consumo_domestico_per_famiglia": per_family,
            "unita_da_verificare": True, "stato": STATUS})
    info = {"year": year, "rows_in_year": len(present[year]),
            "years_with_rows": {y: len(r) for y, r in sorted(present.items())},
            "households_run": str(households) if households else None,
            "households_year": families_year,
            "declared_not_in_gas_with_consumption": inconsistencies}
    return table, info


PREFIX = "gas"
TABLE = "gas_per_comune.csv"
# Preview items (same block as the `fonte_*` commands). H12 enters the atlas as a category, with a
# signal only for "Comune non in gas" (maintainer decision, 2026-12-14); H06_gas (domestic
# consumption, units still under review) stays a Dashboard per Comune preview.
PREVIEW_ITEMS = [
    {"id": "H12", "label": "Rete gas", "note": "Dalla fonte regionale: il distributore indicato o la dichiarazione "
                                               "\"COMUNE NON IN GAS\"; uno zero di consumo non prova l'assenza di rete."},
    {"id": "H06_gas", "label": "Consumo domestico di gas per famiglia",
     "note": "Unità ancora da verificare nella fonte; non è un consumo energetico totale."},
]
NETWORK_TEXT = {"distributore_indicato": ("Presente", "Distributore indicato dalla fonte"),
                "comune_non_in_gas_secondo_la_fonte": ("Comune non in gas", "Dichiarato dalla fonte regionale"),
                "nessun_distributore_nella_fonte": ("Non indicato dalla fonte",
                                                   "La fonte non indica un distributore")}


def preview_cells(row: dict) -> dict[str, str]:
    """`H12_*` and `H06_gas_*` display cells. A Comune absent from the source is missing, never a category."""
    network = row["rete_gas"]
    value, detail = NETWORK_TEXT.get(network, ("", "Comune assente dalla fonte"))
    if row["distributori"]:
        detail += f": {row['distributori']} (indicato nel {row['anno_distributore']})"
    note = ("Senza gas il riscaldamento dipende da legna, GPL, gasolio o elettricità."
            if network == "comune_non_in_gas_secondo_la_fonte" else "")
    if not value:
        note = "Dato mancante nella fonte: non vale zero."
    cells = {"H12_valore": value, "H12_dettaglio": detail,
             "H12_anno": str(row["anno_distributore"] or row["anno"]), "H12_nota": note,
             "H12_segnala": str(network in {"nessun_distributore_nella_fonte", "sconosciuto"})}
    state, per_family = row["stato_consumo_domestico"], row["consumo_domestico_per_famiglia"]
    if per_family != "":
        consumption = (f"{per_family} per famiglia",
                       f"{row['consumo_domestico']} in tutto, famiglie ISTAT {row['anno_famiglie']}")
    elif state == "source_zero":
        consumption = ("0", "Consumo domestico pari a zero nella fonte")
    else:
        consumption = ("", f"Valore non disponibile ({state or 'assente'})")
    cells.update({"H06_gas_valore": consumption[0], "H06_gas_dettaglio": consumption[1],
                  "H06_gas_anno": str(row["anno"]), "H06_gas_nota": PREVIEW_ITEMS[1]["note"],
                  "H06_gas_segnala": "True"})
    return cells


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out_dir: Path, *, gas_run: Path | None = None, years: list[int] | None = None,
          households: Path | None = None, registry: Path = ROOT / "data/municipalities.csv",
          fetch=None, now: datetime | None = None, root: Path = ROOT) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    with staged_directory(out_dir) as stage:
        return _fill(stage, gas_run=gas_run, years=years, households=households, registry=registry,
                     fetch=fetch, now=now, root=root)


def _fill(out_dir: Path, *, gas_run: Path | None, years: list[int] | None, households: Path | None,
          registry: Path, fetch, now: datetime | None, root: Path) -> dict:
    clock = now or datetime.now(timezone.utc)
    # A download inside the package is recorded by its folder name, not by the stage path.
    gas_run_label = str(gas_run)
    if gas_run is None:
        from .open_energy_intake import acquire
        years = years or list(range(clock.year - 6, clock.year))
        gas_run = out_dir / "acquisizione"
        gas_run_label = "acquisizione"
        print(f"Download fonte gas Piemonte, anni {years[0]}-{years[-1]}", flush=True)
        acquire("gas", registry, gas_run, years=years, fetch=fetch, now=clock)
    households = households if households is not None else latest_household_run(root)
    table, info = summarize(gas_run, households)
    table = [{"codice_istat": r["codice_istat"], "comune": r["comune"], **preview_cells(r), **r} for r in table]
    target = out_dir / TABLE
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    counts = {}
    for row in table:
        counts[row["rete_gas"]] = counts.get(row["rete_gas"], 0) + 1
    manifest = {"schema_version": SCHEMA_VERSION, "status": STATUS,
                "epah_indicators": "H12 (rete gas, dal distributore indicato) e H06 parziale (consumo domestico)",
                "source": "Regione Piemonte, Gan_vista_compl_comune_13662 via epah sources acquire gas",
                "gas_run": gas_run_label, **info, "network_counts": counts,
                "units_verified": False,
                "zero_is_not_absence": "Uno zero non dimostra assenza di rete o di famiglie",
                "created_at_utc": clock.astimezone(timezone.utc).isoformat(timespec="seconds"),
                "gas_per_comune_sha256": _sha(target),
                "scientific_approval": False, "publication_allowed": False,
                "canonical_data_modified": False, "no_ranking": True,
                "preview": {"prefix": PREFIX, "table": TABLE, "year": str(info["year"]), "complete": True,
                            "source": "Regione Piemonte, consumi gas per Comune", "items": PREVIEW_ITEMS}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"gas-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti gas", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/gas-<data>")
    parser.add_argument("--anni", type=int, nargs="+", help="Anni da scaricare (predefiniti: ultimi sei)")
    parser.add_argument("--run", type=Path, help="Usa un'acquisizione gas già fatta (offline)")
    parser.add_argument("--famiglie", type=Path, help="Cartella istat-famiglie (predefinita: la più recente)")
    args = parser.parse_args(argv)
    if args.run is not None and args.anni:
        parser.exit(2, "BLOCKED: --anni vale solo per un nuovo download, non con --run\n")
    out_dir = args.out_dir or default_out_dir()
    try:
        manifest = build(out_dir, gas_run=args.run,
                         years=sorted(set(args.anni)) if args.anni else None, households=args.famiglie)
    except (ValueError, OSError, RuntimeError, csv.Error) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'gas_per_comune.csv'}")
    counts = ", ".join(f"{k} {v}" for k, v in sorted(manifest["network_counts"].items()))
    print(f"Anno {manifest['year']} ({manifest['rows_in_year']}/27 Comuni nella fonte): {counts}")
    if manifest["households_year"]:
        print(f"Consumo per famiglia con famiglie ISTAT {manifest['households_year']}; unità da verificare.")
    return 0 if manifest["rows_in_year"] == 27 else 2
