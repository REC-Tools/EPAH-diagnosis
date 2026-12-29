"""Read one municipal table of the ISTAT census (IstatData, SDMX) for the 27 Comuni.

Reader: whoever adds a census source to `epah fonti`. One request per table, no
retries: ISTAT allows five requests a minute and answers slowly.
"""
from __future__ import annotations

import csv
import io
import math

from .download import fetch
from .https_open import urlopen

BASE = "https://esploradati.istat.it/SDMXWS/rest"
PAGE = "https://esploradati.istat.it/databrowser/"
LICENCE = "CC BY 4.0, salvo diversa indicazione (https://www.istat.it/note-legali/)."
ACCEPT = "application/vnd.sdmx.data+csv;version=1.0.0"
USER_AGENT = "EPAH-diagnosis/0.6"
MAX_BYTES = 50 * 1024 * 1024


def data_url(flow: str, dimensions: tuple[str, ...], codes, *, version: str = "1.0") -> str:
    """URL of the annual data of ``codes``; every other dimension is left open."""
    fixed = {"FREQ": "A", "REF_AREA": "+".join(sorted(codes))}
    return f"{BASE}/data/IT1,{flow},{version}/{'.'.join(fixed.get(name, '') for name in dimensions)}"


def download(url: str, *, timeout: int = 180, opener=urlopen) -> bytes:
    return fetch(url, source="ISTAT", headers={"Accept": ACCEPT, "User-Agent": USER_AGENT},
                 max_bytes=MAX_BYTES, timeout=timeout, opener=opener)


def read_rows(data: bytes, flow: str, dimensions: tuple[str, ...]) -> list[dict[str, str]]:
    """Rows of the SDMX-CSV; stops when the table or its dimensions are not the expected ones."""
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    needed = {"DATAFLOW", *dimensions, "TIME_PERIOD", "OBS_VALUE"}
    if not rows or not needed <= set(rows[0]):
        raise ValueError(f"la risposta ISTAT non è la tavola {flow} attesa: controllare il file")
    if any(f":{flow}(" not in row["DATAFLOW"] for row in rows):
        raise ValueError(f"il file contiene una tavola diversa da {flow}")
    return rows


def cells(rows: list[dict[str, str]], dimension: str, year: str) -> dict[str, dict[str, float]]:
    """{Comune: {category: value}} for one year; empty cells are left out, never read as zero."""
    found: dict[str, dict[str, float]] = {}
    for row in rows:
        text = row["OBS_VALUE"].strip()
        if row["TIME_PERIOD"] != year or not text:
            continue
        area, category = row["REF_AREA"], row[dimension]
        value = float(text)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"valore non valido per il Comune {area}, categoria {category}: {text}")
        entry = found.setdefault(area, {})
        if category in entry:
            raise ValueError(f"il Comune {area} ha due valori per la categoria {category}: controllare il file")
        entry[category] = value
    return found
