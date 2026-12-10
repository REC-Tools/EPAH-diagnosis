"""Summer and winter death counts for the area of the 27 Comuni, from ISTAT daily deaths.

Reader: the expert and Enercade, before deciding how (and whether) to compute
the EPAH 2026 excess-mortality indicators V05-01 (summer) and V05-10 (winter).
The EPAH report uses EUROMOMO weekly z-scores at country level, and
docs/v0_5_methodology.md records an open doubt on the definition (x/mu in
equation 1, p.17). This command therefore computes NO excess, NO z-score and NO
ratio to a baseline: it only adds up deaths of residents, as published by ISTAT
("decessi giornalieri per comune di residenza", provisional), over the whole
area of the 27 Comuni, per year and season:

- summer of year Y: 1 June - 31 August of Y;
- winter of year Y: 1 December of Y-1 - end of February of Y.

Totals for all ages and for 75 years and over (CL_ETA classes 16-21, if the
classes are the ISTAT five-year codes 0-21). No table per Comune is written:
a few deaths per Comune are unstable and potentially identifying. The output
has no "preview" block, so the Dashboard per Comune does not show it.

A season is filled only when the file covers all its days, every one of the 27
Comuni appears in the file and no cell of the area is "n.d.": otherwise the
value stays empty with a note (missing is never zero). Rows absent from the
file are read as zero deaths for that Comune, age class and day, as in the
sparse ISTAT layout (to be confirmed with the tracciato record in the ZIP).
"""
from __future__ import annotations

import argparse
import calendar
import csv
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
from pathlib import Path
import re
import zipfile
from urllib.request import Request, urlopen

from .directory_publication import staged_directory
from .fonti_output_v0_5 import STATUS, default_out_dir, registry

HELP = "decessi estate/inverno, somma dei 27 Comuni, ISTAT (online o --file)"
PREFIX = "decessi-stagionali"
TABLE = "decessi_stagionali_area.csv"
SCHEMA_VERSION = "0.5-decessi-stagionali-area-1"
PAGE_URL = "https://www.istat.it/it/archivio/240401"
# Changes at every quarterly update: check the page above and pass --url if needed.
DEFAULT_URL = ("https://www.istat.it/storage/dati_mortalita/settembre-2026/"
               "decessi-comunali-giornalieri-provvisori-4.zip")
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_CSV_BYTES = 8 * 1024 * 1024 * 1024
CHUNK = 1024 * 1024

CODE_ALIASES = ("COD_PROVCOM", "PROCOM", "PRO_COM", "COD_COMUNE")
AGE_ALIASES = ("CL_ETA", "CLASSE_ETA")
DAY_ALIASES = ("GE", "GG_MM", "MESE_GIORNO")
TOTAL_COLUMN = re.compile(r"^T_?(\d{2}|\d{4})$")
MISSING_TOKENS = {"", "n.d.", "nd", "n.d", "na", "9999"}
# ISTAT five-year codes: 0 = 0 years, 1 = 1-4, 2 = 5-9, ..., 16 = 75-79, ..., 21 = 100+.
AGE_CODES = set(range(22))
AGE_75_PLUS = set(range(16, 22))
SMALL = 10

EPAH_LINK = ("Descrive i conteggi da cui un eccesso di mortalità estivo (V05-01) o invernale (V05-10) "
             "potrebbe essere calcolato; non è l'indicatore EPAH 2026, che usa z-score settimanali "
             "EUROMOMO a livello nazionale, né un eccesso, né una quota attribuibile alla povertà energetica.")


class Blocked(ValueError):
    """Source layout not recognised: the message lists what was found."""


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path, opener=urlopen, timeout: int = 600) -> None:
    request = Request(url, headers={"User-Agent": "EPAH-diagnosis/0.5"})
    size = 0
    with opener(request, timeout=timeout) as response, target.open("wb") as stream:
        while chunk := response.read(CHUNK):
            size += len(chunk)
            if size > MAX_DOWNLOAD_BYTES:
                raise ValueError("File ISTAT oltre il limite di 2 GB: controllare l'indirizzo")
            stream.write(chunk)
    if not zipfile.is_zipfile(target):
        raise ValueError("Il file scaricato non è uno ZIP: controllare l'indirizzo sulla pagina ISTAT "
                         f"{PAGE_URL} (cambia a ogni aggiornamento trimestrale) e usare --url o --file")


def _open_csv(path: Path):
    """(binary stream, member name) of the daily CSV, from a ZIP or a plain CSV file."""
    if not zipfile.is_zipfile(path):
        return path.open("rb"), path.name
    archive = zipfile.ZipFile(path)
    members = [m for m in archive.infolist() if m.filename.lower().endswith(".csv") and not m.is_dir()]
    daily = [m for m in members if "giornalier" in Path(m.filename).name.lower()]
    chosen = daily if len(daily) == 1 else members if len(members) == 1 else []
    if not chosen:
        names = ", ".join(m.filename for m in archive.infolist()) or "nessuno"
        archive.close()
        raise Blocked(f"nel ZIP non trovo un solo CSV dei decessi giornalieri; file presenti: {names}")
    if chosen[0].file_size > MAX_CSV_BYTES:
        archive.close()
        raise ValueError("CSV nel ZIP oltre il limite previsto")
    return archive.open(chosen[0]), chosen[0].filename


def _pick(header: list[str], aliases: tuple[str, ...]) -> str | None:
    upper = {name.strip().upper(): name for name in header}
    return next((upper[a] for a in aliases if a in upper), None)


def _year(token: str) -> int:
    value = int(token)
    return value if value > 999 else 2000 + value


def _number(text: str) -> int | None:
    text = (text or "").strip()
    if text.lower() in MISSING_TOKENS:
        return None
    try:
        return int(float(text.replace(",", ".")))
    except ValueError:
        return None


def _month_day(text: str) -> tuple[int, int] | None:
    digits = (text or "").strip().split(".")[0]
    if not digits.isdigit() or len(digits) > 4:
        return None
    digits = digits.zfill(4)
    month, day = int(digits[:2]), int(digits[2:])
    return (month, day) if 1 <= month <= 12 and 1 <= day <= 31 else None


def read_source(path: Path, municipalities: dict[str, str]) -> dict:
    """Stream the national file once and keep only area sums by (year, month).

    Returns per (year, month): total, 75+, missing cells, plus the last day with
    deaths nationwide for each year (to detect the partial year) and the Comuni
    of the area present in the file.
    """
    raw, member = _open_csv(path)
    with raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        first = text.readline()
        delimiter = ";" if first.count(";") > first.count(",") else ","
        header = next(csv.reader([first], delimiter=delimiter))
        code_col, age_col, day_col = (_pick(header, a) for a in (CODE_ALIASES, AGE_ALIASES, DAY_ALIASES))
        years = {name: _year(match.group(1)) for name in header if (match := TOTAL_COLUMN.match(name.strip().upper()))}
        if not code_col or not day_col or not years:
            raise Blocked("tracciato non riconosciuto: servono il codice del Comune "
                          f"({'/'.join(CODE_ALIASES)}), il giorno ({'/'.join(DAY_ALIASES)}) e le colonne "
                          f"dei totali T_aa; colonne trovate: {', '.join(header)}")
        reader = csv.DictReader(text, fieldnames=header, delimiter=delimiter)
        area: dict[tuple[int, int], dict] = {}
        last_day: dict[int, tuple[int, int]] = {}
        present: set[str] = set()
        ages_seen: set[str] = set()
        feb29: dict[int, int] = {}
        bad_days = rows = 0
        for row in reader:
            rows += 1
            when = _month_day(row.get(day_col, ""))
            if when is None:
                bad_days += 1
                continue
            code = (row.get(code_col) or "").strip().split(".")[0].zfill(6)
            in_area = code in municipalities
            age = (row.get(age_col) or "").strip() if age_col else ""
            if in_area:
                present.add(code)
                ages_seen.add(age)
            for column, year in years.items():
                value = _number(row.get(column, ""))
                if value and when > last_day.get(year, (0, 0)):
                    last_day[year] = when
                if not in_area:
                    continue
                cell = area.setdefault((year, when[0]), {"totale": 0, "eta_75": 0, "mancanti": 0})
                if value is None:
                    cell["mancanti"] += 1
                    continue
                cell["totale"] += value
                if age.isdigit() and int(age) in AGE_75_PLUS:
                    cell["eta_75"] += value
                if when == (2, 29) and not calendar.isleap(year) and value:
                    feb29[year] = feb29.get(year, 0) + value
    age_ok = bool(age_col) and bool(ages_seen) and all(a.isdigit() and int(a) in AGE_CODES for a in ages_seen)
    return {"member": member, "delimiter": delimiter, "columns": header, "rows": rows,
            "year_columns": {name: years[name] for name in sorted(years, key=years.get)},
            "area": area, "last_day": last_day, "present": present, "age_75_available": age_ok,
            "age_classes_seen": sorted(ages_seen, key=lambda a: (not a.isdigit(), int(a) if a.isdigit() else 0, a)),
            "bad_day_rows": bad_days, "feb29_non_leap": feb29}


def _season(source: dict, months: list[tuple[int, int]], label: str) -> tuple[str, str, list[str]]:
    """(total, 75+, notes) for the (year, month) list; empty values when incomplete."""
    years = set(source["year_columns"].values())
    notes = []
    for year, month in months:
        end = (month, calendar.monthrange(year, month)[1])
        if year not in years:
            notes.append(f"{label}: l'anno {year} non è nel file")
        elif source["last_day"].get(year, (0, 0)) < end:
            notes.append(f"{label}: il file non copre tutto {month:02d}/{year}")
    if notes:
        return "", "", notes
    cells = [source["area"].get(key, {"totale": 0, "eta_75": 0, "mancanti": 0})
             for key in months]
    if any(c["mancanti"] for c in cells):
        return "", "", [f"{label}: {sum(c['mancanti'] for c in cells)} celle n.d. nell'area"]
    total = sum(c["totale"] for c in cells)
    over_75 = str(sum(c["eta_75"] for c in cells)) if source["age_75_available"] else ""
    if total < SMALL:
        notes.append(f"{label}: meno di {SMALL} decessi, valore molto instabile")
    return str(total), over_75, notes


def area_table(source: dict, municipalities: dict[str, str], provisional_from: int) -> list[dict]:
    complete_area = len(source["present"]) == len(municipalities)
    rows = []
    for year in sorted(set(source["year_columns"].values())):
        last = source["last_day"].get(year)
        partial = last is None or last < (12, 31)
        summer = [(year, 6), (year, 7), (year, 8)]
        winter = [(year - 1, 12), (year, 1), (year, 2)]
        notes = []
        if complete_area:
            s_tot, s_75, s_notes = _season(source, summer, "estate")
            w_tot, w_75, w_notes = _season(source, winter, "inverno")
            notes += s_notes + w_notes
        else:
            s_tot = s_75 = w_tot = w_75 = ""
            notes.append(f"solo {len(source['present'])}/{len(municipalities)} Comuni nel file: "
                         "la somma non sarebbe l'area")
        if not source["age_75_available"]:
            notes.append("classi d'età non riconosciute: 75+ non calcolato")
        if source["feb29_non_leap"].get(year):
            notes.append(f"{source['feb29_non_leap'][year]} decessi con data 29/02 in anno non bisestile "
                         "(contati in febbraio)")
        feb_end = 29 if calendar.isleap(year) else 28
        rows.append({
            "anno": year,
            "estate_periodo": f"{year}-06-01/{year}-08-31",
            "estate_decessi_totale": s_tot, "estate_decessi_75_e_oltre": s_75,
            "inverno_periodo": f"{year - 1}-12-01/{year}-02-{feb_end}",
            "inverno_decessi_totale": w_tot, "inverno_decessi_75_e_oltre": w_75,
            "comuni_nel_file": f"{len(source['present'])}/{len(municipalities)}",
            "dato_provvisorio": "sì" if year >= provisional_from else "sì, con lievi differenze possibili",
            "anno_parziale": "sì" if partial else "no",
            "ultimo_giorno_nel_file": f"{year}-{last[0]:02d}-{last[1]:02d}" if last else "",
            "nota": "; ".join(notes), "stato": STATUS})
    return rows


def build(out_dir: Path, *, file: Path | None = None, url: str = DEFAULT_URL,
          municipalities: dict[str, str] | None = None, provisional_from: int | None = None,
          opener=urlopen, timeout: int = 600, now: datetime | None = None) -> dict:
    """Write the folder in a hidden stage; ``out_dir`` appears only when complete."""
    municipalities = municipalities if municipalities is not None else registry()
    with staged_directory(out_dir) as stage:
        if file is None:
            (stage / "raw").mkdir()
            name = Path(url.split("?")[0]).name or "decessi.zip"
            raw = stage / "raw" / name
            print(f"Download ISTAT decessi giornalieri: {url}", flush=True)
            download(url, raw, opener, timeout)
            origin = {"origine": "download", "url": url, "file": f"raw/{name}"}
        else:
            raw = file
            origin = {"origine": "file_locale", "file": file.name}
        source = read_source(raw, municipalities)
        years = sorted(set(source["year_columns"].values()))
        first_provisional = provisional_from if provisional_from is not None else years[-1] - 1
        table = area_table(source, municipalities, first_provisional)
        target = stage / TABLE
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
        last_year = years[-1]
        last = source["last_day"].get(last_year)
        absent = sorted(set(municipalities) - source["present"])
        manifest = {
            "schema_version": SCHEMA_VERSION, "status": STATUS,
            "publication_allowed": False, "scientific_approval": False, "no_ranking": True,
            "canonical_data_modified": False, "excess_computed": False,
            "epah_indicators": "V05-01 e V05-10 (rapporto EPAH 2026, §4.1 e §3.1): " + EPAH_LINK,
            "territorial_level": "area dei 27 Comuni sommati; nessun valore per Comune",
            "source": {"ente": "ISTAT", "dataset": "Decessi giornalieri per comune di residenza (dati provvisori)",
                       "pagina": PAGE_URL, **origin, "csv": source["member"],
                       "dimensione_byte": raw.stat().st_size, "sha256": _sha_file(raw),
                       "separatore": source["delimiter"], "righe_lette": source["rows"],
                       "colonne": source["columns"]},
            "years_in_file": years, "year_columns": source["year_columns"],
            "partial_year": {"anno": last_year,
                             "ultimo_giorno": f"{last_year}-{last[0]:02d}-{last[1]:02d}" if last else None,
                             "parziale": last is None or last < (12, 31)},
            "provisional_rule": (f"anni dal {first_provisional}: provvisori; anni precedenti: possibili lievi "
                                 "differenze dai bilanci definitivi (pagina ISTAT, aggiornamento 16/11/2026)"),
            "seasons": {"estate": "1 giugno - 31 agosto dell'anno",
                        "inverno": "1 dicembre dell'anno precedente - fine febbraio dell'anno"},
            "comuni_presenti": f"{len(source['present'])}/{len(municipalities)}",
            "comuni_assenti": [{"codice_istat": code, "comune": municipalities[code]} for code in absent],
            "age_75_available": source["age_75_available"],
            "age_75_definition": "CL_ETA da 16 (75-79) a 21 (100+), codici quinquennali ISTAT da verificare",
            "age_classes_seen": source["age_classes_seen"],
            "rows_with_unreadable_day": source["bad_day_rows"],
            "feb29_non_leap_deaths": {str(k): v for k, v in sorted(source["feb29_non_leap"].items())},
            "absent_rows_mean_zero": "Una combinazione Comune/età/giorno assente nel file vale zero decessi "
                                     "(formato sparso ISTAT, da verificare); un Comune assente è dato mancante.",
            "created_at_utc": (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
                              .isoformat(timespec="seconds"),
            f"{Path(TABLE).stem}_sha256": _sha_file(target),
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti decessi-stagionali", description="Decessi in estate e in inverno, somma dei 27 Comuni (ISTAT, dati provvisori). Solo conteggi: nessun eccesso, nessuno z-score, nessun valore per Comune.")
    parser.add_argument("--out-dir", type=Path, help=f"Cartella nuova; predefinita work/fonti/{PREFIX}-<data>")
    parser.add_argument("--url", default=DEFAULT_URL,
                        help="Indirizzo dello ZIP ISTAT (cambia a ogni aggiornamento trimestrale)")
    parser.add_argument("--file", type=Path, help="ZIP o CSV ISTAT già scaricato (nessun accesso alla rete)")
    parser.add_argument("--primo-anno-provvisorio", type=int,
                        help="Primo anno ancora provvisorio (predefinito: penultimo anno del file)")
    args = parser.parse_args(argv)
    if args.file is not None and args.url != DEFAULT_URL:
        parser.exit(2, "BLOCKED: usare --url oppure --file, non entrambi\n")
    if args.file is not None and not args.file.is_file():
        parser.exit(2, f"BLOCKED: file non trovato: {args.file.name}\n")
    out_dir = args.out_dir or default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, file=args.file, url=args.url, provisional_from=args.primo_anno_provvisorio)
    except Blocked as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica lo ZIP "
                       f"a mano da {PAGE_URL} e usa --file\n")
    except (ValueError, OSError, csv.Error, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    partial = manifest["partial_year"]
    print(f"Anni {manifest['years_in_file'][0]}-{manifest['years_in_file'][-1]}; "
          f"{partial['anno']} parziale fino al {partial['ultimo_giorno']}" if partial["parziale"]
          else f"Anni {manifest['years_in_file'][0]}-{manifest['years_in_file'][-1]}, ultimo anno completo")
    print(f"Comuni presenti nel file: {manifest['comuni_presenti']}. Solo conteggi dell'area: "
          "nessun eccesso, nessuno z-score, nessun valore per Comune.")
    if not manifest["age_75_available"]:
        print("Classi d'età non riconosciute: colonna 75+ vuota.")
    return 0 if not manifest["comuni_assenti"] else 2
