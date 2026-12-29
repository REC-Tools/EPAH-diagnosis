"""Share of one-parent households in each Comune, from the ISTAT 2021 census.

Reader: the expert and the maintainer choosing which indicators to show. A
household with one parent usually relies on a single income to pay for energy.
It is a descriptor of household structure, not a measure of energy poverty: the
source says nothing about income, and the children can be adults.

Source: ISTAT permanent census, "Famiglie per tipologia della famiglia - comuni"
(DF_DCSS_POPHH_PHH_4_COM). Numerator: mothers or fathers with children in households
with a single family nucleus, with or without other residents. Denominator: all
households. ISTAT leaves out the empty categories: they count as zero only when the
published ones add up exactly to the one-nucleus total, otherwise the Comune is a
missing value. In the atlas (reading direction "higher") by maintainer decision of
2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
from pathlib import Path

from . import fonti_output_v0_5 as out
from . import istat_sdmx_v0_7 as istat
from .https_open import urlopen
from .pochi_casi_v0_6 import THRESHOLD

HELP = "famiglie con un solo genitore per Comune (ISTAT, Censimento 2021, online)"
PREFIX = "monogenitori"
TABLE = "monogenitori_per_comune.csv"
SOURCE = "ISTAT, Censimento permanente, famiglie per tipologia"
FLOW = "DF_DCSS_POPHH_PHH_4_COM"
DIMENSIONS = ("FREQ", "REF_AREA", "INDICATOR", "GENDER", "AGE_CLASS", "PRIVATE_HOUS_STATUS", "NUM_MEMB",
              "HOUSEHOLD_TYPE")
ALL_HOUSEHOLDS, ONE_NUCLEUS = "HH", "1FHH"
# "_1" = the same kind of nucleus living with other residents.
LONE_PARENTS = ("LONEM", "LONEM_1", "LONEF", "LONEF_1")
COUPLES = ("COUPF_W_C", "COUPF_W_C_1", "COUPF_WH_C", "COUPF_WH_C_1")
SMALL_DENOMINATOR = THRESHOLD  # households, as in `epah fonti istat-famiglie`
ITEM_ID = "famiglie_monogenitore"
NOTE = ("Famiglie con un solo nucleo formato da un genitore con figli, sul totale delle famiglie. I figli possono "
        "essere adulti e la fonte non dice il reddito: non misura la povertà energetica.")
ITEMS = [{"id": ITEM_ID, "label": "Famiglie con un solo genitore (ISTAT)", "note": NOTE}]


def _thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def count(entry: dict[str, float]) -> tuple[int, int] | None:
    """(one-parent households, all households), or None when the source does not allow it."""
    total, one_nucleus = entry.get(ALL_HOUSEHOLDS), entry.get(ONE_NUCLEUS)
    if not total or one_nucleus is None:
        return None
    if sum(entry.get(code, 0) for code in LONE_PARENTS + COUPLES) != one_nucleus:
        return None  # an absent category cannot be read as zero
    lone = sum(entry.get(code, 0) for code in LONE_PARENTS)
    if one_nucleus > total:
        raise ValueError("famiglie con un nucleo più numerose del totale: controllare il file ISTAT")
    return round(lone), round(total)


def preview_values(found: dict[str, dict[str, float]], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        counted = count(found.get(code, {}))
        if counted is None:
            continue
        lone, total = counted
        share, small = lone / total * 100, total < SMALL_DENOMINATOR
        values[code] = {ITEM_ID: out.item(
            value=f"{share:.1f} %".replace(".", ","),
            detail=f"{_thousands(lone)} su {_thousands(total)} famiglie", year=year, flag=small,
            note=f"meno di {SMALL_DENOMINATOR} famiglie: la quota cambia molto con pochi casi" if small else "")}
        extra[code] = {"famiglie_monogenitore": str(lone), "famiglie_totali": str(total),
                       "famiglie_monogenitore_pct": f"{share:.2f}", "denominatore_piccolo": str(small)}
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
    rows = istat.read_rows(data, FLOW, DIMENSIONS)
    year = max(row["TIME_PERIOD"] for row in rows)
    values, extra = preview_values(istat.cells(rows, "HOUSEHOLD_TYPE", year), municipalities, year)
    manifest = {
        "schema_version": "0.5-monogenitori-1", "origin": origin, "source_url": url, "source_page": istat.PAGE,
        "source_flow": FLOW, "source_file": raw_name, "reference_year": year, "licence": istat.LICENCE,
        "definition": "famiglie con un solo nucleo, genitore solo con figli / famiglie totali × 100",
        "numerator_codes": list(LONE_PARENTS), "denominator_code": ALL_HOUSEHOLDS,
        "absent_categories_rule": "valgono zero solo se le categorie pubblicate sommano al totale con un nucleo",
        "data_nature": "misura (Censimento permanente)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, reddito, età dei figli; genitori soli in famiglie con più nuclei",
        "small_denominator_threshold": SMALL_DENOMINATOR,
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti monogenitori", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="SDMX-CSV ISTAT già scaricato (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/monogenitori-<data>")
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
