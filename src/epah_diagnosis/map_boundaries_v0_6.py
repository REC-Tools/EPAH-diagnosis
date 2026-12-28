"""Municipal boundaries used only to draw the maps.

The bundle keeps ISTAT's generalised boundaries, up to about 430 m from the detailed ones:
visible on the small Comuni. The maps use a lighter copy of the detailed boundaries instead
(``scripts/build_map_boundaries_v0_6.py``). No indicator is computed on it.
"""
from __future__ import annotations

import json
from pathlib import Path

ASSET = Path(__file__).parent / "assets" / "confini_mappe_2026.geojson"
MAX_SHIFT_DEG = .01  # about 1 km: same Comuni in the same place, not a different geography


def _boxes(geography: dict) -> dict[str, tuple[float, ...]]:
    boxes = {}
    for feature in geography["features"]:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        xs, ys = zip(*(point[:2] for rings in polygons for point in rings[0]))
        boxes[feature["properties"].get("municipality_code")] = (min(xs), min(ys), max(xs), max(ys))
    return boxes


def for_drawing(geography: dict) -> dict:
    """The detailed copy when ``geography`` holds the same 27 Comuni, otherwise ``geography`` itself."""
    detailed = json.loads(ASSET.read_text(encoding="utf-8"))
    given, wanted = _boxes(geography), _boxes(detailed)
    if given.keys() != wanted.keys() or any(
            abs(a - b) > MAX_SHIFT_DEG for code in wanted for a, b in zip(given[code], wanted[code])):
        return geography  # synthetic examples, or boundaries of another year
    return detailed
