"""Share of daily work commuters who leave their Comune, from the ISTAT permanent census.

Reader: the expert and the maintainer choosing which indicators to show. Who works
in another Comune travels every day and depends on a car or on public transport.
The table does not say how people travel, how far or at what cost: this is context
on mobility, not a measure of transport or energy poverty.

Source: ISTAT permanent census, commuting for study or work
(DF_DCSS_ISTR_LAV_PEN_2_TV_5), resident population travelling daily, both sexes, reason
"work". Numerator: destination outside the Comune of usual residence. Denominator: every
destination. The two destinations must add up to the total, otherwise the Comune is a
missing value. ISTAT marks some cells as wrong zeros left by a loading test (status
JTEST): they are never read. In the atlas as context (reading direction "contesto") by
maintainer decision of 2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
from pathlib import Path

from . import fonti_output_v0_5 as out
from . import istat_sdmx_v0_7 as istat
from .https_open import urlopen

HELP = "chi lavora fuori Comune fra i pendolari per lavoro (ISTAT, Censimento permanente, online)"
PREFIX = "pendolari"
TABLE = "pendolari_per_comune.csv"
SOURCE = "ISTAT, Censimento permanente, spostamenti quotidiani per lavoro"
FLOW = "DF_DCSS_ISTR_LAV_PEN_2_TV_5"
DIMENSIONS = ("FREQ", "REF_AREA", "INDICATOR", "GENDER", "AGE_NOCLASS", "CITIZENSHIP", "EDU_ATTAIN", "CUR_ACT_STAT",
              "LOC_DEST", "REAS_COMMUTING")
CHOSEN = {"INDICATOR": "RP_COM_DAY", "GENDER": "T", "AGE_NOCLASS": "TOTAL", "CITIZENSHIP": "TOTAL",
          "EDU_ATTAIN": "ALL", "CUR_ACT_STAT": "99", "REAS_COMMUTING": "WK"}
OUTSIDE, INSIDE, TOTAL = "OMPUR", "SMPUR", "ALL"
WRONG_ZERO = "JTEST"  # ISTAT: '"0" valore errato usato per test caricamento'
SMALL_DENOMINATOR = 100
ITEM_ID = "lavoro_fuori_comune"
NOTE = ("Fra i residenti che ogni giorno si spostano per lavoro, quanti vanno in un altro Comune. Chi lavora da casa o "
        "non lavora non è contato. La fonte non dice con quale mezzo, quanto lontano o a quale costo: non misura la "
        "povertà energetica o dei trasporti. I dati fino al 2019 precedono la pandemia.")
ITEMS = [{"id": ITEM_ID, "label": "Chi lavora fuori Comune, fra i pendolari per lavoro (ISTAT)", "note": NOTE}]


def count(entry: dict[str, float]) -> tuple[int, int] | None:
    """(commuters leaving the Comune, all work commuters), or None if the source does not allow it."""
    if not {OUTSIDE, INSIDE, TOTAL} <= set(entry) or not entry[TOTAL]:
        return None
    if entry[OUTSIDE] + entry[INSIDE] != entry[TOTAL]:
        return None
    return int(entry[OUTSIDE]), int(entry[TOTAL])


def preview_values(found: dict[str, dict[str, float]], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        counted = count(found.get(code, {}))
        if counted is None:
            continue
        outside, total = counted
        share, small = outside / total * 100, total < SMALL_DENOMINATOR
        shown = [f"{number:,}".replace(",", ".") for number in counted]
        values[code] = {ITEM_ID: out.item(
            value=f"{share:.1f} %".replace(".", ","), year=year, flag=small,
            detail=f"{shown[0]} su {shown[1]} residenti che si spostano ogni giorno per lavoro",
            note=f"meno di {SMALL_DENOMINATOR} persone: la quota cambia molto con pochi casi" if small else "")}
        extra[code] = {"pendolari_lavoro_fuori": str(outside), "pendolari_lavoro": str(total),
                       "lavoro_fuori_comune_pct": f"{share:.2f}", "denominatore_piccolo": str(small)}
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
    rows = [row for row in istat.read_rows(data, FLOW, DIMENSIONS)
            if all(row[name] == code for name, code in CHOSEN.items()) and row.get("OBS_STATUS") != WRONG_ZERO]
    years = {row["TIME_PERIOD"] for row in rows if row["LOC_DEST"] == OUTSIDE}
    if not years:
        raise ValueError("nessun anno con i pendolari per lavoro fuori Comune: la tavola ISTAT è cambiata")
    year = max(years)
    values, extra = preview_values(istat.cells(rows, "LOC_DEST", year), municipalities, year)
    manifest = {
        "schema_version": "0.5-pendolari-1", "origin": origin, "source_url": url, "source_page": istat.PAGE,
        "source_flow": FLOW, "source_file": raw_name, "reference_year": year, "licence": istat.LICENCE,
        "definition": ("residenti che si spostano ogni giorno per lavoro fuori dal Comune di dimora abituale / "
                       "residenti che si spostano ogni giorno per lavoro × 100"),
        "numerator_code": OUTSIDE, "denominator_code": TOTAL, "fixed_codes": CHOSEN,
        "excluded_status": f"{WRONG_ZERO}: zeri che ISTAT dichiara errati, trattati come dato mancante",
        "data_nature": "conteggio del Censimento permanente (registri e indagini campionarie)",
        "territorial_detail": "Comune",
        "not_measured": "povertà energetica o dei trasporti, mezzo usato, distanza, tempo e costo del viaggio",
        "small_denominator_threshold": SMALL_DENOMINATOR,
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti pendolari", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="SDMX-CSV ISTAT già scaricato (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/pendolari-<data>")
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
