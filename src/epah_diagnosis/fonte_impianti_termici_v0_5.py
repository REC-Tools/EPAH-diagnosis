"""Heating generator groups by fuel and by installation period from the Piemonte CIT open data.

Reader: the expert and Enercade. EPAH Handbook 1 lists, among local
Facilities/Housing indicators, "Number of households with only oil boilers,
wood-burning heaters, conventional gas boilers" and "Ownership of heating and
cooling systems". The Regione Piemonte heating-system register (Catasto
Impianti Termici, CIT) publishes two aggregated CSVs per Comune on dati.gov.it:
generator groups by fuel and by installation period. This command downloads
them (CKAN `package_show` finds the CSV resource) or reads files already
downloaded, and writes a per-Comune preview with three shares and their counts.

Parsing and checks are NOT rewritten here: the command imports, unchanged,
`scripts/prepare_piemonte_cit_wide.py` (the wide schemas the expert observed on
the real files on 2026-10-30, built on `scripts/prepare_piemonte_cit.py`).
Conflicting duplicate rows for one Comune are quarantined, never summed or
picked. The age bins are 5-10 years wide, so the 20-year share is a lower bound
with the compatible range shown next to it.

Cautions: a generator group is not a household nor a dwelling; age does not
prove inefficiency; the CSVs carry no date of their own, so the reference date
comes from the catalogue's declared temporal coverage when present, otherwise
from `--data-riferimento`, flagged as declared by whoever runs the command.
Technical draft only, no ranking, no composite score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import importlib.util
import json
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

from . import fonti_output_v0_5 as out
from . import https_open
from .pochi_casi_v0_6 import THRESHOLD_PLANTS
from .review_workflow_v0_4 import ROOT

HELP = "gruppi termici CIT Piemonte: quota gasolio/GPL, solidi, almeno 20 anni (online)"
PREFIX = "impianti-termici"
TABLE = "impianti_termici_per_comune.csv"
SOURCE_LABEL = "Catasto Impianti Termici Regione Piemonte (dati.gov.it)"
SCRIPTS = ROOT / "scripts"
CKAN_API = "https://www.dati.gov.it/opendata/api/3/action/package_show?id="
DATASETS = {
    "combustibili": "80540d5b-72af-4c45-901b-eb4a4f7ae9cf",
    "installazione": "d34fb6c0-6ae3-4ff6-9915-387d21606807",
}
USER_AGENT = "EPAH-diagnosis/0.5"
TIMEOUT = 120
MAX_BYTES = 50 * 1024 * 1024
DECLARED = "dichiarata da chi esegue"
FROM_SOURCE = "letta dalla fonte (copertura temporale nei metadati del dataset)"

COMMON = ("Conta gruppi termici registrati nel CIT, non famiglie né abitazioni: "
          "una casa può averne più d'uno o nessuno registrato. Livello comunale. ")
ITEMS = [
    {"id": "CIT01", "label": "Gruppi termici a gasolio o GPL",
     "note": "Approssima l'indicatore EPAH 'famiglie con sole caldaie a gasolio, stufe a legna, "
             "caldaie a gas tradizionali' (Handbook EPAH 1) per la parte gasolio/GPL. " + COMMON +
             "Denominatore: tutti i gruppi nelle dieci categorie della fonte, 'altro' compreso."},
    {"id": "CIT02", "label": "Gruppi termici a combustibili solidi",
     "note": "Approssima la parte 'stufe a legna' dello stesso indicatore EPAH: pellet, tronchetti, "
             "cippato, biomassa e carbone. " + COMMON +
             "Non dice se il generatore è l'unico riscaldamento della casa."},
    {"id": "CIT03", "label": "Gruppi termici con almeno 20 anni",
     "note": "Descrive l'età degli impianti (indicatore EPAH 'Ownership of heating and cooling "
             "systems'). " + COMMON + "L'età non prova inefficienza. Le classi di installazione "
             "sono di 5-10 anni: il valore è il minimo certo, l'intervallo è nel dettaglio."},
]
LIMITS = [
    "Un gruppo termico non è una famiglia, un'abitazione né un edificio.",
    "Il registro può essere incompleto o non aggiornato; un gruppo registrato può non essere in uso.",
    ("L'età non prova inefficienza né costo reale; le classi di installazione rendono la soglia "
     "dei 20 anni un intervallo, non un valore esatto."),
    ("La fonte combustibili non ha una colonna per l'elettrico né per 'sconosciuto': i gruppi senza "
     "combustibile indicato non sono contati dalla fonte."),
    "La fonte età non ha una colonna 'anno sconosciuto': i gruppi senza data non compaiono.",
    "I totali dei due file non coincidono necessariamente: perimetri diversi.",
    "Nessuna di queste quote è una misura di povertà energetica.",
]


class Blocked(ValueError):
    """User-facing Italian message: the run cannot go on safely."""


def wide_parser():
    """Import `scripts/prepare_piemonte_cit_wide.py` unchanged (it imports `prepare_piemonte_cit`)."""
    name = "prepare_piemonte_cit_wide"
    if name in sys.modules:
        return sys.modules[name]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _get(url: str, urlopen, *, limit: int | None = None) -> bytes:
    limit = MAX_BYTES if limit is None else limit
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            expected = response.headers.get("Content-Length") if response.headers else None
            if expected and int(expected) > limit:
                raise Blocked(f"{url}: {expected} byte, oltre il limite di {limit}")
            data = response.read(limit + 1)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise Blocked(f"Download di {url} non riuscito ({type(exc).__name__}: {exc}). "
                      "Scaricare il CSV a mano e usare --file-combustibili / --file-installazione.") from exc
    if len(data) > limit:
        raise Blocked(f"{url}: risposta oltre il limite di {limit} byte")
    if not data:
        raise Blocked(f"{url}: risposta vuota")
    if expected and int(expected) != len(data):
        raise Blocked(f"{url}: download incompleto, {len(data)} byte su {expected}")
    return data


def catalogue(dataset_id: str, urlopen) -> tuple[dict, bytes]:
    """CKAN `package_show` result for one dataset, plus the raw JSON kept as evidence."""
    raw = _get(CKAN_API + dataset_id, urlopen, limit=5 * 1024 * 1024)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise Blocked(f"Il catalogo dati.gov.it non ha risposto con JSON per {dataset_id}") from exc
    if not payload.get("success") or not isinstance(payload.get("result"), dict):
        raise Blocked(f"Il catalogo dati.gov.it non ha trovato il dataset {dataset_id}")
    return payload["result"], raw


def csv_resource(package: dict) -> dict:
    """The single CSV resource of the dataset; several or none stop the run."""
    resources = [r for r in package.get("resources") or [] if isinstance(r, dict)]
    found = [r for r in resources if str(r.get("format", "")).strip().lower() == "csv"
             or str(r.get("url", "")).lower().split("?")[0].endswith(".csv")]
    if len(found) != 1:
        listed = "; ".join(f"{r.get('name', '?')} [{r.get('format', '?')}] {r.get('url', '')}"
                           for r in resources) or "nessuna"
        raise Blocked(f"Attesa una sola risorsa CSV nel dataset '{package.get('title', '?')}', "
                      f"trovate {len(found)}. Risorse: {listed}. Scaricare a mano e usare --file-...")
    return found[0]


def temporal_end(package: dict) -> str | None:
    """End of the temporal coverage declared in the DCAT-AP_IT metadata, if any."""
    values = []
    extras = {e.get("key"): e.get("value") for e in package.get("extras") or [] if isinstance(e, dict)}
    for holder in (package, extras):
        if holder.get("temporal_end"):
            values.append(holder["temporal_end"])
        coverage = holder.get("temporal_coverage")
        if isinstance(coverage, str):
            try:
                coverage = json.loads(coverage)
            except ValueError:
                coverage = None
        for entry in coverage if isinstance(coverage, list) else []:
            if isinstance(entry, dict) and entry.get("temporal_end"):
                values.append(entry["temporal_end"])
    dates = sorted({str(v)[:10] for v in values if str(v)[:10]})
    return dates[-1] if dates else None


def reference_date(source_date: str | None, declared: str | None) -> tuple[date, str]:
    if source_date:
        try:
            found = date.fromisoformat(source_date)
        except ValueError as exc:
            raise Blocked(f"Data di copertura nei metadati non leggibile: {source_date!r}") from exc
        if declared and declared != found.isoformat():
            raise Blocked(f"La fonte dichiara la data {found.isoformat()}, diversa da --data-riferimento "
                          f"{declared}: verificare quale vale, nessuna scelta automatica.")
        return found, FROM_SOURCE
    if not declared:
        raise Blocked("I CSV CIT non contengono una data dei dati e il catalogo non ne dichiara una: "
                      "indicare --data-riferimento AAAA-MM-GG (verrà segnalata come dichiarata da chi esegue).")
    try:
        return date.fromisoformat(declared), DECLARED
    except ValueError as exc:
        raise Blocked("--data-riferimento deve essere nel formato AAAA-MM-GG") from exc


def _pct(numerator: int, denominator: int) -> str:
    return f"{100 * numerator / denominator:.1f}".replace(".", ",") + " %"


def _int(value) -> int | None:
    return None if value in ("", None) else int(value)


def build_values(fuel_rows: list[dict], age_rows: list[dict], year: str) -> tuple[dict, dict]:
    """Preview cells and numeric columns per Comune from the two extract_wide outputs."""
    values: dict[str, dict] = {}
    extra: dict[str, dict] = {}
    for row in fuel_rows:
        code, total = row["istat_code"], _int(row["generator_groups_total"])
        if total is None:
            continue
        # extract_wide groups pellet/biomassa/carbone as solid and olio/policombustibile/termica/altro as other.
        solid, other = int(row["solid_fuels_groups"]), int(row["other_groups"])
        diesel, lpg = int(row["diesel_groups"]), int(row["lpg_groups"])
        oil_lpg = diesel + lpg
        detail = f"su {total} gruppi con combustibile indicato; {other} in olio/policombustibile/termica/altro"
        if total:
            few = f"Meno di {THRESHOLD_PLANTS} gruppi: quota molto instabile." if total < THRESHOLD_PLANTS else ""
            cells = {"CIT01": out.item(_pct(oil_lpg, total), f"{oil_lpg} {detail}", year, flag=total < THRESHOLD_PLANTS,
                                       note=few),
                     "CIT02": out.item(_pct(solid, total), f"{solid} {detail}", year, flag=total < THRESHOLD_PLANTS,
                                       note=few)}
        else:
            zero = out.item("", "0 gruppi nella fonte", year, note="Nessun gruppo nella fonte: quota non "
                            "calcolabile (non vale zero).", flag=True)
            cells = {"CIT01": zero, "CIT02": zero}
        values.setdefault(code, {}).update(cells)
        extra.setdefault(code, {}).update({
            "comb_gruppi_totali": str(total), "comb_gas_naturale": str(row["natural_gas_groups"]),
            "comb_gasolio": str(diesel), "comb_gpl": str(lpg),
            "comb_solidi": str(solid), "comb_altri": str(other),
            "comb_non_classificabili": "non riportati dalla fonte"})
    for row in age_rows:
        code, known = row["istat_code"], _int(row["groups_with_known_year"])
        if known is None:
            continue
        certain, ambiguous = int(row["groups_aged_20_or_more"]), int(row["groups_ambiguous_age"])
        if known:
            low, high = _pct(certain, known), _pct(certain + ambiguous, known)
            cell = out.item(f"almeno {low}", f"{certain} su {known} gruppi con classe di installazione; "
                            f"tra {low} e {high} contando i {ambiguous} della classe a cavallo della soglia",
                            year, flag=ambiguous > 0 or known < THRESHOLD_PLANTS,
                            note=("Classe di installazione a cavallo dei 20 anni: valore minimo. "
                                  if ambiguous else "") + (f"Meno di {THRESHOLD_PLANTS} gruppi. "
                                                             if known < THRESHOLD_PLANTS else ""))
        else:
            cell = out.item("", "0 gruppi nella fonte", year, note="Nessun gruppo nella fonte: quota non "
                            "calcolabile (non vale zero).", flag=True)
        values.setdefault(code, {})["CIT03"] = cell
        extra.setdefault(code, {}).update({
            "eta_gruppi_con_classe": str(known), "eta_almeno_20_anni_certi": str(certain),
            "eta_classe_a_cavallo": str(ambiguous), "eta_anno_sconosciuto": "non riportati dalla fonte"})
    return values, extra


def build(out_dir: Path, *, files: dict[str, Path] | None = None, declared_date: str | None = None,
          urlopen=None, now: datetime | None = None,
          registry_path: Path = ROOT / "data" / "municipalities.csv") -> dict:
    files = dict(files or {})
    urlopen = urlopen or https_open.urlopen
    parser = wide_parser()
    origin, catalogue_info, raw, source_dates = {}, {}, {}, []
    with tempfile.TemporaryDirectory(prefix="epah-cit-") as tmp:
        for key, dataset in DATASETS.items():
            if key in files:
                origin[key] = "file_locale"
                raw[f"{key}.csv"] = Path(files[key]).read_bytes()
                continue
            package, package_raw = catalogue(dataset, urlopen)
            resource = csv_resource(package)
            print(f"Download {key}: {resource.get('url')}", flush=True)
            raw[f"{key}.csv"] = _get(str(resource["url"]), urlopen)
            raw[f"catalogo_{key}.json"] = package_raw
            origin[key] = "download"
            end = temporal_end(package)
            if end:
                source_dates.append(end)
            catalogue_info[key] = {
                "dataset_id": dataset, "title": package.get("title"), "csv_url": resource.get("url"),
                "license": package.get("license_title") or package.get("license_id"),
                "metadata_modified": package.get("metadata_modified"),
                "resource_last_modified": resource.get("last_modified"),
                "temporal_end": end,
                "nota": "Le date del catalogo non sono la data dei dati."}
        if len(set(source_dates)) > 1:
            raise Blocked(f"I due dataset dichiarano date diverse: {sorted(set(source_dates))}")
        as_of, date_origin = reference_date(source_dates[0] if source_dates else None, declared_date)
        paths = {}
        for key in DATASETS:
            paths[key] = Path(tmp) / f"{key}.csv"
            paths[key].write_bytes(raw[f"{key}.csv"])
        try:
            fuel_rows, fuel_qa = parser.extract_wide(paths["combustibili"], registry_path, "fuel", as_of,
                                                     quarantine_conflicts=True)
            age_rows, age_qa = parser.extract_wide(paths["installazione"], registry_path, "age", as_of,
                                                   quarantine_conflicts=True)
        except ValueError as exc:
            raise Blocked(f"Tracciato o contenuto CIT non accettato: {exc}") from exc
    year = str(as_of.year)
    values, extra = build_values(fuel_rows, age_rows, year)
    quarantined = sorted(set(fuel_qa["quarantined_municipalities"]) | set(age_qa["quarantined_municipalities"]))
    manifest = {
        "schema_version": "0.5-fonte-impianti-termici-1",
        "epah_indicators": [("Number of households with only oil boilers, wood-burning heaters, conventional "
                             "gas boilers (approssimato con gruppi termici)"),
                            "Ownership of heating and cooling systems (età degli impianti, descritta)"],
        "origin": origin, "catalogue": catalogue_info,
        "source_pages": {k: f"https://www.dati.gov.it/node/view-dataset/dataset?id={v}"
                         for k, v in DATASETS.items()},
        "reference_date": as_of.isoformat(), "reference_date_origin": date_origin,
        "same_files_as_expert_inspection_2026_10_30": {
            "combustibili": fuel_qa["source_matches_user_inspection_hash"],
            "installazione": age_qa["source_matches_user_inspection_hash"]},
        "quarantined_conflicting_rows": {"combustibili": fuel_qa["source_schema"]["quarantined_duplicate_conflicts"],
                                         "installazione": age_qa["source_schema"]["quarantined_duplicate_conflicts"]},
        "quarantined_municipalities": quarantined,
        "missing": {"combustibili": fuel_qa["missing"], "installazione": age_qa["missing"]},
        "unmatched_key_samples": {"combustibili": fuel_qa["source_schema"]["unmatched_key_samples"],
                                  "installazione": age_qa["source_schema"]["unmatched_key_samples"]},
        "age_threshold_years": 20, "age_metric": "minimo certo con intervallo compatibile",
        "parser": "scripts/prepare_piemonte_cit_wide.py (invariato)",
        "limits": LIMITS,
    }
    result = out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE_LABEL, year=year,
                               items=ITEMS, values=values, municipalities=out.registry(registry_path),
                               extra_columns=extra, manifest=manifest, raw_files=raw, now=now)
    return result


def main(argv: list[str] | None = None, *, urlopen=None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti impianti-termici", description=HELP)
    parser.add_argument("--file-combustibili", type=Path,
                        help="CSV 'gruppi termici per Comune e combustibile' già scaricato")
    parser.add_argument("--file-installazione", type=Path,
                        help="CSV 'gruppi termici per Comune e data di installazione' già scaricato")
    parser.add_argument("--data-riferimento", help="AAAA-MM-GG dei dati, se la fonte non la dichiara")
    parser.add_argument("--out-dir", type=Path, help=f"Cartella nuova; predefinita work/fonti/{PREFIX}-<data>")
    args = parser.parse_args(argv)
    files = {k: v for k, v in (("combustibili", args.file_combustibili),
                               ("installazione", args.file_installazione)) if v is not None}
    for path in files.values():
        if not path.is_file():
            parser.exit(2, f"BLOCKED: file non trovato: {path}\n")
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, files=files, declared_date=args.data_riferimento, urlopen=urlopen)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica i CSV "
                       "a mano e usa --file-combustibili / --file-installazione\n")
    except (Blocked, ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Comuni con dati: {manifest['coverage']}. Data di riferimento {manifest['reference_date']} "
          f"({manifest['reference_date_origin']}).")
    if manifest["quarantined_municipalities"]:
        print("Righe discordanti in quarantena (né sommate né scelte): "
              + ", ".join(manifest["quarantined_municipalities"]))
    print("Gruppi termici, non famiglie né abitazioni. Età: valore minimo con intervallo.")
    return 0
