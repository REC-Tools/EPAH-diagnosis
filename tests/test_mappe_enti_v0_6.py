"""Outline and outside names of the candidature's enti on thematic maps (synthetic geometry)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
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
    assert "UM A" in text and "di B" in text  # the second name is on two lines
    assert "confini degli enti della candidatura" in text
    plain = tmp_path / "p.svg"
    maps.render_thematic_map(GEO, metric, values, plain, "svg", [])
    assert "confini degli enti" not in plain.read_text(encoding="utf-8")


def test_names_are_split_on_two_balanced_lines():
    assert maps._two_lines("Unione Montana Valli Orco e Soana") == "UM Valli\nOrco e Soana"
    assert maps._two_lines("Unione Montana Prova") == "UM Prova"


def test_names_stay_off_the_map_off_each_other_and_close_to_their_ente():
    land = np.stack(np.meshgrid(np.linspace(0, 10, 41), np.linspace(0, 10, 41)), axis=-1).reshape(-1, 2)
    outlines = {"ovest": land[land[:, 0] < 3], "est": land[land[:, 0] > 7], "est2": land[land[:, 0] > 7]}
    size, limits, placed, leaders = (3.0, 1.0), (-6, 16, -4, 14), [], []
    for own in outlines.values():
        x, y, ax, ay = maps._nearest_free_spot(size, own, land, placed, leaders, limits)
        assert not np.any((np.abs(land[:, 0] - x) < 1.5) & (np.abs(land[:, 1] - y) < .5))
        assert all(abs(x - a) >= 3 or abs(y - b) >= 1 for a, b, _, _ in placed)
        assert not any(maps._segment_hits_box((ax, ay), (x, y), box, 0) for box in placed)
        assert np.hypot(ax - x, ay - y) < 4  # beside the outline, not at the edge of the sheet
        placed.append((x, y, *size))
        leaders.append(((ax, ay), (x, y)))
    assert maps._nearest_free_spot((30.0, 1.0), land, land, [], [], limits) is None


def test_name_goes_to_the_largest_piece_of_an_ente():
    enti = {"001199": "UM A", "001108": "UM A", "001098": "UM A"}
    far = {**GEO, "features": [*GEO["features"][:2], _square("001098", 7.90)]}
    points = maps._main_outline(maps._ente_boundaries(far, TRANSFORM, enti)["UM A"])
    assert points[:, 0].max() < TRANSFORM.transform(7.6, 45.3)[0]


def test_all_maps_have_the_same_size_even_with_a_long_source(tmp_path: Path):
    from matplotlib.image import imread
    values = {"001199": {"value": 1.0}, "001108": {"value": 2.0}, "001098": {"value": 3.0}}
    shapes = set()
    for name, source in (("a", "Breve"), ("b", "Fonte molto lunga " * 15)):
        metric = SimpleNamespace(id="x", name="Prova", category="numeric", unit="%", source=source)
        maps.render_thematic_map(GEO, metric, values, tmp_path / f"{name}.png", "png", [])
        shapes.add(imread(tmp_path / f"{name}.png").shape)
    assert len(shapes) == 1
