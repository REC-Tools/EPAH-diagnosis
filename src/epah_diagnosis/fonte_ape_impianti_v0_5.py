"""Residential energy certificates without a heating system, or with solar systems, per Comune.

Reader: the expert and the maintainer choosing which indicators to show. The regional
certificate register (SIPEE) has one row for each system described in a certificate.
When a home has no heating, the certificate still needs one to compute the energy class:
the certifier writes that the system is simulated because absent. Those certificates
point to homes without a fixed heating system. It is a clue about the building, not a
measure of energy poverty: many are second or empty homes, and a stove may not appear.

Source: Regione Piemonte, "Sicee_v_datigen_impianti_v2" (CC BY 4.0). Only residential,
active and unexpired certificates count. The Comune comes from the cadastral code, not
from the name, which is wrong in a few certificates. Addresses and parcels are never
requested. In the atlas by maintainer decision of 2026-12-29 (reading direction "higher"
for homes without heating, context for solar): no ranking, no score.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import http.client
import json
from pathlib import Path
import re
from urllib.parse import quote, urlencode

from . import fonti_output_v0_5 as out
from .download import fetch
from .https_open import urlopen
from .open_energy_sources import _ape_date, _integer, _json
from .pochi_casi_v0_9 import THRESHOLD

HELP = "certificati energetici di case senza impianto di riscaldamento o con solare (Regione Piemonte, online)"
PREFIX = "ape-impianti"
TABLE = "ape_impianti_per_comune.csv"
SOURCE = "Regione Piemonte, certificati energetici (SIPEE), dati degli impianti"
DATASET = "Sicee_v_datigen_impianti_v2_8399"
ENDPOINT = f"https://api.smartdatanet.it/api/{DATASET}/DataEntities"
RAW_NAME = "righe_impianti.json"
SCHEMA = "0.5-ape-impianti-1"
FIELDS = ("internalId", "id_certificato", "codice_comune_catastale", "flg_residenziale", "flg_attivo",
          "data_scadenza", "combustibile", "serv_ener", "tipo_impianto")
SHARED = FIELDS[2:6]  # the same in every row of a certificate
CADASTRAL = {  # cadastral code -> ISTAT code
    "A221": "001007", "B003": "001029", "B510": "001288", "B605": "001052", "C133": "001066", "C241": "001067",
    "C505": "001073", "C629": "001079", "C711": "001084", "C867": "001091", "D208": "001098", "D725": "001107",
    "D781": "001108", "E301": "001121", "E566": "001133", "E635": "001134", "F906": "001165", "G477": "001187",
    "G826": "001199", "G988": "001206", "G997": "001207", "H270": "001212", "H338": "001216", "H539": "001224",
    "H804": "001238", "I886": "001267", "L644": "001287",
}
PAGE_SIZE, MAX_PAGES, MAX_BYTES = 1000, 100, 50 * 1024 * 1024
WINTER_HEATING = "<sezioneClimaInver>"
ABSENT = re.compile(r"\bassente\b", re.IGNORECASE)  # "Impianto simulato in quanto assente"
SOLAR = re.compile(r"fotovolt|solare\s+(?:foto|termic)", re.IGNORECASE)
NO_HEATING, WITH_SOLAR = "ape_senza_riscaldamento", "ape_solare"
CERTIFICATES = ("Riguarda i certificati energetici residenziali validi, non tutte le case: il certificato serve "
                "soprattutto per vendere o affittare. ")
NOTE_NO_HEATING = (
    CERTIFICATES + "Il certificatore ha dichiarato che l'impianto di riscaldamento manca. Può trattarsi di seconde "
    "case o case vuote, e una stufa può non risultare: non misura la povertà energetica.")
NOTE_SOLAR = (
    CERTIFICATES + "Conta quelli con pannelli fotovoltaici o solare termico. Non dice quanta energia producono "
    "né chi ne beneficia: non misura la povertà energetica.")
ITEMS = [{"id": NO_HEATING, "label": "Case certificate senza impianto di riscaldamento", "note": NOTE_NO_HEATING},
         {"id": WITH_SOLAR, "label": "Case certificate con fotovoltaico o solare termico", "note": NOTE_SOLAR}]


def page_url(code: str, skip: int) -> str:
    query = {"$select": ",".join(FIELDS), "$filter": f"codice_comune_catastale eq '{code}'",
             "$orderby": "internalId asc", "$top": PAGE_SIZE, "$skip": skip, "$inlinecount": "allpages",
             "$format": "json"}
    return ENDPOINT + "?" + urlencode(query, quote_via=quote)


def download(code: str, *, timeout: int = 180, opener=urlopen) -> list[dict]:
    """Every row of one Comune; stops if pages are missing or change while reading.

    One Comune at a time: the service times out when the 27 are asked together.
    """
    rows, total = [], None
    for page in range(MAX_PAGES):
        data = fetch(page_url(code, page * PAGE_SIZE), source="Regione Piemonte", timeout=timeout, opener=opener,
                     max_bytes=MAX_BYTES, headers={"User-Agent": "EPAH-diagnosis/0.7", "Accept": "application/json"})
        body = _json(data).get("d")
        if not isinstance(body, dict) or not isinstance(body.get("results"), list):
            raise ValueError("la risposta della Regione non ha la forma attesa")
        count = _integer(body.get("__count"), "__count")
        if total not in (None, count):
            raise ValueError("i dati sono cambiati durante lo scarico: rilanciare il comando")
        total = count
        if len(body["results"]) != min(PAGE_SIZE, total - len(rows)):
            raise ValueError("una pagina della Regione è incompleta: rilanciare il comando")
        for row in body["results"]:
            if not isinstance(row, dict) or not set(FIELDS) <= set(row):
                raise ValueError("mancano campi nella risposta della Regione: la fonte è cambiata")
            rows.append({name: row[name] for name in FIELDS})
        if len(rows) == total:
            return rows
    raise ValueError("troppe righe: controllare la fonte")


def certificates(rows: list[dict], as_of: date) -> tuple[dict[str, list[dict]], Counter]:
    """{ISTAT code: [{"no_heating", "solar"}]} of the valid residential certificates, and why others are left out."""
    grouped, seen = defaultdict(list), set()
    for row in rows:
        if not isinstance(row, dict) or not set(FIELDS) <= set(row):
            raise ValueError("mancano campi nel file: non è quello salvato dal comando")
        if row["internalId"] in seen:
            raise ValueError("righe ripetute nella fonte: rilanciare il comando")
        seen.add(row["internalId"])
        grouped[row["id_certificato"]].append(row)
    found, left_out = defaultdict(list), Counter()
    for certificate, systems in grouped.items():
        first = systems[0]
        expiry, town = _ape_date(first["data_scadenza"]), CADASTRAL.get(first["codice_comune_catastale"])
        winter = [row for row in systems if row["serv_ener"] == WINTER_HEATING]
        if not certificate or town is None or expiry is None or any(
                row[name] != first[name] for row in systems for name in SHARED):
            left_out["dati_incoerenti"] += 1
        elif first["flg_residenziale"] != "S":
            left_out["non_residenziali"] += 1
        elif str(first["flg_attivo"]) != "1":
            left_out["non_attivi"] += 1
        elif expiry < as_of:
            left_out["scaduti"] += 1
        elif not winter:
            left_out["senza_riga_riscaldamento"] += 1  # unknown, not "no heating"
        else:
            found[town].append({
                "no_heating": all(ABSENT.search(row["tipo_impianto"] or "") for row in winter),
                "solar": any(SOLAR.search(row[name] or "") for row in systems
                             for name in ("combustibile", "tipo_impianto"))})
    return found, left_out


def preview_values(found: dict[str, list[dict]], municipalities: dict[str, str], as_of: date):
    values, extra = {}, {}
    for code in sorted(set(found) & set(municipalities)):
        total, small = len(found[code]), len(found[code]) < THRESHOLD
        note = f"meno di {THRESHOLD} certificati: la quota cambia molto con pochi casi" if small else ""
        values[code], extra[code] = {}, {"ape_residenziali_validi": str(total), "denominatore_piccolo": str(small)}
        for item_id, key in ((NO_HEATING, "no_heating"), (WITH_SOLAR, "solar")):
            cases = sum(entry[key] for entry in found[code])
            values[code][item_id] = out.item(
                value=f"{cases / total * 100:.1f} %".replace(".", ","),
                detail=f"{cases} su {total} certificati residenziali validi", year=str(as_of.year), flag=small, note=note)
            extra[code][f"{item_id}_n"] = str(cases)
    return values, extra


def run(out_dir: Path, *, file: Path | None = None, as_of: date | None = None,
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 180) -> dict:
    municipalities = municipalities or out.registry()
    if file is not None:
        saved = _json(file.read_bytes())
        if saved.get("schema_version") != SCHEMA or not isinstance(saved.get("righe"), list):
            raise ValueError(f"il file non è un {RAW_NAME} salvato da questo comando")
        rows, origin = saved["righe"], "file_locale"
        as_of = date.fromisoformat(saved["data"])  # same date, same result
    else:
        as_of = as_of or date.today()
        rows, origin = [], "api_regione_piemonte"
        print("Richiesta alla Regione, un Comune alla volta: può richiedere qualche minuto", flush=True)
        for cadastral, istat in CADASTRAL.items():
            if istat in municipalities:
                rows += download(cadastral, timeout=timeout, opener=opener)
                print(f"{municipalities[istat]}: righe lette in tutto {len(rows)}", flush=True)
    found, left_out = certificates(rows, as_of)
    if not found:
        raise ValueError("nessun certificato residenziale valido: la fonte è cambiata")
    if not any(entry["no_heating"] for entries in found.values() for entry in entries):
        raise ValueError("nessun impianto dichiarato assente: la fonte ha cambiato le sue descrizioni")
    values, extra = preview_values(found, municipalities, as_of)
    raw = json.dumps({"schema_version": SCHEMA, "data": as_of.isoformat(), "righe": rows},
                     ensure_ascii=False, indent=0).encode("utf-8")
    year = str(as_of.year)
    manifest = {
        "schema_version": SCHEMA, "origin": origin, "source_url": ENDPOINT, "source_dataset": DATASET,
        "reference_date": as_of.isoformat(), "reference_year": year, "licence": "CC BY 4.0, Regione Piemonte",
        "definition": {
            NO_HEATING: ("certificati in cui ogni impianto di riscaldamento invernale è dichiarato simulato perché "
                         "assente / certificati residenziali validi × 100"),
            WITH_SOLAR: ("certificati con almeno un impianto fotovoltaico o solare termico / certificati "
                         "residenziali validi × 100")},
        "validity_rule": "residenziale (flag S), attivo, non scaduto alla data di riferimento",
        "municipality_rule": "codice catastale del Comune, non il nome",
        "data_nature": "misura (conteggio dei certificati registrati)", "territorial_detail": "Comune",
        "not_measured": "povertà energetica, case senza certificato, uso della casa, stufe non dichiarate",
        "source_rows": len(rows), "certificates_left_out": dict(sorted(left_out.items())),
        "small_denominator_threshold": THRESHOLD, "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {as_of:%d/%m/%Y}", year=year,
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={RAW_NAME: raw})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti ape-impianti", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help=f"{RAW_NAME} salvato da un'esecuzione precedente (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/ape-impianti-<data>")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, timeout=args.timeout)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova tra qualche minuto\n")
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Certificati validi al {manifest['reference_date']}, copertura {manifest['coverage']}")
    if manifest["missing_codes"]:
        print(f"Dato mancante: {', '.join(manifest['missing_codes'])}")
    return 0
