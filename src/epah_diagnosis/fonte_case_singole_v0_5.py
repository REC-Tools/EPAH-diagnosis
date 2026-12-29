"""Share of occupied homes in single-dwelling buildings per Comune, from the ISTAT 2021 census.

Reader: the expert and the maintainer choosing which indicators to show. A home
that is alone in its building usually has more outer walls and roof than a flat,
so it tends to lose more heat. The source says nothing about insulation, floor
area or heating: this is a descriptor of the housing stock, not a measure of
energy poverty.

Source: ISTAT permanent census, "Abitazioni occupate e non occupate per tipo di edificio
- comuni" (DF_DCSS_HCUE_COM_7_COM). Numerator: homes occupied by at least one resident
in residential buildings with one dwelling. Denominator: all homes occupied by at least
one resident. The counts are ISTAT estimates with decimals. The categories must add up
to the published total, otherwise the Comune is a missing value. In the atlas (reading
direction "higher") by maintainer decision of 2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import math
from pathlib import Path

from . import fonti_output_v0_5 as out
from . import istat_sdmx_v0_7 as istat
from .https_open import urlopen
from .pochi_casi_v0_6 import THRESHOLD

HELP = "abitazioni occupate in edifici con un solo alloggio per Comune (ISTAT, Censimento 2021, online)"
PREFIX = "case-singole"
TABLE = "case_singole_per_comune.csv"
SOURCE = "ISTAT, Censimento permanente, abitazioni per tipo di edificio"
FLOW = "DF_DCSS_HCUE_COM_7_COM"
DIMENSIONS = ("FREQ", "REF_AREA", "INDICATOR", "GENDER", "MARITAL_STATUS", "COUNTRY_BIRTH", "HOUSEHOLD_TYPE",
              "FAMILY_NUCLEI_TYPE", "NUM_MEMB", "TYPE_OF_BUILDING")
OCCUPIED = "DW_RESPERS"
SINGLE, TOTAL = "N_DW_1", "TOTAL"
PARTS = (SINGLE, "N_DW_2", "N_DW_GE3", "NOTRB")  # 1, 2, 3 or more dwellings; non-residential buildings
TOLERANCE = 0.01  # the source rounds its decimals
SMALL_DENOMINATOR = THRESHOLD
ITEM_ID = "abitazioni_edificio_singolo"
NOTE = ("Abitazioni occupate da residenti che sono l'unico alloggio dell'edificio, sul totale di quelle occupate da "
        "residenti. In genere disperdono più calore di un appartamento, ma la fonte non dice se sono isolate o "
        "ristrutturate: non misura la povertà energetica. Conteggi stimati da ISTAT.")
ITEMS = [{"id": ITEM_ID, "label": "Abitazioni in edifici con un solo alloggio (ISTAT)", "note": NOTE}]


def _whole(number: float) -> str:
    return f"{round(number):,}".replace(",", ".")


def count(entry: dict[str, float]) -> tuple[float, float] | None:
    """(homes in single-dwelling buildings, all occupied homes), or None if the source does not allow it."""
    total = entry.get(TOTAL)
    if not total or not math.isclose(sum(entry.get(code, 0) for code in PARTS), total, abs_tol=TOLERANCE):
        return None  # an absent category cannot be read as zero
    return entry.get(SINGLE, 0), total


def preview_values(found: dict[str, dict[str, float]], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        counted = count(found.get(code, {}))
        if counted is None:
            continue
        single, total = counted
        share, small = single / total * 100, total < SMALL_DENOMINATOR
        values[code] = {ITEM_ID: out.item(
            value=f"{share:.1f} %".replace(".", ","),
            detail=f"circa {_whole(single)} su {_whole(total)} abitazioni occupate da residenti", year=year, flag=small,
            note=f"meno di {SMALL_DENOMINATOR} abitazioni: la quota cambia molto con pochi casi" if small else "")}
        extra[code] = {"abitazioni_edificio_singolo": f"{single:.2f}", "abitazioni_occupate": f"{total:.2f}",
                       "abitazioni_edificio_singolo_pct": f"{share:.2f}", "denominatore_piccolo": str(small)}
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
    rows = [row for row in istat.read_rows(data, FLOW, DIMENSIONS) if row["INDICATOR"] == OCCUPIED]
    # More recent years can carry the total only, without the type of building.
    years = {row["TIME_PERIOD"] for row in rows if row["TYPE_OF_BUILDING"] == SINGLE}
    if not years:
        raise ValueError("nessun anno con le abitazioni occupate per tipo di edificio: la tavola ISTAT è cambiata")
    year = max(years)
    values, extra = preview_values(istat.cells(rows, "TYPE_OF_BUILDING", year), municipalities, year)
    manifest = {
        "schema_version": "0.5-case-singole-1", "origin": origin, "source_url": url, "source_page": istat.PAGE,
        "source_flow": FLOW, "source_file": raw_name, "reference_year": year, "licence": istat.LICENCE,
        "definition": ("abitazioni occupate da residenti in edifici residenziali con un solo alloggio / "
                       "abitazioni occupate da residenti × 100"),
        "numerator_code": SINGLE, "denominator_code": TOTAL,
        "absent_categories_rule": "valgono zero solo se le categorie pubblicate sommano al totale",
        "data_nature": "stima (Censimento permanente, conteggi con decimali)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, isolamento, superficie e impianto; case a schiera non distinte",
        "small_denominator_threshold": SMALL_DENOMINATOR,
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti case-singole", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="SDMX-CSV ISTAT già scaricato (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/case-singole-<data>")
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
