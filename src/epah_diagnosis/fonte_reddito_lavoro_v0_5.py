"""Mean income from employment per Comune (MEF IRPEF tax returns).

Reader: the expert and the maintainer choosing which indicators to show. The mean total
income mixes wages, pensions and a few high incomes from other sources. This one looks
only at people with a wage: income from employment and similar / taxpayers declaring it.
Part-time and seasonal work lower it as much as low hourly pay does, and the source does
not tell them apart. It is not a measure of energy poverty.

It is a command of its own, not a fourth item of `redditi-mef`, although the file is the
same: a new column there would change the approved table and drop its three indicators
from the atlas until they are registered again. In the atlas (reading direction "lower")
by maintainer decision of 2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import io
from pathlib import Path
import zipfile

from . import fonte_redditi_mef_v0_5 as mef
from . import fonti_output_v0_5 as out
from .https_open import urlopen
from .mef_income import _detect_header, _to_float_it, _to_int
from .pochi_casi_v0_6 import THRESHOLD

HELP = "reddito medio da lavoro dipendente per Comune (MEF IRPEF, online)"
PREFIX = "reddito-lavoro"
TABLE = "reddito_lavoro_per_comune.csv"
FREQUENCY = ("Reddito da lavoro dipendente e assimilati - Frequenza",)
AMOUNT = ("Reddito da lavoro dipendente e assimilati - Ammontare in euro",)
ITEM_ID = "reddito_lavoro_dipendente"
NOTE = ("Reddito da lavoro dipendente e assimilati diviso per le persone che lo dichiarano, euro lordi all'anno. "
        "Part-time e lavori di pochi mesi abbassano la media: non è lo stipendio di chi lavora a tempo pieno tutto "
        "l'anno. Non misura la povertà energetica.")
ITEMS = [{"id": ITEM_ID, "label": "Reddito medio da lavoro dipendente (MEF)", "note": NOTE}]


def read_rows(text: str) -> dict[str, tuple[int | None, float | None]]:
    """{ISTAT code: (people with a wage, total EUR)}; an empty cell is None, never zero."""
    table, delimiter = _detect_header(text)
    reader = csv.DictReader(io.StringIO(table), delimiter=delimiter)
    fields = [name for name in reader.fieldnames or [] if name]
    code_column, people_column, amount_column = (
        mef._column(fields, names) for names in (mef.CODE_COLUMNS, FREQUENCY, AMOUNT))
    found = {}
    for row in reader:
        code = mef._code(row.get(code_column))
        if code is None:
            continue
        if code in found:
            raise ValueError(f"il Comune {code} compare due volte nel file MEF: controllare")
        people = (row.get(people_column) or "").strip()
        found[code] = (_to_int(people) if people else None, _to_float_it(row.get(amount_column)))
    return found


def preview_values(found: dict, municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        people, amount = found.get(code, (None, None))
        if not people or people < 0 or amount is None or amount <= 0:
            continue
        mean, small = amount / people, people < THRESHOLD
        values[code] = {ITEM_ID: out.item(
            value=f"{mef._thousands(mean)} €",
            detail=f"{mef._thousands(amount)} € su {mef._thousands(people)} persone con reddito da lavoro dipendente",
            year=year, flag=small,
            note=f"meno di {THRESHOLD} lavoratori dipendenti: la media cambia molto con pochi casi" if small else "")}
        extra[code] = {"reddito_lavoro_medio_euro": f"{mean:.2f}", "lavoratori_dipendenti": str(people),
                       "reddito_lavoro_ammontare_euro": f"{amount:.2f}", "denominatore_piccolo": str(small)}
    return values, extra


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    url = None
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
        year = year or mef.year_from_name(file.name)
        if not year:
            raise ValueError(f"anno d'imposta non riconoscibile dal nome '{file.name}': indicarlo con --anno")
    else:
        year = year or mef.DEFAULT_YEAR
        url = mef.URL_PATTERN.format(year=year)
        print(f"Scaricamento MEF IRPEF comunale, anno d'imposta {year}: {url}", flush=True)
        data, raw_name, origin = mef.download(url, timeout=timeout, opener=opener), Path(url).name, "download_mef"
    values, extra = preview_values(read_rows(mef.csv_text(data, raw_name)), municipalities, year)
    manifest = {
        "schema_version": "0.5-reddito-lavoro-1", "origin": origin, "source_url": url, "source_page": mef.PAGE,
        "source_file": raw_name, "tax_year": year, "reference_year": year, "licence": mef.LICENCE,
        "definition": f"{AMOUNT[0]} / {FREQUENCY[0]}",
        "data_nature": "misura (dichiarazioni dei redditi)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, ore e mesi lavorati, redditi non dichiarati",
        "overlaps": "reddito_medio (stesso file MEF, tutti i redditi)",
        "small_denominator_threshold": THRESHOLD, "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{mef.SOURCE}, anno d'imposta {year}",
                             year=year, items=ITEMS, values=values, municipalities=municipalities,
                             extra_columns=extra, manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti reddito-lavoro", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="ZIP o CSV MEF già scaricato, anche da redditi-mef (offline)")
    parser.add_argument("--anno", help=f"Anno d'imposta (predefinito {mef.DEFAULT_YEAR}; dal nome del file se c'è)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/reddito-lavoro-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova, oppure scarica lo ZIP "
                       f"a mano da {mef.PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, csv.Error, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"MEF anno d'imposta {manifest['tax_year']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Dato mancante: {', '.join(manifest['missing_codes'])}")
    return 0
