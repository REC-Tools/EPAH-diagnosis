"""Mean total income per taxpayer and share of income from pensions, per Comune (MEF IRPEF).

Reader: the expert and the maintainer choosing which indicators to show. The
atlas already shows the share of taxpayers with income up to 15,000 EUR
(`income_vulnerability`, same MEF file). This command adds three continuous
descriptors from the same municipal file:

- `reddito_medio`: total income declared / taxpayers declaring a total income
  ("Reddito complessivo - Ammontare in euro" / "- Frequenza"), the same ratio as
  `mef_income.IncomeVulnerability.mean_total_income_eur`; reading direction lower;
- `quota_reddito_pensione`: income from pensions / total income declared
  ("Reddito da pensione - Ammontare in euro" / "Reddito complessivo - Ammontare in
  euro"); context only (it describes the age structure more than hardship);
- `pensione_media`: income from pensions / taxpayers declaring it ("Reddito da
  pensione - Ammontare in euro" / "- Frequenza"), i.e. EUR a year per pensioner;
  reading direction lower. A few high incomes cannot hide low pensions here.

None of them measures energy poverty. Declared income only: income below the filing
threshold and tax-exempt pensions are not in the file. If a column is not found
the run stops and prints the columns of the file: nothing is guessed. Candidate
preview only: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import io
from pathlib import Path
import re
import zipfile

from . import fonti_output_v0_5 as out
from .download import fetch
from .https_open import urlopen
from .mef_income import _detect_header, _find_exact_column, _to_float_it, _to_int
from .pochi_casi_v0_9 import THRESHOLD

HELP = "reddito medio, quota da pensioni e pensione media per Comune (MEF IRPEF, online)"
PREFIX = "redditi-mef"
TABLE = "redditi_mef_per_comune.csv"
SOURCE = "MEF, Dipartimento delle Finanze, Redditi e principali variabili IRPEF su base comunale"
PAGE = "https://www1.finanze.gov.it/finanze/analisi_stat/public/index.php?opendata=yes"
URL_PATTERN = ("https://www1.finanze.gov.it/finanze/analisi_stat/public/v_4_0_0/contenuti/"
               "Redditi_e_principali_variabili_IRPEF_su_base_comunale_CSV_{year}.zip")
LICENCE = "CC BY 3.0 IT (Open Data Dichiarazioni, MEF): verificare sulla pagina dell'anno scaricato."
DEFAULT_YEAR = "2024"
SMALL_TAXPAYERS = THRESHOLD  # below this a mean or a share moves a lot with a few declarations
# Older than the common rule: the atlas applies 100 (`pochi_casi_v0_9`). Changing it here would
# change the approved table and its fingerprint, and drop these indicators until re-registered.
SMALL_PENSIONERS = 50
MAX_BYTES = 200 * 1024 * 1024
USER_AGENT = "EPAH-diagnosis/0.6"
MEAN_ID, PENSION_ID, AVERAGE_PENSION_ID = "reddito_medio", "quota_reddito_pensione", "pensione_media"
ITEMS = [
    {"id": MEAN_ID, "label": "Reddito complessivo medio per contribuente (MEF)",
     "note": "Reddito complessivo dichiarato diviso per i contribuenti che lo dichiarano. Non misura la povertà "
             "energetica; nei Comuni piccoli pochi redditi alti spostano la media."},
    {"id": PENSION_ID, "label": "Quota del reddito complessivo da pensioni (MEF)",
     "note": "Reddito da pensione sul reddito complessivo dichiarato. Descrive soprattutto la struttura per età "
             "(si sovrappone alla quota 65+): non misura la povertà energetica."},
    {"id": AVERAGE_PENSION_ID, "label": "Reddito medio da pensione (MEF)",
     "note": "Reddito da pensione dichiarato diviso per i contribuenti che lo dichiarano, euro lordi all'anno. Non "
             "misura la povertà energetica; le pensioni esenti non compaiono."},
]
CODE_COLUMNS = ("Codice Istat Comune", "Codice comune", "Codice Istat")
NAME_COLUMNS = ("Denominazione Comune", "Comune")
TAXPAYERS_COLUMNS = ("Numero contribuenti",)
TOTAL_FREQUENCY = ("Reddito complessivo - Frequenza",)
TOTAL_AMOUNT = ("Reddito complessivo - Ammontare in euro", "Reddito complessivo - Ammontare")
PENSION_FREQUENCY = ("Reddito da pensione - Frequenza",)
PENSION_AMOUNT = ("Reddito da pensione - Ammontare in euro", "Reddito da pensione - Ammontare")


def _thousands(number: float) -> str:
    return f"{round(number):,}".replace(",", ".")


def _code(value) -> str | None:
    text = str(value or "").strip()
    return text.zfill(6) if re.fullmatch(r"\d{1,6}", text) else None


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("file MEF non decodificabile come UTF-8 né Latin-1")


def csv_text(data: bytes, name: str) -> str:
    """CSV text from the MEF ZIP (the largest CSV inside, as `mef_income.download_mef`) or a plain CSV."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        return _decode(data)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if not names:
            raise ValueError(f"nessun file CSV dentro '{name}'")
        names.sort(key=lambda n: archive.getinfo(n).file_size, reverse=True)
        return _decode(archive.read(names[0]))


def _column(fields: list[str], candidates: tuple[str, ...]) -> str:
    try:
        return _find_exact_column(fields, candidates)
    except ValueError:
        shown = ", ".join(f for f in fields if f)
        raise ValueError(f"colonna MEF non trovata: attesa una tra {list(candidates)}. "
                         f"Colonne del file: {shown}") from None


def read_rows(text: str) -> tuple[dict[str, dict], dict]:
    """{code: {"nome", "contribuenti", "rc_freq", "rc_ammontare", "pensione", "pensionati"}} and the columns used."""
    table, delimiter = _detect_header(text)
    rows = list(csv.DictReader(io.StringIO(table), delimiter=delimiter))
    if not rows:
        raise ValueError("tabella MEF vuota")
    fields = [f for f in rows[0].keys() if f is not None]
    columns = {"codice": _column(fields, CODE_COLUMNS), "comune": _column(fields, NAME_COLUMNS),
               "contribuenti": _column(fields, TAXPAYERS_COLUMNS), "rc_freq": _column(fields, TOTAL_FREQUENCY),
               "rc_ammontare": _column(fields, TOTAL_AMOUNT), "pensione": _column(fields, PENSION_AMOUNT),
               "pensionati": _column(fields, PENSION_FREQUENCY)}
    found: dict[str, dict] = {}
    for row in rows:
        code = _code(row.get(columns["codice"]))
        if code is None:
            continue
        if code in found:
            raise ValueError(f"il Comune {code} compare due volte nel file MEF: controllare")
        found[code] = {
            "nome": (row.get(columns["comune"]) or "").strip(),
            "contribuenti": _to_int(row.get(columns["contribuenti"])),
            "rc_freq": _to_int(row.get(columns["rc_freq"])) if (row.get(columns["rc_freq"]) or "").strip() else None,
            "rc_ammontare": _to_float_it(row.get(columns["rc_ammontare"])),
            "pensione": _to_float_it(row.get(columns["pensione"])),
            "pensionati": _to_int(row.get(columns["pensionati"])) if (row.get(columns["pensionati"]) or "").strip() else None,
        }
    return found, columns


def preview_values(found: dict[str, dict], municipalities: dict[str, str], year: str):
    """Display cells and machine columns. An empty or unusable cell is a missing value, never zero."""
    values, extra = {}, {}
    for code in sorted(municipalities):
        entry = found.get(code)
        if entry is None:
            continue
        cells, columns = {}, {"contribuenti": str(entry["contribuenti"]), "nome_fonte": entry["nome"]}
        small = 0 < entry["contribuenti"] < SMALL_TAXPAYERS
        caution = f"meno di {SMALL_TAXPAYERS} contribuenti: valore instabile" if small else ""
        freq, amount = entry["rc_freq"], entry["rc_ammontare"]
        if freq and amount is not None and amount > 0:
            mean = amount / freq
            cells[MEAN_ID] = out.item(value=f"{_thousands(mean)} €",
                                      detail=f"{_thousands(amount)} € su {_thousands(freq)} contribuenti",
                                      year=year, note=caution, flag=small)
            columns.update(reddito_medio_euro=f"{mean:.2f}", reddito_complessivo_frequenza=str(freq),
                           reddito_complessivo_ammontare_euro=f"{amount:.2f}")
            pension = entry["pensione"]
            if pension is not None and 0 <= pension <= amount:
                share = pension / amount * 100
                cells[PENSION_ID] = out.item(value=f"{share:.1f} %".replace(".", ","),
                                             detail=f"{_thousands(pension)} € su {_thousands(amount)} €",
                                             year=year, note=caution, flag=small)
                columns.update(pensione_ammontare_euro=f"{pension:.2f}")
        pension, pensioners = entry["pensione"], entry["pensionati"]
        if pensioners and pension is not None and pension > 0:
            few = pensioners < SMALL_PENSIONERS
            cells[AVERAGE_PENSION_ID] = out.item(
                value=f"{_thousands(pension / pensioners)} €",
                detail=f"{_thousands(pension)} € su {_thousands(pensioners)} contribuenti con reddito da pensione",
                year=year, note=f"meno di {SMALL_PENSIONERS} pensionati: valore instabile" if few else "", flag=few)
            columns.update(pensione_media_euro=f"{pension / pensioners:.2f}", pensione_frequenza=str(pensioners))
        if cells:
            values[code] = cells
            extra[code] = columns
    return values, extra


def download(url: str, *, timeout: int = 180, opener=urlopen, max_bytes: int = MAX_BYTES) -> bytes:
    return fetch(url, source="MEF", headers={"User-Agent": USER_AGENT, "Accept": "application/zip,application/octet-stream,*/*"},
                 max_bytes=max_bytes, timeout=timeout, opener=opener)


def year_from_name(name: str) -> str | None:
    match = re.search(r"(20\d\d)(?!.*20\d\d)", name)
    return match.group(1) if match else None


def run(out_dir: Path, *, file: Path | None = None, year: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    url = None
    if file is not None:
        data, raw_name, origin = file.read_bytes(), file.name, "file_locale"
        year = year or year_from_name(file.name)
        if not year:
            raise ValueError(f"anno d'imposta non riconoscibile dal nome '{file.name}': indicarlo con --anno")
    else:
        year = year or DEFAULT_YEAR
        url = URL_PATTERN.format(year=year)
        print(f"Scaricamento MEF IRPEF comunale, anno d'imposta {year}: {url}", flush=True)
        data, origin = download(url, timeout=timeout, opener=opener), "download_mef"
        raw_name = Path(url).name
    found, columns = read_rows(csv_text(data, raw_name))
    values, extra = preview_values(found, municipalities, year)
    missing = {iid: sorted(c for c in municipalities if iid not in values.get(c, {})) 
               for iid in (MEAN_ID, PENSION_ID, AVERAGE_PENSION_ID)}
    manifest = {
        "origin": origin, "source_url": url, "source_page": PAGE, "source_file": raw_name,
        "tax_year": year, "licence": LICENCE,
        "definitions": {MEAN_ID: "Reddito complessivo - Ammontare in euro / Reddito complessivo - Frequenza",
                        PENSION_ID: "Reddito da pensione - Ammontare in euro / Reddito complessivo - Ammontare in euro",
                        AVERAGE_PENSION_ID: "Reddito da pensione - Ammontare in euro / Reddito da pensione - Frequenza"},
        "not_measured": "povertà energetica; redditi sotto la soglia di dichiarazione e pensioni esenti",
        "overlaps": {MEAN_ID: "income_vulnerability (stesso file MEF)", PENSION_ID: "population_65_plus"},
        "small_taxpayers_threshold": SMALL_TAXPAYERS, "small_pensioners_threshold": SMALL_PENSIONERS, "reading": {"columns": columns},
        "missing_codes": missing,
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, anno d'imposta {year}",
                             year=year, items=ITEMS, values=values, municipalities=municipalities,
                             extra_columns=extra, manifest=manifest, raw_files={raw_name: data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti redditi-mef", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="ZIP o CSV MEF già scaricato (offline)")
    parser.add_argument("--anno", help=f"Anno d'imposta (predefinito {DEFAULT_YEAR}; dal nome del file se c'è)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/redditi-mef-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, year=args.anno, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova, oppure scarica lo ZIP "
                       f"a mano da {PAGE} e usa --file\n")
    except (ValueError, OSError, RuntimeError, csv.Error, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"MEF anno d'imposta {manifest['tax_year']}, copertura {manifest['coverage']}")
    for iid, codes in manifest["missing_codes"].items():
        if codes:
            print(f"{iid}: dato mancante per {', '.join(codes)}")
    return 0
