"""Share of cars below the Euro 4 emission standard in each Comune (ISTAT, from the ACI register).

Reader: the expert and the maintainer choosing which indicators to show. An old
car often goes with a small spending margin and higher fuel use, so the share
helps to describe transport-related vulnerability. It is not a measure of energy
poverty: an old car can also be a second car or a choice.

Source: ISTAT, "A misura di Comune", workbook "11 Territorio e ambiente", table
"Autovetture circolanti con standard di emissioni inferiori alla classe Euro 4 per
comune". The table gives the percentage only: the number of cars is not published
there, so no numerator or denominator is written and none is reconstructed.
Candidate preview only: no ranking, no score, no atlas entry until the maintainer
records a decision (`epah decisioni approva auto-euro4`).
"""
from __future__ import annotations

import argparse
import http.client
import io
import math
from pathlib import Path
import re
import zipfile

from openpyxl import load_workbook

from . import fonti_output_v0_5 as out
from .download import fetch
from .https_open import urlopen

HELP = "auto sotto la classe Euro 4 per Comune (ISTAT su dati ACI, online)"
PREFIX = "auto-euro4"
TABLE = "auto_euro4_per_comune.csv"
SOURCE = "ISTAT, A misura di Comune, su dati ACI"
PAGE = ("https://www.istat.it/statistica-sperimentale/"
        "aggiornamento-degli-indicatori-del-sistema-informativo-a-misura-di-comune/")
URL = "https://www.istat.it/storage/misura-comune/11-Territorio-e-ambiente.xlsx"
LICENCE = "CC BY 4.0, salvo diversa indicazione (https://www.istat.it/note-legali/)."
MAX_BYTES = 100 * 1024 * 1024
USER_AGENT = "EPAH-diagnosis/0.6"
ITEM_ID = "auto_sotto_euro4"
TITLE_WORDS = ("autovetture", "inferiori alla classe euro 4", "per comune")
CODE_COLUMN = "codice comune istat"
NOT_AVAILABLE = {"", "-", "–", "..", "...", "n.d.", "nd"}
NOTE = ("Quota di autovetture sotto la classe Euro 4 sul totale delle auto circolanti. Un'auto vecchia non "
        "indica da sola una difficoltà economica: non misura la povertà energetica. La fonte non pubblica il "
        "numero di auto: nei Comuni piccoli poche auto possono spostare molto la quota.")
ITEMS = [{"id": ITEM_ID, "label": "Auto sotto la classe Euro 4 (ISTAT su dati ACI)", "note": NOTE}]


def _text(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _code(value) -> str | None:
    text = _text(value)
    return text.zfill(6) if re.fullmatch(r"\d{1,6}", text) else None


def _share(value, code: str) -> float | None:
    """Percentage, or None when the source marks it as not available. Zero stays zero."""
    if _text(value).lower() in NOT_AVAILABLE:
        return None
    try:
        number = float(value) if isinstance(value, (int, float)) else float(_text(value).replace(",", "."))
    except ValueError:
        raise ValueError(f"valore non numerico per il Comune {code}: '{_text(value)}'") from None
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise ValueError(f"percentuale fuori da 0-100 per il Comune {code}: {number}")
    return number


def read_table(data: bytes, year: str | None = None) -> tuple[dict[str, float | None], str, dict]:
    """{code: share or None}, the year read and how the table was recognised.

    The sheet is found by its title, not by its position. Without ``year`` the most
    recent year column is used.
    """
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        matches = []
        for sheet in book.worksheets:
            first = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
            title = _text(next((cell for cell in first if cell is not None), ""))
            if all(word in title.lower() for word in TITLE_WORDS):
                matches.append((sheet, title))
        if len(matches) != 1:
            raise ValueError(f"attesa una sola tavola comunale sulle auto sotto Euro 4, trovate {len(matches)}: "
                             "il file ISTAT è cambiato")
        sheet, title = matches[0]
        header, found, column, code_column = None, {}, None, None
        for row in sheet.iter_rows(values_only=True):
            if header is None:
                names = [_text(cell).lower() for cell in row]
                if CODE_COLUMN not in names:
                    continue
                header, code_column = names, names.index(CODE_COLUMN)
                years = {name: i for i, name in enumerate(names) if re.fullmatch(r"20\d\d", name)}
                if not years:
                    raise ValueError("nessuna colonna con l'anno nella tavola ISTAT")
                year = year or max(years)
                if year not in years:
                    raise ValueError(f"anno {year} assente: la tavola ha {', '.join(sorted(years))}")
                column = years[year]
                continue
            code = _code(row[code_column]) if len(row) > code_column else None
            if code is None:
                continue
            if code in found:
                raise ValueError(f"il Comune {code} compare due volte nella tavola ISTAT: controllare")
            found[code] = _share(row[column] if len(row) > column else None, code)
        if header is None:
            raise ValueError("intestazione 'Codice comune Istat' non trovata nella tavola ISTAT")
        return found, year, {"sheet": sheet.title, "title": title, "years": sorted(years)}
    finally:
        book.close()


def preview_values(found: dict[str, float | None], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code in sorted(municipalities):
        share = found.get(code)
        if share is None:
            continue
        values[code] = {ITEM_ID: out.item(value=f"{share:.1f} %".replace(".", ","),
                                          detail=f"delle auto circolanti nel {year}", year=year)}
        extra[code] = {"auto_sotto_euro4_pct": f"{share:.4f}"}
    return values, extra


def download(url: str = URL, *, timeout: int = 180, opener=urlopen, max_bytes: int = MAX_BYTES) -> bytes:
    return fetch(url, source="ISTAT", headers={"User-Agent": USER_AGENT},
                 max_bytes=max_bytes, timeout=timeout, opener=opener)


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
    else:
        print(f"Scaricamento ISTAT, A misura di Comune: {URL}", flush=True)
        data, raw_name, origin = download(timeout=timeout, opener=opener), Path(URL).name, "download_istat"
    found, year, reading = read_table(data, year)
    values, extra = preview_values(found, municipalities, year)
    manifest = {
        "schema_version": "0.5-auto-euro4-1", "origin": origin,
        "source_url": URL if origin == "download_istat" else None, "source_page": PAGE, "source_file": raw_name,
        "reference_year": year, "licence": LICENCE,
        "definition": "autovetture circolanti sotto la classe Euro 4 / autovetture circolanti × 100",
        "numerator_denominator": "non pubblicati nella tavola: la fonte dà solo la percentuale",
        "data_nature": "misura da registro amministrativo (Pubblico Registro Automobilistico, ACI)",
        "territorial_detail": "Comune",
        "not_measured": "povertà energetica; uso effettivo dell'auto e spesa per carburante",
        "reading": reading, "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti auto-euro4", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="File ISTAT '11-Territorio-e-ambiente.xlsx' già scaricato")
    parser.add_argument("--anno", help="Anno da leggere (predefinito: il più recente nella tavola)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/auto-euro4-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova, oppure scarica il file "
                       f"a mano da {PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Anno {manifest['reference_year']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Dato mancante nella fonte: {', '.join(manifest['missing_codes'])}")
    return 0
