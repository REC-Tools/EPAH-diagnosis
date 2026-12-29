"""Days of heat and cold stress (UTCI) per Comune, from the Copernicus ERA5-HEAT yearly file.

Reader: the expert and the maintainer choosing which indicators to show. UTCI is
an outdoor "feels-like" temperature. Heat: days whose maximum is above 26 °C.
Cold: days whose minimum is below 9 °C. It describes the outdoor climate, not
comfort at home, and is not a measure of energy poverty.

Source: CDS dataset derived-utci-historical 1.1, yearly statistics, one NetCDF the user
has already downloaded (a CDS account is needed). The value of a Comune is the average
of the grid cells that cover it, weighted by surface. Cells are 0.25 degrees wide and
neighbouring cells can repeat the same value, so many Comuni share one number: the
detail and the manifest say how many different values there are. A Comune touching an
empty or incomplete cell is a missing value. In the atlas as context (reading direction
"contesto") by maintainer decision of 2026-12-29: no ranking, no score.
"""
from __future__ import annotations

import argparse
import calendar
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from . import fonti_output_v0_5 as out
from .clima_nwioi_bridge_v0_5 import Blocked, _load, resolve_boundaries
from .utci_heat_source_v0_5 import coordinates, field, label, times_and_bounds

HELP = "giorni di stress da caldo e da freddo UTCI per Comune (Copernicus ERA5-HEAT, da file)"
PREFIX = "stress-termico"
TABLE = "stress_termico_per_comune.csv"
SOURCE = "Copernicus C3S, ERA5-HEAT (derived-utci-historical 1.1), statistiche annuali"
DATASET_URL = "https://cds.climate.copernicus.eu/datasets/derived-utci-historical"
HALF_CELL = 0.125
COVERAGE_TOLERANCE = 1e-6  # rounding of areas only: a Comune partly off the grid is missing
COMMON_NOTE = ("Temperatura percepita all'aperto (indice UTCI), stimata su celle di circa 20 x 28 km: più Comuni "
               "hanno lo stesso valore e le differenze di quota non si vedono. Descrive il clima esterno, non il "
               "comfort in casa: non misura la povertà energetica.")


@dataclass(frozen=True)
class Measure:
    item: str
    label: str
    note: str
    count: str               # field with the days of stress
    others: tuple[str, ...]  # the other classes of the same day statistic: all together they make the year
    method: str


MEASURES = (
    Measure("stress_caldo", "Giorni di stress da caldo (UTCI oltre 26 °C)",
            "Giorni dell'anno in cui la temperatura percepita massima supera 26 °C, soglia dello stress moderato. "
            + COMMON_NOTE,
            "utci_days_above_26_daily_max", ("utci_days_in_range_9_26_daily_max", "utci_days_below_9_daily_max"),
            "time: maximum"),
    Measure("stress_freddo", "Giorni di stress da freddo (UTCI sotto 9 °C)",
            "Giorni dell'anno in cui la temperatura percepita minima, di solito notturna, scende sotto 9 °C, "
            "soglia dello stress lieve. " + COMMON_NOTE,
            "utci_days_below_9_daily_min", ("utci_days_in_range_9_26_daily_min", "utci_days_above_26_daily_min"),
            "time: minimum"),
)


def read_cells(path: Path) -> tuple[int, dict[str, dict[tuple[float, float], float]]]:
    """(year, {item: {(lat, lon): days}}); a cell whose classes do not make the whole year is left out."""
    if not path.is_file():
        raise Blocked(f"file non trovato: {path}")
    with Dataset(path) as ds:
        absent = [name for m in MEASURES for name in (m.count, *m.others) if name not in ds.variables]
        if absent or "time" not in ds.variables:
            raise Blocked(f"non è il file annuale UTCI atteso: mancano {', '.join(absent) or 'time'}")
        lats, lons = coordinates(ds)
        times, bounds = times_and_bounds(ds)
        if len(times) != 1:
            raise Blocked(f"il file contiene {len(times)} anni: scaricarne uno solo")
        year = times[0].year
        if (label(bounds[0, 0])[:4], label(bounds[0, 1])[:4]) != ((year, 1, 1, 0), (year, 12, 31, 23)):
            raise Blocked(f"il file non copre tutto il {year}")
        days = 366 if calendar.isleap(year) else 365
        found = {}
        for measure in MEASURES:
            grids = []
            for name in (measure.count, *measure.others):
                if getattr(ds.variables[name], "cell_methods", None) != measure.method:
                    raise Blocked(f"{name}: statistica giornaliera diversa da '{measure.method}'")
                grids.append(np.ma.filled(field(ds, name)[0], np.nan))
            count, total = grids[0], sum(grids)
            found[measure.item] = {(float(lat), float(lon)): float(count[i, j])
                                   for i, lat in enumerate(lats) for j, lon in enumerate(lons)
                                   if total[i, j] == days and count[i, j] >= 0}
    return year, found


def _area(ring) -> float:
    """Relative surface of a ring; longitude and sin(latitude) form an equal-area plane."""
    points = [(x, math.sin(math.radians(y))) for x, y in ring]
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def _clip(ring, axis: int, limit: float, keep_above: bool):
    """Part of the ring on one side of a meridian (axis 0) or parallel (axis 1)."""
    def inside(point):
        return point[axis] >= limit if keep_above else point[axis] <= limit

    result = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if inside(a):
            result.append(a)
        if inside(a) != inside(b):
            t = (limit - a[axis]) / (b[axis] - a[axis])
            crossing = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
            crossing[axis] = limit
            result.append(tuple(crossing))
    return result


def cell_weights(geometry: dict, lats, lons) -> dict[tuple[float, float], float]:
    """{(lat, lon): fraction of the Comune's surface inside that cell}."""
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    # holes are subtracted: only the first ring of a polygon is its outline
    rings = [([tuple(map(float, point[:2])) for point in ring], -1 if index else 1)
             for polygon in polygons for index, ring in enumerate(polygon)]
    total = sum(sign * _area(ring) for ring, sign in rings)
    weights = {}
    for lat in lats:
        for lon in lons:
            surface = 0.0
            for ring, sign in rings:
                for axis, centre in ((0, lon), (1, lat)):
                    ring = _clip(ring, axis, centre - HALF_CELL, True)
                    ring = _clip(ring, axis, centre + HALF_CELL, False)
                surface += sign * _area(ring) if ring else 0.0
            if surface > total * 1e-9:
                weights[lat, lon] = surface / total
    return weights


def municipal_days(weights: dict, cells: dict) -> float | None:
    """Surface-weighted days; None if the grid or a needed cell is not complete."""
    if abs(sum(weights.values()) - 1) > COVERAGE_TOLERANCE or any(cell not in cells for cell in weights):
        return None
    return sum(share * cells[cell] for cell, share in weights.items())


def run(out_dir: Path, *, file: Path, boundaries: Path | None = None, root: Path = out.ROOT,
        dati_dir: Path | None = None) -> dict:
    municipalities = out.registry(root / "data" / "municipalities.csv")
    year, found = read_cells(file)
    geojson, registry = resolve_boundaries(boundaries, root, dati_dir)
    geometries = _load("extract_nwioi_hdd_2025_v0_3")._validate_geometries(geojson, registry)
    with Dataset(file) as ds:
        lats, lons = (list(map(float, axis)) for axis in coordinates(ds))
    weights = {code: cell_weights(geometry, lats, lons) for code, geometry in geometries.items()}
    values: dict[str, dict] = {}
    extra: dict[str, dict] = {}
    summary = {}
    for measure in MEASURES:
        days = {code: municipal_days(weights[code], found[measure.item]) for code in weights}
        days = {code: value for code, value in days.items() if value is not None}
        used = {cell for code in days for cell in weights[code]}
        distinct = len({found[measure.item][cell] for cell in used})
        for code, value in days.items():
            count = len(weights[code])
            detail = "una sola cella" if count == 1 else f"media di {count} celle, pesata sulla superficie"
            values.setdefault(code, {})[measure.item] = out.item(
                value=f"{value:.0f} giorni", year=str(year),
                detail=f"{detail}; le celle dei Comuni hanno in tutto {distinct} valori diversi")
            extra.setdefault(code, {}).update({f"{measure.item}_giorni": f"{value:.2f}",
                                               f"{measure.item}_celle": str(count)})
        summary[measure.item] = {"field": measure.count, "coverage": f"{len(days)}/{len(municipalities)}",
                                 "cells_used": len(used), "distinct_cell_values": distinct,
                                 "missing_codes": sorted(set(municipalities) - set(days))}
    manifest = {
        "schema_version": "0.5-stress-termico-1", "origin": "file_locale", "source_page": DATASET_URL,
        "source_file": file.name, "reference_year": year, "measures": summary,
        "definition": "media dei giorni delle celle, pesata sulla superficie del Comune in ogni cella",
        "completeness_rule": "in ogni cella le classi della stessa statistica devono sommare ai giorni dell'anno",
        "boundaries_sha256": out.sha256(geojson.read_bytes()),
        "data_nature": "stima da rianalisi meteorologica (ERA5), non misura di stazioni",
        "territorial_detail": "celle di 0,25 gradi; celle vicine possono ripetere lo stesso valore",
        "not_measured": "povertà energetica, comfort in casa, effetto della quota, possibilità di raffrescare",
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=f"{SOURCE}, {year}", year=str(year),
                             items=[{"id": m.item, "label": m.label, "note": m.note} for m in MEASURES],
                             values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files={file.name: file.read_bytes()})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti stress-termico", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, required=True, help="NetCDF annuale UTCI già scaricato dal CDS")
    parser.add_argument("--confini", type=Path, help="GeoJSON dei Comuni (predefinito data/geography)")
    parser.add_argument("--dati-dir", type=Path, default=out.ROOT / "work" / "dati-reali")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/stress-termico-<data>")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, boundaries=args.confini, dati_dir=args.dati_dir)
    except (Blocked, ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    for item_id, info in manifest["measures"].items():
        print(f"{item_id}: anno {manifest['reference_year']}, copertura {info['coverage']}, "
              f"{info['distinct_cell_values']} valori diversi nelle celle")
        if info["missing_codes"]:
            print(f"Dato mancante: {', '.join(info['missing_codes'])}")
    return 0
