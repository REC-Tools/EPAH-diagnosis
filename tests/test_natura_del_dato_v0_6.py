"""Nature and spatial detail of every indicator: declared, documented and shown."""
from __future__ import annotations

import json
import re

import pytest

from epah_diagnosis import atlas_registry_v0_6 as registry
from epah_diagnosis import sheet_text_v0_6 as text
from epah_diagnosis.atlas_observations_v0_4 import _sha, build
from test_atlas_observations_v0_4 import inputs


def test_document_table_matches_the_registry():
    page = (registry.REGISTRY_PATH.parents[1] / "docs/v0_6_natura_del_dato.md").read_text(encoding="utf-8")
    rows = {m[1]: (m[2], m[3]) for m in re.finditer(r"\| .*\(`([^`]+)`\) \| ([^|]+) \| ([^|]+) \| [^|]+ \|", page)}
    assert rows == {item["id"]: (item["natura"], item["dettaglio"]) for item in registry.load()}


def test_grid_series_say_how_many_values_are_different():
    row = {"data_nature": "stima", "spatial_detail": "cella di griglia"}
    assert text.nature_text(row, {"values": ["1.0", "1.0", "2.0"]}) == (
        "stima, cella di griglia (2 valori diversi per 3 Comuni)")
    assert text.nature_text(row, {"values": []}) == "stima, cella di griglia"
    assert text.nature_text({"data_nature": "misura", "spatial_detail": "Comune"}, {"values": ["1"]}) == "misura, Comune"
    assert text.nature_text({}) == ""


def test_sheet_sources_and_csv_carry_the_two_fields(tmp_path):
    atlas, registry_csv, payload, save = inputs(tmp_path)
    payload["indicators"][0].update(data_nature="stima", spatial_detail="Comune")
    save()
    build(atlas, registry_csv, tmp_path / "out")
    import csv
    with (tmp_path / "out/observations.csv").open(encoding="utf-8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["indicator_id"] == payload["indicators"][0]["id"]]
    assert {(r["data_nature"], r["spatial_detail"]) for r in rows} == {("stima", "Comune")}
    assert "Dato: stima, Comune." in text.source_pages(rows[:1], {})[0][0][1]


def test_current_atlas_without_the_fields_stops(tmp_path):
    from epah_diagnosis import synthetic_example_v0_4 as example
    registry_csv, _, _, payload = example._inputs(tmp_path / "inputs")
    from epah_diagnosis.editorial_catalog_v0_4 import annotate_v04
    payload["indicators"] = annotate_v04(payload["indicators"])
    payload["schema_version"] = "0.4-technical-atlas"
    del payload["indicators"][3]["spatial_detail"]
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps(payload), encoding="utf-8")
    (atlas / "atlas_manifest.json").write_text(json.dumps({
        "status": "technical_draft_do_not_publish", "publication_allowed": False, "scientific_approval": False,
        "registry_sha256": _sha(registry_csv), "municipalities": 27, "indicator_slots": 16, "input_evidence": {},
        "indicators_available": [m["id"] for m in payload["indicators"] if m["available"]],
        "indicators_pending": [m["id"] for m in payload["indicators"] if not m["available"]],
        "output_sha256": {"atlas_data.json": _sha(atlas / "atlas_data.json")}}), encoding="utf-8")
    with pytest.raises(ValueError, match="heating_degree_days: natura del dato"):
        build(atlas, registry_csv, tmp_path / "out")
