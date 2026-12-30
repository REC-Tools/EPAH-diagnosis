"""Read one municipal table of the ISTAT workbooks "A misura di Comune".

Reader: whoever adds a source from these files to `epah fonti`. Every workbook has one
sheet per table, with the title in the first row and one column per year. A symbol such
as "." or ".." means that the value is not available: it is never a zero.
"""
from __future__ import annotations

import io
import math
import re

from openpyxl import load_workbook

from .download import fetch
from .https_open import urlopen

BASE = "https://www.istat.it/storage/misura-comune/"
PAGE = ("https://www.istat.it/statistica-sperimentale/"
        "aggiornamento-degli-indicatori-del-sistema-informativo-a-misura-di-comune/")
LICENCE = "CC BY 4.0, salvo diversa indicazione (https://www.istat.it/note-legali/)."
USER_AGENT = "EPAH-diagnosis/0.7"
MAX_BYTES = 100 * 1024 * 1024
CODE_COLUMN = "codice comune istat"
NOT_AVAILABLE = {"", ".", "-", "–", "..", "...", "n.d.", "nd"}


def download(name: str, *, timeout: int = 180, opener=urlopen) -> bytes:
    return fetch(BASE + name, source="ISTAT", headers={"User-Agent": USER_AGENT}, max_bytes=MAX_BYTES,
                 timeout=timeout, opener=opener)


def _text(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _number(value, code: str, highest: float) -> float | None:
    if _text(value).lower() in NOT_AVAILABLE:
        return None
    try:
        number = float(value) if isinstance(value, (int, float)) else float(_text(value).replace(",", "."))
    except ValueError:
        raise ValueError(f"valore non numerico per il Comune {code}: '{_text(value)}'") from None
    if not math.isfinite(number) or not 0 <= number <= highest:
        raise ValueError(f"valore fuori dai limiti attesi per il Comune {code}: {number}")
    return number


def read_table(data: bytes, title_words: tuple[str, ...], year: str | None = None, *,
               highest: float = 100) -> tuple[dict[str, float | None], str, str]:
    """({ISTAT code: value or None}, year read, title) of the only sheet whose title has all the words.

    Without ``year`` the most recent year column is used. ``highest`` is 100 for a
    percentage; pass `math.inf` for counts.
    """
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        matches = []
        for sheet in book.worksheets:
            first = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
            title = _text(next((cell for cell in first if cell is not None), ""))
            if all(word in title.lower() for word in title_words):
                matches.append((sheet, title))
        if len(matches) != 1:
            raise ValueError(f"attesa una sola tavola con '{', '.join(title_words)}' nel titolo, trovate "
                             f"{len(matches)}: il file ISTAT è cambiato")
        sheet, title = matches[0]
        found, column, code_column = {}, None, None
        for row in sheet.iter_rows(values_only=True):
            if column is None:
                names = [_text(cell).lower() for cell in row]
                if CODE_COLUMN not in names:
                    continue
                code_column = names.index(CODE_COLUMN)
                years = {name: i for i, name in enumerate(names) if re.fullmatch(r"20\d\d", name)}
                year = year or max(years, default=None)
                if year not in years:
                    raise ValueError(f"anno {year} assente: la tavola ha {', '.join(sorted(years)) or 'nessun anno'}")
                column = years[year]
                continue
            code = _text(row[code_column]) if len(row) > code_column else ""
            if not re.fullmatch(r"\d{1,6}", code):
                continue
            code = code.zfill(6)
            if code in found:
                raise ValueError(f"il Comune {code} compare due volte nella tavola ISTAT: controllare")
            found[code] = _number(row[column] if len(row) > column else None, code, highest)
        if column is None:
            raise ValueError("intestazione 'Codice comune Istat' non trovata nella tavola ISTAT")
        return found, year, title
    finally:
        book.close()
