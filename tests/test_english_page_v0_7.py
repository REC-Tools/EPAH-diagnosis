"""English page of the site."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from epah_diagnosis import english_page_v0_7 as english, frasi_indicatori_v0_7 as frasi, pages_site_v0_5 as site
from test_site_home_v0_7 import _prepare, _real_run

ROOT = Path(__file__).resolve().parents[1]


def _data(page: str) -> dict:
    return json.loads(page.split('id="data">', 1)[1].split('</', 1)[0])  # the data never contain '<'


def test_every_atlas_indicator_is_translated():
    registry = json.loads((ROOT / "config" / "atlas_indicators.json").read_text(encoding="utf-8"))
    words = english.texts()
    assert set(words["indicators"]) == {item["id"] for item in registry["indicatori"]} == set(frasi.load())
    for name, item in words["indicators"].items():
        assert set(item) == {"name", "unit", "measures", "does_not_say"} and all(item.values()), name
        assert not any(w in " ".join(item.values()).lower() for w in ("energy poverty", "vulnerab", "priorit")), name
    # Percentages and categories stay such in both languages.
    for item in registry["indicatori"]:
        unit = words["indicators"][item["id"]]["unit"]
        assert item["unita"].startswith("%") == unit.startswith("%"), item["id"]
        assert (item["tipo"] == "categorical") == (unit == "category"), item["id"]


def test_page_keeps_the_values_and_the_istat_order(tmp_path):
    out = _prepare(tmp_path, _real_run(tmp_path))
    page, atlas = (out / english.PAGE).read_text(encoding="utf-8"), json.loads(
        (out / "atlas" / "atlas_data.json").read_text(encoding="utf-8"))
    content = _data(page)
    codes = [town["code"] for town in content["municipalities"]]
    assert codes == sorted(codes) and len(codes) == len(atlas["municipalities"])
    original = {town["code"]: town["values"] for town in atlas["municipalities"]}
    for town in content["municipalities"]:
        for key, value in original[town["code"]].items():
            assert (value or {}).get("value") == town["values"].get(key, {}).get("value")
    assert '<html lang="en">' in page and f'<div id="{site.BANNER_ID}" lang="it">' in page
    assert "Technical draft: the data are not scientifically validated" in page
    assert re.search(r'href="english.html"[^>]* aria-current="page"', page) and "noindex" in page


def test_untranslated_indicator_stays_in_italian_and_scripts_cannot_be_closed():
    payload = {"indicators": [{"id": "nuovo", "name": "</script><b>", "unit": "%", "family": "Clima",
                               "source": "ISTAT · epah fonti x · anteprima x-1", "available": True}],
               "municipalities": [{"code": "001007", "name": "Alpette", "values": {"nuovo": None}}]}
    item = english.data(payload, english.texts(), set())["indicators"][0]
    assert item["translated"] is False and item["name"] == "</script><b>" and item["source"] == "ISTAT"


def test_missing_texts_are_empty_and_another_schema_is_refused(tmp_path):
    assert english.texts(tmp_path / "manca.json")["indicators"] == {}
    (tmp_path / "x.json").write_text('{"schema_version": "9"}')
    with pytest.raises(ValueError):
        english.texts(tmp_path / "x.json")
