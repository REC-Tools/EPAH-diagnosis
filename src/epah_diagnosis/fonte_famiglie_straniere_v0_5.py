"""Share of families made up only of foreign residents per Comune (ISTAT, permanent census).

Reader: the expert and the maintainer choosing which indicators to show. The share helps
to decide in which languages and through which channels families can be reached. It says
nothing about income, housing or bills and is never a sign of hardship by itself: in the
atlas it is context only, so it does not enter the Signals page.

Source: ISTAT, "A misura di Comune", workbook "3 Famiglie": table 2.1 gives the share,
table 1.1 the number of families on the same date. In the atlas by maintainer decision of
2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import http.client
import math
from pathlib import Path
import zipfile

from . import fonti_output_v0_5 as out
from . import misura_comune_v0_7 as istat
from .https_open import urlopen
from .pochi_casi_v0_6 import THRESHOLD

HELP = "famiglie composte solo da stranieri per Comune (ISTAT, Censimento permanente, online)"
PREFIX = "famiglie-straniere"
TABLE = "famiglie_straniere_per_comune.csv"
SOURCE = "ISTAT, A misura di Comune, Censimento permanente"
WORKBOOK = "3-Famiglie.xlsx"
SHARE_TITLE = ("famiglie con soli stranieri", "per comune")
TOTAL_TITLE = ("numero di famiglie al 31 dicembre", "per comune")
ITEM_ID = "famiglie_soli_stranieri"
NOTE = ("Famiglie in cui tutti i componenti hanno cittadinanza straniera, sul totale delle famiglie. Serve a capire "
        "in quali lingue e con quali canali raggiungere le famiglie. Non dice nulla su reddito, casa o bollette e "
        "non misura la povertà energetica.")
ITEMS = [{"id": ITEM_ID, "label": "Famiglie di soli stranieri (ISTAT)", "note": NOTE}]


def preview_values(shares: dict, totals: dict, municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        share, total = shares.get(code), totals.get(code)
        if share is None or not total:
            continue
        small, shown = total < THRESHOLD, f"{round(total):,}".replace(",", ".")
        values[code] = {ITEM_ID: out.item(
            value=f"{share:.1f} %".replace(".", ","), detail=f"di {shown} famiglie al 31/12/{year}", year=year,
            flag=small, note=f"meno di {THRESHOLD} famiglie: la quota cambia molto con pochi casi" if small else "")}
        extra[code] = {"famiglie_soli_stranieri_pct": f"{share:.4f}", "famiglie_totali": f"{total:g}",
                       "denominatore_piccolo": str(small)}
    return values, extra


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    if file is not None:
        data, raw_name, url = file.read_bytes(), file.name, None
    else:
        url = istat.BASE + WORKBOOK
        print(f"Scaricamento ISTAT, A misura di Comune: {url}", flush=True)
        data, raw_name = istat.download(WORKBOOK, timeout=timeout, opener=opener), WORKBOOK
    shares, year, share_title = istat.read_table(data, SHARE_TITLE, year)
    totals, _, total_title = istat.read_table(data, TOTAL_TITLE, year, highest=math.inf)
    values, extra = preview_values(shares, totals, municipalities, year)
    manifest = {
        "schema_version": "0.5-famiglie-straniere-1", "origin": "download_istat" if url else "file_locale",
        "source_url": url, "source_page": istat.PAGE, "source_file": raw_name,
        "source_tables": [share_title, total_title], "reference_year": year, "licence": istat.LICENCE,
        "definition": "famiglie con soli stranieri / famiglie × 100, al 31 dicembre",
        "numerator_denominator": "la fonte pubblica la quota e il totale delle famiglie, non il numeratore",
        "data_nature": "misura (Censimento permanente)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, reddito, condizioni della casa, lingua parlata",
        "small_denominator_threshold": THRESHOLD, "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti famiglie-straniere", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help=f"File ISTAT '{WORKBOOK}' già scaricato")
    parser.add_argument("--anno", help="Anno da leggere (predefinito: il più recente nella tavola)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/famiglie-straniere-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova, oppure scarica il file "
                       f"a mano da {istat.PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Anno {manifest['reference_year']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Dato mancante nella fonte: {', '.join(manifest['missing_codes'])}")
    return 0
