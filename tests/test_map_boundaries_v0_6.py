"""Boundaries used to draw the maps, and the outline of the enti."""
from __future__ import annotations

import copy
import json
from collections import Counter
from types import SimpleNamespace

from pyproj import Transformer

from epah_diagnosis import map_boundaries_v0_6 as boundaries, thematic_map_labels_v0_4 as maps
from epah_diagnosis.cartography import RENDER_CRS, _polygons, check_source_crs
from epah_diagnosis.public_content import text_problems
from epah_diagnosis.questionnaire.schema import load_municipalities

DETAILED = json.loads(boundaries.ASSET.read_text(encoding="utf-8"))
TRANSFORM = Transformer.from_crs("EPSG:4326", RENDER_CRS, always_xy=True)


def test_asset_has_the_27_comuni_and_their_separate_parts():
    check_source_crs(DETAILED)
    names = {f["properties"]["municipality_code"]: f["properties"]["municipality"] for f in DETAILED["features"]}
    assert names == load_municipalities()
    parts = {f["properties"]["municipality"]: len(list(_polygons(f["geometry"]))) for f in DETAILED["features"]}
    assert {name: n for name, n in parts.items() if n > 1} == {
        "Castellamonte": 3, "Castelnuovo Nigra": 3, "Rivara": 3, "Pertusio": 2, "Prascorsano": 2}
    area = sum(maps.polygon_area_m2(f["geometry"], TRANSFORM) for f in DETAILED["features"]) / 1e6
    assert 800 < area < 806  # detailed ISTAT boundaries: 804.6 km2


def test_neighbours_share_the_same_border_points():
    edges = Counter()
    for feature in DETAILED["features"]:
        for rings in _polygons(feature["geometry"]):
            for ring in rings:
                edges.update(frozenset(map(tuple, pair)) for pair in zip(ring, ring[1:]))
    assert set(edges.values()) == {1, 2}  # a border belongs to one Comune, or to two
    # borders of one Comune only form closed lines: no crack between neighbours
    ends = Counter(point for edge, n in edges.items() if n == 1 for point in edge)
    assert all(n % 2 == 0 for n in ends.values())
    inner = sum(n == 2 for n in edges.values())
    assert inner > sum(n == 1 for n in edges.values())


def test_only_the_same_comuni_in_the_same_place_are_replaced():
    assert boundaries.for_drawing(copy.deepcopy(DETAILED)) == DETAILED
    moved = copy.deepcopy(DETAILED)
    square = [[7.0, 45.0], [7.1, 45.0], [7.1, 45.1], [7.0, 45.1], [7.0, 45.0]]
    moved["features"][0]["geometry"] = {"type": "Polygon", "coordinates": [square]}
    assert boundaries.for_drawing(moved) is moved
    fewer = {**DETAILED, "features": DETAILED["features"][:-1]}
    assert boundaries.for_drawing(fewer) is fewer


def test_outline_of_the_enti_is_plum_on_a_white_edge(tmp_path):
    metric = SimpleNamespace(id="x", name="Prova", category="numeric", unit="%", source="Sintetico")
    codes = sorted(load_municipalities())
    values = {code: {"value": float(i)} for i, code in enumerate(codes)}
    out = tmp_path / "m.svg"
    maps.render_thematic_map(DETAILED, metric, values, out, "svg", [],
                             {code: "Unione Montana A" if i < 13 else "Unione Montana B"
                              for i, code in enumerate(codes)})
    text = out.read_text(encoding="utf-8")
    assert f"stroke: {maps.ENTE_LINE.lower()}" in text and "Linee color prugna" in text
    assert text_problems(text) == []  # the site check must accept the coordinates
