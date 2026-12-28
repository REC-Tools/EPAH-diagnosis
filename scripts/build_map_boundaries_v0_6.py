"""Rebuild the lighter municipal boundaries used only to DRAW the atlas maps.

Source: ISTAT, detailed (non generalised) administrative boundaries, 1 January 2026. Shared
borders are simplified together, so no gap or overlap appears between Comuni. Shapely is
needed only here:

    uv run --locked --with "shapely==2.1.2" python scripts/build_map_boundaries_v0_6.py --source-zip Limiti01012026.zip
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyproj import Transformer

from epah_diagnosis.geography import parse_boundaries_zip
from epah_diagnosis.http_download import validate_shapefile_zip
from epah_diagnosis.map_boundaries_v0_6 import ASSET
from epah_diagnosis.questionnaire.schema import load_municipalities

TOLERANCE_M = 60
URL = ("https://www.istat.it/storage/cartografia/confini_amministrativi/"
       "non_generalizzati/2026/Limiti01012026.zip")


def _rounded(value):
    return round(value, 6) if isinstance(value, float) else [_rounded(v) for v in value]


def main() -> None:
    import numpy as np
    import shapely
    from shapely.geometry import mapping, shape

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-zip", type=Path, required=True, help=f"Archivio ISTAT scaricato da {URL}")
    args = parser.parse_args()
    payload = args.source_zip.read_bytes()
    validate_shapefile_zip(payload)
    source = parse_boundaries_zip(payload, set(load_municipalities().values()))

    def projected(origin: int, target: int):
        transform = Transformer.from_crs(origin, target, always_xy=True)
        return lambda xy: np.column_stack(transform.transform(xy[:, 0], xy[:, 1]))

    full = [shapely.set_precision(shapely.transform(shape(f["geometry"]), projected(4326, 32632)), .5)
            for f in source["features"]]
    if not shapely.coverage_is_valid(full):
        raise ValueError("I confini di origine hanno buchi o sovrapposizioni")
    light = shapely.coverage_simplify(full, TOLERANCE_M)
    if not shapely.coverage_is_valid(light):
        raise ValueError("La semplificazione ha creato buchi o sovrapposizioni")
    features = []
    for feature, before, after in zip(source["features"], full, light):
        if shapely.get_num_geometries(before) != shapely.get_num_geometries(after):
            raise ValueError(f"{feature['properties']['municipality']}: una parte del Comune è sparita")
        geometry = json.loads(json.dumps(mapping(shapely.transform(after, projected(32632, 4326)))))
        features.append({"type": "Feature",
                         "properties": {k: feature["properties"][k] for k in ("municipality", "municipality_code")},
                         "geometry": {"type": geometry["type"], "coordinates": _rounded(geometry["coordinates"])}})
    features.sort(key=lambda f: f["properties"]["municipality_code"])
    result = {"type": "FeatureCollection", "name": "Confini per il disegno delle mappe",
              "crs": source["crs"],
              "source": "ISTAT, Confini delle unità amministrative a fini statistici, 1 gennaio 2026, versione dettagliata",
              "source_url": URL, "simplification_tolerance_m": TOLERANCE_M, "features": features}
    ASSET.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n",
                     encoding="utf-8", newline="\n")
    distance = max(a.hausdorff_distance(b) for a, b in zip(full, light))
    print(f"{ASSET}: {len(features)} Comuni, scarto massimo dal confine dettagliato {distance:.0f} m")


if __name__ == "__main__":
    main()
