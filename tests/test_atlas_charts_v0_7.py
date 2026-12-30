"""Map and dot chart drawn in the atlas page."""
from __future__ import annotations

import json
import re

import pytest

from epah_diagnosis import (atlas_accessibility_v0_4 as accessibility, atlas_charts_v0_7 as charts,
                            brand_v0_5 as brand, unioni_v0_6 as unioni, visual_atlas_v0_3 as atlas)
from epah_diagnosis.map_boundaries_v0_6 import ASSET
from epah_diagnosis.thematic_map_labels_v0_4 import select_map_labels
from test_municipal_dashboard_v0_5 import _snapshot

GEOGRAPHY = json.loads(ASSET.read_text(encoding="utf-8"))
CODES = {f["properties"]["municipality_code"] for f in GEOGRAPHY["features"]}


def _page(enti=None, payload=None) -> tuple[str, str]:
    before = accessibility.enhance_atlas_html(atlas._atlas_html(payload or _snapshot(27)))
    note = '<p id="source-note" class="note"></p>'  # the v0.4 page adds the editorial note here
    before = before.replace(note, note + '<p id="editorial-note" class="note"></p>')
    return before, charts.add_charts(before, GEOGRAPHY, select_map_labels(GEOGRAPHY), enti)


def _json(page: str, name: str) -> str:
    return re.search(rf'<script type="application/json" id="{name}">(.*?)</script>', page, re.S)[1]


def test_drawing_has_every_comune_and_the_colours_of_the_downloads():
    data = charts.drawing(GEOGRAPHY, select_map_labels(GEOGRAPHY), unioni.for_codes(sorted(CODES)))
    assert set(data["comuni"]) == CODES == set(data["enti"])
    assert all(line.startswith("M") and line.endswith("Z") for line in data["comuni"].values())
    assert data["scala"] == list(brand.SEQUENTIAL)
    assert len(data["nomi"]) == 5
    _, _, width, height = map(float, data["vista"].split())
    for name, x, y in data["nomi"]:
        assert 0 < x < width and 0 < y < height, name


def test_page_replaces_the_images_and_leaves_the_values_alone():
    before, after = _page()
    assert _json(after, "data") == _json(before, "data")
    assert "createElement('img')" not in after and 'id="mappa"' in after and 'id="punti"' in after
    assert "a.href='charts/'+item.id+'_'+kind+'.'+f" in after  # PNG and SVG stay available
    assert "innerHTML" not in after and "http://" not in after.replace("http://www.w3.org/2000/svg", "")
    assert json.loads(_json(after, "disegno"))["enti"] == {}  # no Unioni for other codes


def test_unione_is_written_for_the_chosen_comune_and_never_outlined():
    # Maintainer decision (2026-12-29): the outlines were misleading over the colours of an indicator.
    _, page = _page(unioni.for_codes(sorted(CODES)))
    assert set(json.loads(_json(page, "disegno"))) == {
        "vista", "comuni", "enti", "nomi", "scala", "snai", "categorie", "frasi"}
    assert "disegno.enti[code]" in page and "Confini delle" not in page


def test_unione_menu_greys_the_others_without_touching_values():
    _, page = _page(unioni.for_codes(sorted(CODES)))
    assert '<label for="scelta-unione">' in page and '<option value="">Nessuna</option>' in page
    assert "$('unione').classList.toggle('hidden',!unioni.length)" in page  # no register, no menu
    assert charts.OUTSIDE not in brand.SEQUENTIAL and f"'{charts.OUTSIDE}','Altri Comuni'" in page
    greys = charts._SCRIPT[charts._SCRIPT.index("function sfuma("):charts._SCRIPT.index("// The text above")]
    assert "valori" not in greys and "median" not in greys


def test_chart_never_sorts_by_value():
    script = charts._SCRIPT
    assert script.count(".sort(") == 1 and "const unioni=[...new Set(Object.values(disegno.enti))]" in script  # names only
    assert "for(const r of data.municipalities){const riga=" in script
    assert "dato mancante" in script


def test_hostile_ente_cannot_close_the_drawing_script():
    _, after = _page({code: "</script><script>alert(1)</script>" for code in CODES})
    assert "<script>alert(1)" not in after


def test_changed_template_is_refused():
    before, after = _page()
    with pytest.raises(ValueError):
        charts.add_charts(after, GEOGRAPHY, [], None)


def test_plain_sentence_comes_first_and_definition_opens_for_print():
    _, page = _page()
    assert page.index('id="frase"') < page.index('id="source-note"') < page.index('<details id="definizione">')
    assert page.index('<details id="definizione">') < page.index('id="indicator-note"') < page.index('id="editorial-note"')
    assert "addEventListener('beforeprint'" in page
    assert json.loads(_json(page, "disegno"))["frasi"]["APE_A"]["misura"]
