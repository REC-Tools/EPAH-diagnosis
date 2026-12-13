"""Residents aged 80 and over in each Comune, from the ISTAT POSAS population file.

Reader: the expert and the maintainer choosing which indicators to show. The
share of very old residents refines the 65+ share already in the atlas: the
oldest people spend more time at home and are more sensitive to cold. It is a
demographic descriptor, not a measure of energy poverty, and it overlaps
strongly with the 65+ share.

Source: ISTAT POSAS (population by single year of age, Comune), the same file
that `istat_posas.py` reads for the 65+ and 0-11 shares. The method is the
same: skip the age-999 total row, sum single ages per Comune, divide by the
sum of all ages. Candidate preview only: no ranking, no score, no atlas entry
until the maintainer records a decision (`epah decisioni approva anziani-80`).
"""
from __future__ import annotations

import argparse
import csv
import http.client
import io
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

from . import fonti_output_v0_5 as out
from .istat_posas import POSAS_2026_URL, _detect_header, _pick_column

HELP = "residenti con 80 anni e più per Comune (ISTAT POSAS, online)"
PREFIX = "anziani-80"
TABLE = "anziani_80_per_comune.csv"
SOURCE = "ISTAT, popolazione residente per età (POSAS)"
PAGE = "https://demo.istat.it"
LICENCE = ("Dati ISTAT: riutilizzo consentito citando la fonte "
           "(https://www.istat.it/note-legali/); verificare la licenza dell'anno scaricato.")
DEFAULT_YEAR = "2026"
AGE_THRESHOLD = 80
SMALL_POPULATION = 100  # below this the share moves by whole percentage points per person
MAX_BYTES = 200 * 1024 * 1024
USER_AGENT = "EPAH-diagnosis/0.6"
ITEM_ID = "quota_80_piu"
NOTE = ("Quota di residenti con 80 anni compiuti o più sul totale dei residenti. Descrittore demografico: "
        "non misura la povertà energetica e si sovrappone alla quota 65+. L'anno più recente è una "
        "stima provvisoria ISTAT.")
ITEMS = [{"id": ITEM_ID, "label": "Residenti con 80 anni e più (ISTAT POSAS)", "note": NOTE}]
CODE_COLUMNS = ("codice comune", "codice_comune", "codice", "pro_com_t")
NAME_COLUMNS = ("comune", "denominazione", "nome comune")
AGE_COLUMNS = ("eta", "età")
TOTAL_COLUMNS = ("totale", "tot_p", "tot")


def _thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def _code(value) -> str | None:
    text = str(value or "").strip()
    return text.zfill(6) if re.fullmatch(r"\d{1,6}", text) else None


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("file POSAS non decodificabile come UTF-8 né Latin-1")


def csv_text(data: bytes, name: str) -> str:
    """CSV text from a POSAS ZIP (the smallest CSV inside) or from a plain CSV."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        return _decode(data)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = sorted((n for n in archive.namelist() if n.lower().endswith(".csv")), key=len)
        if not names:
            raise ValueError(f"nessun file CSV dentro '{name}'")
        return _decode(archive.read(names[0]))


def aggregate(text: str) -> tuple[dict[str, dict], dict]:
    """{code: {"nome", "totale", "oltre", "riga_999"}} and the column names used.

    Ages are summed per Comune; the age-999 row is only a cross-check. The run stops
    if a Comune has two rows for the same age, because summing them would double-count.
    """
    table, delimiter = _detect_header(text)
    rows = list(csv.DictReader(io.StringIO(table), delimiter=delimiter))
    if not rows:
        raise ValueError("tabella POSAS vuota")
    fields = list(rows[0].keys())
    columns = {"codice": _pick_column(fields, CODE_COLUMNS), "comune": _pick_column(fields, NAME_COLUMNS),
               "eta": _pick_column(fields, AGE_COLUMNS), "totale": _pick_column(fields, TOTAL_COLUMNS)}
    found: dict[str, dict] = {}
    seen: set[tuple[str, int]] = set()
    for row in rows:
        code = _code(row.get(columns["codice"]))
        raw_age = (row.get(columns["eta"]) or "").strip()
        raw_total = (row.get(columns["totale"]) or "").strip().replace(".", "")
        if code is None or not raw_age or not raw_total:
            continue
        try:
            age, value = int(raw_age), int(raw_total)
        except ValueError:
            continue
        entry = found.setdefault(code, {"nome": (row.get(columns["comune"]) or "").strip(),
                                        "totale": 0, "oltre": 0, "riga_999": None})
        if age == 999:
            entry["riga_999"] = value
            continue
        if (code, age) in seen:
            raise ValueError(f"il Comune {code} ha più righe per l'età {age} (forse una colonna di sesso o "
                             f"di stato civile): sommarle raddoppierebbe i residenti, controllare il file")
        seen.add((code, age))
        entry["totale"] += value
        if age >= AGE_THRESHOLD:
            entry["oltre"] += value
    return found, columns


def preview_values(found: dict[str, dict], municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    when = f"1° gennaio {year}"
    for code in sorted(municipalities):
        entry = found.get(code)
        if entry is None or entry["totale"] <= 0:
            continue
        total, over = entry["totale"], entry["oltre"]
        share = over / total * 100
        notes, flag = [], False
        if entry["riga_999"] is not None and entry["riga_999"] != total:
            notes.append(f"la somma delle età ({_thousands(total)}) differisce dal totale della fonte "
                         f"({_thousands(entry['riga_999'])}): controllare")
            flag = True
        small = total < SMALL_POPULATION
        if small:
            notes.append(f"meno di {SMALL_POPULATION} residenti: la quota cambia molto con poche persone")
            flag = True
        values[code] = {ITEM_ID: out.item(
            value=f"{share:.1f} %".replace(".", ","),
            detail=f"{_thousands(over)} su {_thousands(total)} residenti al {when}",
            year=year, note="; ".join(notes), flag=flag)}
        extra[code] = {"residenti_80_piu": str(over), "popolazione_totale": str(total),
                       "quota_80_piu_pct": f"{share:.2f}", "denominatore_piccolo": str(small),
                       "nome_fonte": entry["nome"]}
    return values, extra


def download(url: str, *, timeout: int = 180, opener=urlopen, max_bytes: int = MAX_BYTES) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise RuntimeError(f"ISTAT HTTP {exc.code} per {url}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Errore di rete verso ISTAT: {exc}") from exc
    if len(data) > max_bytes:
        raise RuntimeError(f"File oltre {max_bytes // (1024 * 1024)} MB: scaricamento interrotto")
    if len(data) < 100:
        raise RuntimeError(f"Risposta vuota da {url}")
    return data


def year_from_name(name: str) -> str | None:
    match = re.search(r"POSAS[-_ ]?(20\d\d)", name, flags=re.IGNORECASE)
    return match.group(1) if match else None


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None, url: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
        year = year or year_from_name(file.name)
        if not year:
            raise ValueError(f"anno POSAS non riconoscibile dal nome '{file.name}': indicarlo con --anno")
    else:
        year = year or DEFAULT_YEAR
        if url is None and year != DEFAULT_YEAR:
            raise ValueError(f"link noto solo per l'anno {DEFAULT_YEAR}: per {year} usare --url o --file")
        url = url or POSAS_2026_URL
        print(f"Scaricamento ISTAT POSAS {year}: {url}", flush=True)
        data, origin = download(url, timeout=timeout, opener=opener), "download_istat"
        raw_name = Path(url.split("?")[0].rstrip("/")).name or f"POSAS_{year}.zip"
    found, columns = aggregate(csv_text(data, raw_name))
    values, extra = preview_values(found, municipalities, year)
    missing = sorted(set(municipalities) - set(values))
    manifest = {
        "origin": origin, "source_url": url if origin == "download_istat" else None, "source_page": PAGE,
        "source_file": raw_name, "posas_year": year, "licence": LICENCE,
        "definition": f"residenti con età >= {AGE_THRESHOLD} anni / residenti totali (somma delle età singole)",
        "method_reference": "stesso lettore e stessa regola di istat_posas.py (65+ e 0-11): riga età 999 esclusa",
        "not_measured": "povertà energetica; descrittore demografico sovrapposto alla quota 65+",
        "small_population_threshold": SMALL_POPULATION, "reading": {"columns": columns},
        "missing_codes": missing,
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti anziani-80", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="File POSAS già scaricato (ZIP o CSV)")
    parser.add_argument("--anno", help=f"Anno POSAS (predefinito {DEFAULT_YEAR}; dal nome del file se c'è)")
    parser.add_argument("--url", help="Link diverso al file POSAS, se ISTAT lo ha cambiato")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/anziani-80-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, url=args.url, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica il file "
                       f"a mano da {PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, csv.Error, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"POSAS {manifest['posas_year']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Comuni assenti o non usabili nella fonte (dato mancante): {', '.join(manifest['missing_codes'])}")
    return 0
