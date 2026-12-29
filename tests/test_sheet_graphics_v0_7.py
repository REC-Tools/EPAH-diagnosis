"""Dot strip and locator map of the municipal sheets: synthetic values only."""
from __future__ import annotations

from epah_diagnosis import sheet_graphics_v0_7 as graphics
from epah_diagnosis import sheet_text_v0_6 as text
from test_sheet_text_v0_6 import row


def _strip(value, others, **extra):
    per_code = {str(i): [row(value=v, missing="" if v else "no_source_record", **extra)]
                for i, v in enumerate([value, *others])}
    return graphics.strip(per_code["0"][0], text.comparisons(per_code)["x"])


def test_strip_places_values_between_minimum_and_maximum():
    assert _strip("20", ["10", "50"]) == {"dots": [.25, 0, 1], "median": .25, "own": .25}


def test_missing_value_has_no_own_dot_and_is_not_zero():
    data = _strip("", ["10", "50"])
    assert data["own"] is None and data["dots"] == [0, 1]


def test_no_strip_for_categories_or_a_single_value_and_equal_values_sit_in_the_middle():
    assert _strip("A", ["B"], unit="categoria") is None
    assert _strip("5", [""]) is None
    assert _strip("5", ["5"]) == {"dots": [.5, .5], "median": .5, "own": .5}


def test_strips_follow_the_pages_and_order_of_the_values():
    rows = [row(f"i{n}", value=str(n), family="Clima" if n % 2 else "Economia") for n in range(20)]
    summaries = text.comparisons({"a": rows, "b": [{**r, "value": "100"} for r in rows]})
    pages = graphics.strip_pages(rows, summaries)
    assert [len(page) for page in pages] == [len(page) for page in text.value_pages(rows, summaries)] == [14, 6]
    assert pages[0][0] == graphics.strip(rows[0], summaries["i0"])


def test_map_only_for_the_real_27_comuni():
    assert graphics.boundaries({"001001"}) is None
    import json
    codes = {f["properties"]["municipality_code"] for f in
             json.loads(graphics.ASSET.read_text(encoding="utf-8"))["features"]}
    assert len(codes) == 27 and set(graphics.boundaries(codes)) == codes
