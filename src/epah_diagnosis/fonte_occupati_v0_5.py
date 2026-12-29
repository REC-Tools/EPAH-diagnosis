"""Employment rate of residents aged 20-64 per Comune, from ISTAT (permanent census).

Reader: the expert and the maintainer choosing which indicators to show. Where
fewer adults of working age have a job, fewer households can count on a wage.
The rate says nothing about pay, hours or contracts: this is a descriptor of the
local economy, not a measure of energy poverty.

Source: ISTAT, municipal table of the composite fragility index
(DF_COMP_FRA_IND_MUNICIPAL_01). Only the elementary indicator EMPL_RATE_20_64 is
read: employed residents aged 20-64 / residents aged 20-64 x 100. The composite
index in the same table is never used. The table has the rate only, without the
two counts, so small Comuni cannot be flagged one by one. Candidate preview only:
no ranking, no score, no atlas entry until the maintainer records a decision.
"""
from __future__ import annotations

import argparse
import csv
import http.client
from pathlib import Path

from . import fonti_output_v0_5 as out
from . import istat_sdmx_v0_7 as istat
from .https_open import urlopen

HELP = "tasso di occupazione 20-64 anni per Comune (ISTAT, Censimento permanente, online)"
PREFIX = "occupati"
TABLE = "occupati_per_comune.csv"
SOURCE = "ISTAT, tasso di occupazione 20-64 anni, elaborazione sul Censimento permanente"
FLOW = "DF_COMP_FRA_IND_MUNICIPAL_01"
DIMENSIONS = ("FREQ", "REF_AREA", "DATA_TYPE")
RATE, PERCENT = "EMPL_RATE_20_64", "VAL_PERC"
ITEM_ID = "occupati_20_64"
NOTE = ("Residenti tra 20 e 64 anni che hanno un lavoro, su tutti i residenti della stessa età. Non dice quanto "
        "guadagnano, né se il lavoro è stabile o a tempo pieno: non misura la povertà energetica. La fonte non "
        "pubblica i conteggi: nei Comuni più piccoli bastano poche persone per cambiare molto la quota.")
ITEMS = [{"id": ITEM_ID, "label": "Occupati tra 20 e 64 anni (ISTAT)", "note": NOTE}]


def preview_values(found: dict[str, dict[str, float]], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        rate = found.get(code, {}).get(RATE)
        if rate is None:
            continue
        if rate > 100:
            raise ValueError(f"tasso di occupazione oltre 100 % per il Comune {code}: {rate}")
        values[code] = {ITEM_ID: out.item(value=f"{rate:.1f} %".replace(".", ","),
                                          detail="dei residenti tra 20 e 64 anni", year=year)}
        extra[code] = {"occupati_20_64_pct": f"{rate:.2f}"}
    return values, extra


def run(out_dir: Path, *, file: Path | None = None, municipalities: dict[str, str] | None = None,
        opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    url = None
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
    else:
        url = istat.data_url(FLOW, DIMENSIONS, municipalities)
        print("Richiesta a ISTAT per i 27 Comuni: può richiedere un minuto", flush=True)
        data, raw_name, origin = istat.download(url, timeout=timeout, opener=opener), f"{FLOW}.csv", "api_istat_sdmx"
    rows = [row for row in istat.read_rows(data, FLOW, DIMENSIONS) if row["DATA_TYPE"] == RATE]
    if any(row.get("UNIT_MEAS") != PERCENT for row in rows):
        raise ValueError("il tasso di occupazione non è più in percentuale: la tavola ISTAT è cambiata")
    years = {row["TIME_PERIOD"] for row in rows if row["OBS_VALUE"].strip()}
    if not years:
        raise ValueError("nessun anno con il tasso di occupazione 20-64 anni: la tavola ISTAT è cambiata")
    year = max(years)
    values, extra = preview_values(istat.cells(rows, "DATA_TYPE", year), municipalities, year)
    manifest = {
        "schema_version": "0.5-occupati-1", "origin": origin, "source_url": url, "source_page": istat.PAGE,
        "source_flow": FLOW, "source_file": raw_name, "reference_year": year, "licence": istat.LICENCE,
        "definition": "occupati di 20-64 anni / popolazione di 20-64 anni × 100, tasso pubblicato da ISTAT",
        "rate_code": RATE, "numerator_denominator": "non pubblicati nella tavola: solo il tasso",
        "data_nature": "elaborazione ISTAT su dati del Censimento permanente", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, reddito da lavoro, ore lavorate e tipo di contratto",
        "not_used": "indice composito di fragilità e altri indicatori della stessa tavola",
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti occupati", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="SDMX-CSV ISTAT già scaricato (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/occupati-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova tra qualche minuto\n")
    except (ValueError, OSError, RuntimeError, csv.Error) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Anno {manifest['reference_year']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Dato mancante: {', '.join(manifest['missing_codes'])}")
    return 0
