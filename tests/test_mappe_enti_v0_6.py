"""Outline and outside names of the candidature's enti on thematic maps (synthetic geometry)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from pyproj import Transformer

from epah_diagnosis import thematic_map_labels_v0_4 as maps
from epah_diagnosis.cartography import RENDER_CRS


def _square(code: str, x0: float) -> dict:
    ring = [[x0, 45.3], [x0 + .05, 45.3], [x0 + .05, 45.35], [x0, 45.35], [x0, 45.3]]
    return {"type": "Feature", "properties": {"municipality_code": code, "municipality": code},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


GEO = {"type": "FeatureCollection",
       "features": [_square("001199", 7.40), _square("001108", 7.45), _square("001098", 7.50)]}
TRANSFORM = Transformer.from_crs("EPSG:4326", RENDER_CRS, always_xy=True)


def test_shared_border_inside_an_ente_disappears():
    enti = {"001199": "UM A", "001108": "UM A", "001098": "Comune B"}
    edges = maps._ente_boundaries(GEO, TRANSFORM, enti)
    assert len(edges["UM A"]) == 6       # two squares, the shared side cancels
    assert len(edges["Comune B"]) == 4


def test_codes_outside_the_register_get_no_outline():
    assert maps._ente_boundaries(GEO, TRANSFORM, {}) == {}


def test_map_names_the_enti_outside_and_explains_the_lines(tmp_path: Path):
    metric = SimpleNamespace(id="x", name="Prova", category="numeric", unit="%", source="Sintetico")
    values = {"001199": {"value": 1.0}, "001108": {"value": 2.0}, "001098": {"value": 3.0}}
    out = tmp_path / "m.svg"
    maps.render_thematic_map(GEO, metric, values, out, "svg", [],
                             {"001199": "Unione Montana A", "001108": "Unione Montana A",
                              "001098": "Comune di B"})
    text = out.read_text(encoding="utf-8")
    assert "UM A" in text and "Comune di B" in text
    assert "confini degli enti della candidatura" in text
    plain = tmp_path / "p.svg"
    maps.render_thematic_map(GEO, metric, values, plain, "svg", [])
    assert "confini degli enti" not in plain.read_text(encoding="utf-8")
