"""Fibre coverage (FTTH) per Comune (ISTAT, from AGCOM maps).

Reader: the expert and the maintainer choosing which indicators to show. Where fibre is
missing, online services and energy communities can be harder to use, and leaflets or
desks matter more. The value is the share of map cells reached by the network, not of
families, and it does not say who has a subscription: context only, outside the Signals.

Source: ISTAT, "A misura di Comune", workbook "13 Ricerca e innovazione", table 2.1,
from AGCOM data. The table gives the percentage only. The 2024 values are not comparable
with the previous years: many Comuni drop sharply from 2023 to 2024. In the
atlas by maintainer decision of 2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import http.client
from pathlib import Path
import zipfile

from . import fonti_output_v0_5 as out
from . import misura_comune_v0_7 as istat
from .https_open import urlopen

HELP = "copertura della fibra FTTH per Comune (ISTAT su dati AGCOM, online)"
PREFIX = "fibra"
TABLE = "fibra_per_comune.csv"
SOURCE = "ISTAT, A misura di Comune, su dati AGCOM"
WORKBOOK = "13-Ricerca-innovazione.xlsx"
TITLE = ("fiber to the home", "per comune")
ITEM_ID = "copertura_fibra"
NOTE = ("Quota delle celle della mappa AGCOM raggiunte dalla fibra fino a casa (FTTH). Conta aree, non famiglie, e "
        "non dice chi ha un abbonamento. I valori dal 2024 non si confrontano con gli anni prima. Non misura la "
        "povertà energetica. La fonte pubblica solo la percentuale, senza i conteggi.")
ITEMS = [{"id": ITEM_ID, "label": "Copertura della fibra FTTH (ISTAT su dati AGCOM)", "note": NOTE}]


def preview_values(found: dict[str, float | None], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        share = found.get(code)
        if share is None:
            continue
        values[code] = {ITEM_ID: out.item(value=f"{share:.1f} %".replace(".", ","),
                                          detail=f"delle celle della mappa AGCOM nel {year}", year=year)}
        extra[code] = {"copertura_fibra_pct": f"{share:.4f}"}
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
    found, year, title = istat.read_table(data, TITLE, year)
    values, extra = preview_values(found, municipalities, year)
    manifest = {
        "schema_version": "0.5-fibra-1", "origin": "download_istat" if url else "file_locale",
        "source_url": url, "source_page": istat.PAGE, "source_file": raw_name,
        "source_table": title, "reference_year": year, "licence": istat.LICENCE,
        "definition": "celle raggiunte da copertura FTTH / celle raggiunte × 100",
        "numerator_denominator": "non pubblicati nella tavola: la fonte dà solo la percentuale",
        "data_nature": "stima (copertura della rete calcolata per celle)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, famiglie raggiunte, abbonamenti, velocità effettiva",
        "series_break": "i valori dal 2024 non sono confrontabili con il 2022 e il 2023",
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti fibra", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help=f"File ISTAT '{WORKBOOK}' già scaricato")
    parser.add_argument("--anno", help="Anno da leggere (predefinito: il più recente nella tavola)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/fibra-<data>")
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
