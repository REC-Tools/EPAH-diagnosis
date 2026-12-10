"""Degree of urbanisation (DEGURBA) of each Comune from the Eurostat LAU list.

Reader: the expert and Enercade. The EPAH indicator dashboard splits several
indicators by degree of urbanisation (cities; towns and suburbs; rural areas).
Knowing the class of each Comune will later allow showing, next to it, the
Italian NATIONAL value of that class as a comparison, never as the value of the
Comune. This command only records the class: no EPAH value is imported.

Source: Eurostat, "Local Administrative Units (LAU)" correspondence tables
(one XLSX per LAU year, EU-27 and EFTA), which give for each LAU its code, its
name, its population and its DEGURBA class (1 cities, 2 towns and suburbs,
3 rural areas). The class is a territorial descriptor of the whole Comune: it
does not measure energy poverty. A Comune absent from the file (mergers,
changed codes) stays a missing value, never a class guessed from a neighbour.
Candidate preview only, no ranking.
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

HELP = "grado di urbanizzazione DEGURBA per Comune (Eurostat LAU, online)"
PREFIX = "urbanizzazione"
TABLE = "urbanizzazione_per_comune.csv"
SOURCE = "Eurostat, unità amministrative locali (LAU) e grado di urbanizzazione (DEGURBA)"
PAGE = "https://ec.europa.eu/eurostat/web/nuts/local-administrative-units"
LICENCE = ("Dati Eurostat: riutilizzo consentito citando la fonte (avviso di copyright Eurostat, "
           "https://ec.europa.eu/eurostat/help/copyright-notice).")
_BASE = "https://ec.europa.eu/eurostat/documents/345175/501971/"
# Links published on the Eurostat LAU page (checked on 2026-12-07). The page may
# change them: --url or --file always win.
URLS = {
    "2021": _BASE + "EU-27-LAU-2021-NUTS-2021.xlsx",
    "2022": _BASE + "EU-27-LAU-2022-NUTS-2021.xlsx",
    "2023": _BASE + "EU-27-LAU-2023-NUTS-2021.xlsx/40820469-1dad-6ec5-2318-46ea2993a1cf?t=1708527769154",
    "2024": _BASE + "EU-27-LAU-2024-NUTS-2024.xlsx/12971f56-c035-dbab-4d9f-ff1dcc617bb3?t=1737036272863",
}
DEFAULT_YEAR = "2024"  # most recent LAU year marked "validated" on the Eurostat page
MAX_BYTES = 60 * 1024 * 1024
USER_AGENT = "EPAH-diagnosis/0.5"
CLASSES = {"1": "Città", "2": "Piccole città e sobborghi", "3": "Aree rurali"}
ITEM_ID = "degurba"
NOTE = ("Descrittore territoriale del Comune intero secondo Eurostat: non misura la povertà energetica. "
        "La dashboard EPAH divide alcuni indicatori per questa classe; un eventuale confronto userà il "
        "valore nazionale italiano della classe, mai come valore del Comune.")
ITEMS = [{"id": ITEM_ID, "label": "Grado di urbanizzazione (DEGURBA, Eurostat)", "note": NOTE}]

# Explicit header aliases, compared after `_norm`. Anything else stops the run.
CODE_ALIASES = ("LAU CODE", "LAU ID", "LAU CODE NATIONAL", "CODICE ISTAT")
CLASS_ALIASES = ("DEGURBA", "DGURBA", "DEGURBA CLASS")
NAME_ALIASES = ("LAU NAME NATIONAL", "LAU NAME", "LAU NAME LATIN")
POPULATION_ALIASES = ("POPULATION", "POP", "TOTAL POPULATION")
COUNTRY_ALIASES = ("COUNTRY", "COUNTRY CODE", "CNTR CODE")
NUTS_ALIASES = ("NUTS 3 CODE", "NUTS3 CODE", "NUTS 3", "NUTS3", "NUTS CODE")
ITALY_SHEETS = ("IT", "ITALY", "ITALIA", "CSV")
HEADER_SEARCH_ROWS = 30


def _norm(text) -> str:
    return re.sub(r"[\s_]+", " ", str(text or "")).strip().upper()


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def normal_code(value) -> str | None:
    """Six-digit ISTAT code from a LAU code cell ("1007", 1007, "001007", "IT_001007")."""
    text = _cell(value)
    text = re.sub(r"^IT[_\-\s]?", "", text, flags=re.IGNORECASE)
    return text.zfill(6) if re.fullmatch(r"\d{1,6}", text) else None


def normal_class(value) -> str | None:
    text = _cell(value)
    text = text[:-2] if text.endswith(".0") else text
    return text if text in CLASSES else None


def _population(value) -> int | None:
    text = _cell(value).replace(" ", "")
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", text):
        text = re.sub(r"[.,]", "", text)
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number >= 0 and number.is_integer() else None


def _thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def _find(header: list[str], aliases: tuple[str, ...]) -> int | None:
    names = [_norm(h) for h in header]
    for alias in aliases:
        if alias in names:
            return names.index(alias)
    return None


def _population_column(header: list[str]) -> int | None:
    found = _find(header, POPULATION_ALIASES)
    if found is not None:
        return found
    candidates = [i for i, h in enumerate(header)
                  if re.fullmatch(r"(POPULATION|POP)\b.*", _norm(h)) and "CHANGE" not in _norm(h)]
    return candidates[0] if len(candidates) == 1 else None


def _table_from(rows: list[list]) -> tuple[list[str], list[list]] | None:
    """(header, data rows) when a header with code and DEGURBA appears in the first rows."""
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        header = [_cell(c) for c in row]
        if _find(header, CODE_ALIASES) is not None and _find(header, CLASS_ALIASES) is not None:
            return header, rows[index + 1:]
    return None


def read_sheets(data: bytes, name: str) -> dict[str, list[list]]:
    """{sheet: rows} from an XLSX workbook or from one CSV (`;` or `,`)."""
    if data[:2] == b"PK":
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise ValueError(f"{name} non è un file XLSX leggibile: {exc}") from exc
        try:
            return {sheet.title: [list(r) for r in sheet.iter_rows(values_only=True)] for sheet in book.worksheets}
        finally:
            book.close()
    if data.lstrip()[:1] == b"<":
        raise ValueError(f"{name} sembra una pagina web, non il file Eurostat: scaricarlo dal link del file")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    first = text.splitlines()[0] if text else ""
    delimiter = ";" if first.count(";") > first.count(",") else ","
    return {"csv": [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]}


def pick_table(sheets: dict[str, list[list]]) -> tuple[str, list[str], list[list]]:
    """Sheet "IT" first, then any sheet whose header has a LAU code and DEGURBA."""
    order = sorted(sheets, key=lambda s: (_norm(s) not in ITALY_SHEETS, list(sheets).index(s)))
    for sheet in order:
        found = _table_from(sheets[sheet])
        if found:
            return sheet, found[0], found[1]
    seen = {s: [h for h in (_cell(c) for c in (rows[0] if rows else [])) if h][:12] for s, rows in sheets.items()}
    raise ValueError("colonne del codice LAU e di DEGURBA non trovate. Attese: "
                     f"{' / '.join(CODE_ALIASES)} e {' / '.join(CLASS_ALIASES)}. "
                     f"Trovate (prima riga per foglio): {seen}")


def classify(sheets: dict[str, list[list]], municipalities: dict[str, str]) -> tuple[dict, dict]:
    """{code: {"classe", "popolazione", "nome_fonte"}} for the Comuni found, plus reading info."""
    sheet, header, rows = pick_table(sheets)
    code_at, class_at = _find(header, CODE_ALIASES), _find(header, CLASS_ALIASES)
    name_at, pop_at = _find(header, NAME_ALIASES), _population_column(header)
    country_at, nuts_at = _find(header, COUNTRY_ALIASES), _find(header, NUTS_ALIASES)
    if _norm(sheet) not in ITALY_SHEETS and country_at is None and nuts_at is None:
        raise ValueError(f"il foglio '{sheet}' non è quello dell'Italia e non ha una colonna del Paese o "
                         "del codice NUTS 3: i codici di altri Paesi potrebbero coincidere. "
                         "Usare il foglio IT (o un CSV esportato da quel foglio).")
    found: dict[str, dict] = {}
    conflicts, invalid_class, samples = set(), set(), []
    for row in rows:
        cells = list(row) + [None] * (len(header) - len(row))
        if country_at is not None and _cell(cells[country_at]).upper() not in ("", "IT"):
            continue
        if country_at is None and nuts_at is not None and not _cell(cells[nuts_at]).upper().startswith("IT"):
            continue
        code = normal_code(cells[code_at])
        if code and len(samples) < 5 and code not in samples:
            samples.append(code)
        if code not in municipalities:
            continue
        klass = normal_class(cells[class_at])
        if klass is None:
            invalid_class.add(code)
            continue
        entry = {"classe": klass, "popolazione": _population(cells[pop_at]) if pop_at is not None else None,
                 "nome_fonte": _cell(cells[name_at]) if name_at is not None else ""}
        if code in found and found[code]["classe"] != klass:
            conflicts.add(code)
        found.setdefault(code, entry)
    for code in conflicts | invalid_class:
        found.pop(code, None)
    if not found and not invalid_class and not conflicts:
        raise ValueError(f"nessuno dei {len(municipalities)} codici ISTAT trovato nel foglio '{sheet}' "
                         f"(colonna '{header[code_at]}'). Primi codici letti: {samples or 'nessuno'}. "
                         "Controllare che sia il file LAU con l'Italia e il formato dei codici.")
    info = {"sheet": sheet, "columns": {"codice": header[code_at], "degurba": header[class_at],
                                        "nome": header[name_at] if name_at is not None else None,
                                        "popolazione": header[pop_at] if pop_at is not None else None},
            "conflicting_codes": sorted(conflicts), "invalid_class_codes": sorted(invalid_class)}
    return found, info


def _same_name(a: str, b: str) -> bool:
    simple = lambda s: re.sub(r"[^a-z]", "", s.lower().replace("è", "e").replace("é", "e"))  # noqa: E731
    return simple(a) == simple(b)


def preview_values(found: dict, info: dict, municipalities: dict[str, str], year: str):
    values, extra = {}, {}
    for code, name in municipalities.items():
        if code in info["conflicting_codes"]:
            values[code] = {ITEM_ID: out.item(detail=f"LAU {year}", year=year, flag=True,
                                              note="Il file dà classi diverse per lo stesso codice: dato non usato.")}
            continue
        if code in info["invalid_class_codes"]:
            values[code] = {ITEM_ID: out.item(detail=f"LAU {year}", year=year, flag=True,
                                              note="Classe DEGURBA assente o non valida nel file: dato mancante.")}
            continue
        if code not in found:
            continue  # write_preview marks it as missing, never as a class
        entry = found[code]
        detail = f"LAU {year}"
        if entry["popolazione"] is not None:
            detail += f"; popolazione nella fonte {_thousands(entry['popolazione'])}"
        flag, note = False, ""
        if entry["nome_fonte"] and not _same_name(entry["nome_fonte"], name):
            flag, note = True, f"Nome nella fonte \"{entry['nome_fonte']}\": verificare il codice."
        values[code] = {ITEM_ID: out.item(f"{CLASSES[entry['classe']]} ({entry['classe']})", detail, year,
                                          note=note, flag=flag)}
        extra[code] = {"degurba_classe": entry["classe"], "nome_fonte": entry["nome_fonte"],
                       "popolazione_fonte": "" if entry["popolazione"] is None else str(entry["popolazione"])}
    return values, extra


def download(url: str, *, timeout: int = 180, opener=urlopen, max_bytes: int = MAX_BYTES) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise RuntimeError(f"Eurostat HTTP {exc.code} per {url}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Errore di rete verso Eurostat: {exc}") from exc
    if len(data) > max_bytes:
        raise RuntimeError(f"File oltre {max_bytes // (1024 * 1024)} MB: scaricamento interrotto")
    if len(data) < 100:
        raise RuntimeError(f"Risposta vuota da {url}")
    return data


def year_from_name(name: str) -> str | None:
    match = re.search(r"LAU[-_ ]?(20\d\d)", name, flags=re.IGNORECASE)
    return match.group(1) if match else None


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None, url: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
        year = year or year_from_name(file.name)
        if not year:
            raise ValueError(f"anno LAU non riconoscibile dal nome '{file.name}': indicarlo con --anno")
    else:
        year = year or DEFAULT_YEAR
        if url is None and year not in URLS:
            raise ValueError(f"nessun link noto per l'anno LAU {year} (noti: {', '.join(URLS)}): usare --url o --file")
        url = url or URLS[year]
        print(f"Scaricamento Eurostat LAU {year}: {url}", flush=True)
        data, origin = download(url, timeout=timeout, opener=opener), "download_eurostat"
        raw_name = Path(url.split("?")[0].rstrip("/")).name
        raw_name = raw_name if raw_name.lower().endswith((".xlsx", ".csv")) else f"EU-LAU-{year}.xlsx"
    found, info = classify(read_sheets(data, raw_name), municipalities)
    values, extra = preview_values(found, info, municipalities, year)
    missing = sorted(set(municipalities) - set(found))
    manifest = {
        "origin": origin, "source_url": url if origin == "download_eurostat" else None, "source_page": PAGE,
        "source_file": raw_name, "lau_year": year, "licence": LICENCE,
        "epah_link": "Classificazione per un futuro confronto con il valore nazionale della classe "
                     "nella dashboard EPAH; nessun valore EPAH importato.",
        "not_measured": "povertà energetica; il DEGURBA descrive il territorio, non le famiglie",
        "reading": info, "missing_codes": missing,
        "class_counts": {CLASSES[k]: sum(1 for e in found.values() if e["classe"] == k) for k in CLASSES},
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, LAU {year}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti urbanizzazione", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="File Eurostat LAU già scaricato (XLSX, o CSV del foglio Italia)")
    parser.add_argument("--anno", help=f"Anno LAU (noti: {', '.join(URLS)}; predefinito {DEFAULT_YEAR})")
    parser.add_argument("--url", help="Link diverso al file Eurostat, se la pagina lo ha cambiato")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/urbanizzazione-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, url=args.url, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica il file "
                       f"a mano da {PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, csv.Error) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"LAU {manifest['lau_year']}, copertura {manifest['coverage']}; "
          f"classi: {manifest['class_counts']}")
    if manifest["missing_codes"]:
        print(f"Comuni assenti o non usabili nella fonte (dato mancante): {', '.join(manifest['missing_codes'])}")
    return 0
