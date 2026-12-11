"""Heat-wave and cold-spell days per Comune from the Copernicus C3S projections.

Reader: the expert and Enercade. EPAH Handbook 1 (table 5, Climate) lists
"Frequency of heat waves" and "Frequency of cold waves". The C3S dataset
"Heat waves and cold spells in Europe derived from climate projections"
(sis-heat-and-cold-spells, DOI 10.24381/cds.9e7ca677, CC-BY) gives heat-wave
and cold-spell days per year on a regular 0.1 degree grid, as 30-year running
means (labelled by their central year, 1986-2085) of bias-adjusted EURO-CORDEX
runs, ensemble mean, per RCP scenario and per definition (European health
related or national/regional).

These are model PROJECTIONS, not observations: they stay separate from the
observed UTCI series already in the project (utci_*). The CDS needs an
account, so this command never downloads: it reads the NetCDF files (or the
CDS zip) that the maintainer downloaded, given with ``--file``.

Grid to Comune, a declared choice still to be confirmed by the working group:
the municipal polygons are the same ISTAT 2026 GeoJSON used by `epah fonti
clima` (validated by the same code); the value of a Comune is the plain mean
of the valid cells whose centre falls inside its polygon, or, if none does,
the valid cell nearest to its boundary within 10 km. At 0.1 degree (about
8 x 11 km) several small Comuni can share the same cell; the table says so.
A Comune without a usable cell is a missing value, never zero. Technical
draft only: no ranking, no score, no energy-poverty prevalence.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import math
from pathlib import Path
import re
import tempfile
import zipfile

from . import fonti_output_v0_5 as out
from .clima_nwioi_bridge_v0_5 import Blocked, _load, resolve_boundaries
from .cooling import geometry_contains_point
from .review_workflow_v0_4 import ROOT

HELP = "giorni di ondata di calore e di freddo per Comune (proiezioni Copernicus C3S, --file)"
PREFIX = "ondate-calore-freddo"
TABLE = "ondate_calore_freddo_per_comune.csv"
DATASET_URL = "https://cds.climate.copernicus.eu/datasets/sis-heat-and-cold-spells"
DOCUMENTATION_URL = ("https://confluence.ecmwf.int/spaces/CKB/pages/288331544/"
                     "Heat+waves+and+cold+spells+in+Europe+derived+from+climate+projections+documentation")
DOI = "10.24381/cds.9e7ca677"
SOURCE = "Copernicus C3S, Heat waves and cold spells in Europe (proiezioni EURO-CORDEX)"
MAX_FALLBACK_KM = 10.0
MARGIN_DEGREES = 0.3
LAT_NAMES = ("lat", "latitude")
LON_NAMES = ("lon", "longitude")
DAY_UNITS = {"day", "days", "d", "giorni", "day/year", "days/year", "days per year"}
KINDS = {"calore": ("HWD", "heat"), "freddo": ("CSD", "cold")}
DEFINITIONS = (("health", "europea legata alla salute (EuroHEAT)"),
               ("merged", "nazionale/regionale (per l'Italia soglie per città)"),
               ("national", "nazionale/regionale (per l'Italia soglie per città)"),
               ("country", "nazionale/regionale (per l'Italia soglie per città)"),
               ("cordex", "climatologica EURO-CORDEX"))
COMMON_NOTE = ("PROIEZIONE di modelli climatici (EURO-CORDEX corretti, media d'insieme, media trentennale), "
               "non dato osservato: da tenere separata dalle serie UTCI osservate (utci_*). Griglia 0,1 gradi "
               "(circa 8 x 11 km): più Comuni piccoli possono condividere la stessa cella. Valore del Comune = "
               "media semplice delle celle con centro nel Comune, o cella più vicina entro 10 km: scelta da "
               "confermare. Bozza tecnica, non pubblicare.")
ITEMS = [
    {"id": "ondate_calore", "label": "Giorni di ondata di calore all'anno (proiezione)",
     "note": "Descrive, come proiezione climatica, l'indicatore EPAH 'Frequency of heat waves' "
             "(Handbook EPAH 1, tabella 5, Clima). " + COMMON_NOTE},
    {"id": "ondate_freddo", "label": "Giorni di ondata di freddo all'anno (proiezione)",
     "note": "Descrive, come proiezione climatica, l'indicatore EPAH 'Frequency of cold waves' "
             "(Handbook EPAH 1, tabella 5, Clima). La documentazione C3S descrive definizioni di ondata di "
             "freddo solo per alcuni Paesi: per l'Italia il file può non avere valori. " + COMMON_NOTE},
]
ITEM_OF_KIND = {"calore": "ondate_calore", "freddo": "ondate_freddo"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _number(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def expand_inputs(paths: list[Path], workdir: Path) -> list[tuple[str, Path, str]]:
    """[(display name, NetCDF path, origin)]: a CDS zip is unpacked into ``workdir``."""
    found = []
    for path in paths:
        path = Path(path)
        if not path.is_file():
            raise Blocked(f"File non trovato: {path}")
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                members = [m for m in archive.namelist() if m.lower().endswith(".nc")]
                if not members:
                    raise Blocked(f"Lo zip {path.name} non contiene file .nc: {archive.namelist()[:10]}")
                for index, member in enumerate(members):
                    name = Path(member).name
                    target = workdir / f"{index:02d}_{name}"
                    target.write_bytes(archive.read(member))
                    found.append((f"{path.name}/{name}", target, path.name))
        else:
            found.append((path.name, path, path.name))
    return found


def _axis(ds, names: tuple[str, ...], kind: str, label: str) -> str:
    present = [name for name in names if name in ds.coords or name in ds.dims]
    if len(present) != 1:
        raise Blocked(f"{label}: coordinata {kind} non trovata o ambigua (cercate {names}, "
                      f"presenti {sorted(map(str, ds.coords))})")
    return present[0]


def _kind_of(name: str, attrs: dict, file_name: str) -> str | None:
    for kind, (prefix, word) in KINDS.items():
        if name.upper().startswith(prefix):
            return kind
    text = " ".join(str(attrs.get(k, "")) for k in ("long_name", "standard_name", "description")).lower()
    hits = [kind for kind, (_, word) in KINDS.items() if word in text]
    if len(hits) == 1:
        return hits[0]
    hits = [kind for kind, (prefix, _) in KINDS.items() if file_name.upper().startswith(prefix)]
    return hits[0] if len(hits) == 1 else None


def describe(ds, label: str) -> dict:
    """Variable, kind, scenario, definition and statistic of one opened file; BLOCKED if unsure."""
    lat = _axis(ds, LAT_NAMES, "latitudine", label)
    lon = _axis(ds, LON_NAMES, "longitudine", label)
    time = _axis(ds, ("time",), "time", label)
    candidates = [name for name, var in ds.data_vars.items()
                  if {lat, lon, time} <= set(var.dims) and len(var.dims) == 3 and var.dtype.kind in "fiu"]
    if len(candidates) > 1:
        preferred = [n for n in candidates if str(n).upper().startswith(("HWD", "CSD"))]
        candidates = preferred if len(preferred) == 1 else candidates
    if len(candidates) != 1:
        raise Blocked(f"{label}: attesa una sola variabile (time, lat, lon) di giorni; trovate "
                      f"{sorted(map(str, ds.data_vars))}")
    name = str(candidates[0])
    var = ds[name]
    kind = _kind_of(name, var.attrs, Path(label).name)
    if kind is None:
        raise Blocked(f"{label}: non si capisce se la variabile {name!r} sia di ondate di calore o di freddo "
                      f"(attesi nomi HWD_... o CSD_...; variabili presenti {sorted(map(str, ds.data_vars))})")
    units = str(var.attrs.get("units", "")).strip().lower()
    if units not in DAY_UNITS:
        raise Blocked(f"{label}: unità della variabile {name!r} = {units or 'assente'!r}, attese giorni ('day')")
    text = (Path(label).name + " " + " ".join(f"{k}={v}" for k, v in ds.attrs.items())).lower()
    if re.search(r"(^|[^a-z])(std|stdev|standard[_ ]deviation)([^a-z]|$)", Path(label).name.lower()):
        raise Blocked(f"{label}: è la deviazione standard dell'insieme dei modelli, non la media: "
                      "usare il file '..._mean_...' (ensemble_members_average)")
    if not re.search(r"(^|[^a-z])(mean|average)([^a-z]|$)", text):
        raise Blocked(f"{label}: il nome del file non dice se è la media d'insieme ('_mean_'); usare il file "
                      "con il nome originale del CDS (ensemble_members_average)")
    match = re.search(r"rcp[ _-]?(\d)[ _.-]?(\d)", text)
    if not match:
        raise Blocked(f"{label}: scenario RCP non indicato nel nome del file né negli attributi; usare il file "
                      "con il nome originale del CDS (es. HWD_EU_health_rcp45_mean_v1.0.nc)")
    scenario = f"RCP{match.group(1)}.{match.group(2)}"
    lowered = (name + " " + Path(label).name).lower()
    definition = next((text_ for key, text_ in DEFINITIONS if key in lowered), "")
    return {"label": label, "variable": name, "kind": kind, "scenario": scenario,
            "definition": definition or f"non riconosciuta (variabile {name})",
            "definition_known": bool(definition), "lat": lat, "lon": lon, "time": time}


def read_field(path: Path, label: str, year: int | None, bbox: tuple[float, float, float, float]) -> dict:
    """Open one NetCDF and return its description plus the cells of ``year`` inside ``bbox``."""
    import numpy as np
    import xarray as xr

    try:
        ds = xr.open_dataset(path)
    except (OSError, ValueError) as exc:
        raise Blocked(f"{label}: non è un NetCDF leggibile ({type(exc).__name__}: {exc})") from None
    with ds:
        info = describe(ds, label)
        try:
            years = [int(y) for y in ds[info["time"]].dt.year.values]
        except (AttributeError, TypeError, ValueError):
            raise Blocked(f"{label}: asse del tempo non decodificabile come date") from None
        if len(set(years)) != len(years):
            raise Blocked(f"{label}: anni ripetuti sull'asse del tempo")
        if year is None:
            if len(years) != 1:
                raise Blocked(f"{label}: il file contiene {len(years)} medie trentennali (anni centrali "
                              f"{min(years)}-{max(years)}); scegliere l'anno centrale con --anno")
            year = years[0]
        if year not in years:
            raise Blocked(f"{label}: anno centrale {year} assente; disponibili {min(years)}-{max(years)}")
        lats = np.asarray(ds[info["lat"]].values, dtype=float)
        lons = np.asarray(ds[info["lon"]].values, dtype=float)
        lons = np.where(lons > 180.0, lons - 360.0, lons)
        west, south, east, north = bbox
        rows = np.where((lats >= south - MARGIN_DEGREES) & (lats <= north + MARGIN_DEGREES))[0]
        cols = np.where((lons >= west - MARGIN_DEGREES) & (lons <= east + MARGIN_DEGREES))[0]
        if not len(rows) or not len(cols):
            raise Blocked(f"{label}: la griglia non copre il territorio dei 27 Comuni")
        grid = ds[info["variable"]].isel({info["time"]: years.index(year), info["lat"]: rows,
                                          info["lon"]: cols}).transpose(info["lat"], info["lon"])
        values = np.asarray(grid.values, dtype=float)
    finite = values[np.isfinite(values)]
    if finite.size and (finite.min() < 0 or finite.max() > 366):
        raise Blocked(f"{label}: valori fuori da 0-366 giorni/anno ({finite.min()}-{finite.max()})")
    cells = [(float(lats[i]), float(lons[j]), float(values[a, b]))
             for a, i in enumerate(rows) for b, j in enumerate(cols) if math.isfinite(values[a, b])]
    return {**info, "year": year, "cells": cells, "years_available": f"{min(years)}-{max(years)}"}


def _bbox(geometries: dict[str, dict]) -> tuple[float, float, float, float]:
    points = []
    for geometry in geometries.values():
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        points += [(float(p[0]), float(p[1])) for polygon in polygons for ring in polygon for p in ring]
    return (min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points))


def assign(geometries: dict[str, dict], cells: list[tuple[float, float, float]],
           max_km: float = MAX_FALLBACK_KM) -> dict[str, dict]:
    """{code: {value, cells, method, distance_km}}; Comuni with no cell are left out."""
    distance = _load("extract_nwioi_hdd_2025_v0_3")._distance_to_geometry_km
    result = {}
    for code, geometry in sorted(geometries.items()):
        inside = [c for c in cells if geometry_contains_point(geometry, c[1], c[0])]
        if inside:
            result[code] = {"value": sum(c[2] for c in inside) / len(inside), "cells": inside,
                            "method": "centri_nel_comune", "distance_km": 0.0}
            continue
        ranked = sorted((distance(c[1], c[0], geometry), c) for c in cells)
        if ranked and ranked[0][0] <= max_km:
            km, cell = ranked[0]
            result[code] = {"value": cell[2], "cells": [cell], "method": "cella_piu_vicina",
                            "distance_km": round(km, 2)}
    return result


def build(out_dir: Path, files: list[Path], *, year: int | None = None, boundaries: Path | None = None,
          root: Path = ROOT, dati_dir: Path | None = None, now: datetime | None = None) -> dict:
    if not files:
        raise Blocked("Nessun file indicato. Il download dal CDS richiede un account: scaricare i NetCDF da "
                      f"{DATASET_URL} (vedi docs/v0_5_fonte_ondate_calore_freddo.md) e usare --file FILE")
    municipalities = out.registry(root / "data" / "municipalities.csv")
    geojson, registry = resolve_boundaries(boundaries, root, dati_dir)
    geometries = _load("extract_nwioi_hdd_2025_v0_3")._validate_geometries(geojson, registry)
    bbox = _bbox(geometries)
    with tempfile.TemporaryDirectory(prefix="epah-ondate-") as tmp:
        inputs = expand_inputs(files, Path(tmp))
        fields = [read_field(path, label, year, bbox) for label, path, _ in inputs]
        originals = {Path(f).name: _sha256(Path(f)) for f in files}
    by_kind: dict[str, dict] = {}
    for field in fields:
        if field["kind"] in by_kind:
            raise Blocked(f"Due file per le ondate di {field['kind']} ({by_kind[field['kind']]['label']}, "
                          f"{field['label']}): passare un solo file per tipo (uno scenario e una definizione) "
                          "e rilanciare il comando per gli altri")
        by_kind[field["kind"]] = field
    values: dict[str, dict] = {}
    extra: dict[str, dict] = {code: {} for code in municipalities}
    summary = {}
    for kind, field in by_kind.items():
        assigned = assign(geometries, field["cells"])
        users: dict[tuple, set] = {}
        for code, entry in assigned.items():
            for cell in entry["cells"]:
                users.setdefault(cell[:2], set()).add(code)
        for code, entry in assigned.items():
            shared = set().union(*(users[c[:2]] for c in entry["cells"])) - {code}
            how = (f"{len(entry['cells'])} celle con centro nel Comune" if entry["method"] == "centri_nel_comune"
                   else f"1 cella più vicina, a {_number(entry['distance_km'])} km dal confine")
            detail = (f"Media trentennale centrata sul {field['year']}; scenario {field['scenario']}; "
                      f"definizione {field['definition']}; media d'insieme; {how}")
            if shared:
                detail += f"; celle condivise con {len(shared)} altri Comuni"
            values.setdefault(code, {})[ITEM_OF_KIND[kind]] = out.item(
                f"{_number(entry['value'])} giorni/anno", detail, f"{field['year']} (media 30 anni)",
                flag=not field["definition_known"])
            extra[code].update({f"{kind}_giorni_anno": f"{entry['value']:.3f}",
                                f"{kind}_celle": str(len(entry["cells"])), f"{kind}_metodo": entry["method"]})
        summary[kind] = {"file": field["label"], "variable": field["variable"], "scenario": field["scenario"],
                         "definition": field["definition"], "central_year": field["year"],
                         "central_years_in_file": field["years_available"],
                         "cells_in_area": len(field["cells"]), "comuni_with_value": len(assigned)}
    for kind, item_id in ITEM_OF_KIND.items():
        if kind not in by_kind:
            for code in values:
                values[code][item_id] = out.item(
                    note=f"Nessun file di ondate di {kind} fornito con --file: dato mancante, non zero.", flag=True)
    years = sorted({str(f["year"]) for f in by_kind.values()})
    # coverage is per item: the heat values must not make cold waves look covered
    counts = {item_id: summary.get(kind, {}).get("comuni_with_value", 0)
              for kind, item_id in ITEM_OF_KIND.items()}
    total = len(municipalities)
    items = [{**entry, "note": (f"{counts[entry['id']]}/{total} Comuni con valore. " if counts[entry["id"]] else
                                f"NON DISPONIBILE: 0/{total} Comuni con valore (mancante, non zero). ")
              + entry["note"]} for entry in ITEMS]
    manifest = {
        "items_coverage": {item_id: f"{count}/{total}" for item_id, count in counts.items()},
        "source_dataset": DATASET_URL, "source_documentation": DOCUMENTATION_URL, "doi": DOI,
        "license_reported": "CC-BY (pagina del dataset CDS)", "origin": "file_locale",
        "input_files_sha256": originals, "fields": summary,
        "data_nature": "climate_model_projection_not_observation",
        "grid_to_municipality": {
            "method": "mean of valid 0.1-degree cells whose centre is inside the ISTAT 2026 polygon; "
                      f"otherwise nearest valid cell within {MAX_FALLBACK_KM:g} km of the boundary",
            "boundaries_sha256": _sha256(geojson), "to_be_confirmed": True},
        "mapping_verified": False,
        "caveat": "Dataset dichiarato dalla documentazione C3S come non più supportato e da rimuovere dal CDS "
                  "in futuro: conservare i file originali scaricati.",
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=", ".join(years),
                             items=items, values=values, municipalities=municipalities,
                             extra_columns={c: row for c, row in extra.items() if row}, manifest=manifest,
                             now=now)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti ondate-calore-freddo",
                                     description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, action="append", default=[],
                        help="NetCDF (o zip del CDS) già scaricato; ripetibile: uno per il caldo, uno per il freddo")
    parser.add_argument("--anno", type=int,
                        help="Anno centrale della media trentennale (1986-2085); obbligatorio se il file ne ha più d'uno")
    parser.add_argument("--confini", type=Path, help="GeoJSON dei Comuni (predefinito data/geography)")
    parser.add_argument("--dati-dir", type=Path, default=ROOT / "work" / "dati-reali")
    parser.add_argument("--out-dir", type=Path, help=f"Cartella nuova; predefinita work/fonti/{PREFIX}-<data>")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, args.file, year=args.anno, boundaries=args.confini, dati_dir=args.dati_dir)
    except Blocked as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    for kind, item_id in ITEM_OF_KIND.items():
        coverage = manifest["items_coverage"][item_id]
        line = f"Ondate di {kind}: {coverage} Comuni con valore"
        if coverage.startswith("0/"):
            line += ", NON DISPONIBILE (dato mancante, non zero)"
        field = manifest["fields"].get(kind)
        if field:
            line += (f"; {field['scenario']}, {field['definition']}, anno centrale {field['central_year']}")
        else:
            line += "; nessun file fornito"
        print(line)
    print("Proiezioni climatiche, non osservazioni.")
    return 0
