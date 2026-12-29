"""PM10 from wood heating per family in each Comune, from the regional inventory IREA.

Reader: the expert and the maintainer choosing which indicators to show. Heavy
use of wood is common where the gas network is missing; this shows where it
weighs most. These are modelled emissions, not measured air quality, and
burning wood is not in itself energy poverty.

Source: Arpa Piemonte map service "Aria - Emissioni IREA" (field `p2l`, tonnes
of PM10 a year from wood heating). Families: the ISTAT totals saved by `epah
fonti istat-famiglie`, in the complete year nearest to the emissions. Candidate
preview only: no ranking, no score, no atlas entry until the maintainer records
a decision (`epah decisioni approva pm10-legna`).
"""
from __future__ import annotations

import argparse
import csv
import http.client
import json
import math
from pathlib import Path
from urllib.parse import urlencode

from . import fonti_output_v0_5 as out
from .download import fetch
from .gas_summary_v0_5 import latest_household_run
from .https_open import urlopen

HELP = "PM10 da riscaldamento a legna per famiglia (inventario IREA, Arpa Piemonte, online)"
PREFIX = "pm10-legna"
TABLE = "pm10_legna_per_comune.csv"
SOURCE = "Regione Piemonte e Arpa Piemonte, inventario delle emissioni IREA; famiglie ISTAT"
LAYER_URL = "https://webgis.arpa.piemonte.it/server/rest/services/aria/aria_irea_anni/MapServer/0"
QUERY_URL = f"{LAYER_URL}/query"
LICENCE = "CC BY 4.0, come dichiarato nella scheda su dati.gov.it (Arpa Piemonte)"
FIELD = "p2l"
HOUSEHOLD_RAW = "ISTAT_famiglie_originale.csv"
SMALL_FAMILIES = 100
MAX_BYTES = 20 * 1024 * 1024
ITEM_ID = "pm10_legna_famiglia"
NOTE = ("Emissioni stimate da un inventario, non misure della qualità dell'aria. Solo legna, non tutto il "
        "riscaldamento. Dove ci sono molte seconde case il valore per famiglia residente può risultare più alto. "
        "Usare legna non è di per sé povertà energetica.")
ITEMS = [{"id": ITEM_ID, "label": "PM10 da riscaldamento a legna, per famiglia (IREA)", "note": NOTE}]


def _italian(number: float) -> str:
    return f"{number:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def query_url(codes) -> str:
    listed = ",".join(f"'{code}'" for code in sorted(codes))
    return QUERY_URL + "?" + urlencode({"where": f"istat IN ({listed})", "outFields": f"istat,nome_com,anno,{FIELD}",
                                        "returnGeometry": "false", "f": "json"})


def emissions(data: bytes, codes) -> dict[str, dict[str, float]]:
    """{year: {code: tonnes}}; stops on partial answers, repeated rows and impossible values."""
    payload = json.loads(data)
    if "error" in payload:
        raise ValueError(f"il servizio Arpa ha risposto con un errore: {payload['error'].get('message')}")
    if payload.get("exceededTransferLimit"):
        raise ValueError("risposta Arpa incompleta: superato il limite di righe del servizio")
    found: dict[str, dict[str, float]] = {}
    for feature in payload.get("features") or []:
        row = feature["attributes"]
        if not {"istat", "anno", FIELD} <= set(row):
            raise ValueError(f"campi attesi assenti nella risposta Arpa: {sorted(row)}")
        code, year, value = str(row["istat"]).strip().zfill(6), str(row["anno"]), row[FIELD]
        if code not in codes or value is None:
            continue
        if code in found.setdefault(year, {}):
            raise ValueError(f"il Comune {code} ha più righe per il {year}: controllare la fonte")
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"valore non valido per il Comune {code} nel {year}: {value}")
        found[year][code] = float(value)
    found = {year: values for year, values in found.items() if values}
    if not found:
        raise ValueError("nessuna riga con un valore per i Comuni richiesti")
    return found


def families(folder: Path, year: str) -> tuple[dict[str, int], str]:
    """Total families by Comune in the complete ISTAT year nearest to ``year``."""
    codebook = json.loads((folder / "codebook.json").read_text(encoding="utf-8"))
    nearest = min(codebook["years_complete_27"], key=lambda y: (abs(int(y) - int(year)), y))
    with (folder / HOUSEHOLD_RAW).open(encoding="utf-8-sig", newline="") as stream:
        totals = {row["REF_AREA"].strip(): int(float(row["OBS_VALUE"])) for row in csv.DictReader(stream)
                  if row["TIME_PERIOD"].strip() == nearest and row["OBS_VALUE"].strip()
                  and row[codebook["dimension"]] == codebook["total_code"]}
    return totals, nearest


def preview_values(tonnes: dict[str, float], totals: dict[str, int], year: str, families_year: str):
    values, extra = {}, {}
    for code, amount in sorted(tonnes.items()):
        count = totals.get(code)
        if not count:
            continue
        each = amount * 1000 / count
        small = count < SMALL_FAMILIES
        values[code] = {ITEM_ID: out.item(
            value=f"{_italian(each)} kg per famiglia",
            detail=f"{_italian(amount)} t nel {year} su {count} famiglie ({families_year})", year=year,
            note=f"Meno di {SMALL_FAMILIES} famiglie: valore poco stabile." if small else "", flag=small)}
        extra[code] = {"pm10_legna_tonnellate": str(amount), "famiglie_totali": str(count),
                       "anno_famiglie": families_year, "pm10_legna_kg_per_famiglia": f"{each:.2f}",
                       "denominatore_piccolo": str(small)}
    return values, extra


def run(out_dir: Path, *, file: Path | None = None, households: Path | None = None, year: str | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    households = households or latest_household_run()
    if households is None:
        raise ValueError("mancano le famiglie ISTAT: eseguire prima 'epah fonti istat-famiglie'")
    url = None
    if file is not None:
        data = file.read_bytes()
    else:
        url = query_url(municipalities)
        print(f"Scaricamento Arpa Piemonte, inventario IREA: {LAYER_URL}", flush=True)
        data = fetch(url, source="Arpa Piemonte", headers={"User-Agent": "EPAH-diagnosis/0.6"},
                     max_bytes=MAX_BYTES, timeout=timeout, opener=opener)
    by_year = emissions(data, municipalities)
    year = year or max(by_year)
    if year not in by_year:
        raise ValueError(f"anno {year} assente nella fonte; anni disponibili: {', '.join(sorted(by_year))}")
    totals, families_year = families(households, year)
    values, extra = preview_values(by_year[year], totals, year, families_year)
    manifest = {
        "origin": "file_locale" if file else "servizio_arpa", "source_url": url, "source_page": LAYER_URL,
        "licence": LICENCE, "emissions_year": year, "years_available": sorted(by_year),
        "households_year": families_year, "households_folder": households.name,
        "households_sha256": out.sha256((households / HOUSEHOLD_RAW).read_bytes()),
        "definition": "PM10 da riscaldamento a legna (campo p2l, t/anno) x 1000 / famiglie residenti ISTAT",
        "not_measured": "qualità dell'aria, altri combustibili, povertà energetica",
        "small_families_threshold": SMALL_FAMILIES, "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=year, items=ITEMS,
                             values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={"irea_pm10_legna.json": data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti pm10-legna", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="Risposta JSON del servizio Arpa già scaricata")
    parser.add_argument("--famiglie", type=Path, help="Cartella istat-famiglie (predefinita: la più recente)")
    parser.add_argument("--anno", help="Anno delle emissioni (predefinito: il più recente)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/pm10-legna-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, households=args.famiglie, year=args.anno, timeout=args.timeout)
    except (ValueError, KeyError, OSError, RuntimeError, csv.Error, http.client.HTTPException) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Emissioni {manifest['emissions_year']}, famiglie {manifest['households_year']}, "
          f"copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Comuni senza valore (dato mancante): {', '.join(manifest['missing_codes'])}")
    return 0
