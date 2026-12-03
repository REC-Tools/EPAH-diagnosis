"""H05 with 25/27 municipalities flows through atlas, review, hub, sheets and dashboard."""
from __future__ import annotations

import json

from epah_diagnosis import synthetic_example_v0_4 as example

GAPS = {"001026", "001027"}


def test_numeric_series_with_two_gaps_builds_every_output(tmp_path, monkeypatch):
    original = example._inputs

    def with_partial_h05(directory):
        registry, geometry, metrics, payload = original(directory)
        for indicator in payload["indicators"]:
            if indicator["id"] == "H05":
                indicator.update(available=True, count=25, years=["2026-12-03"],
                                 evidence="technical_synthetic_only")
        for index, town in enumerate(payload["municipalities"]):
            if town["code"] not in GAPS:
                town["values"]["H05"] = {"value": float(index), "year": "2026-12-03",
                                         "numerator": str(index), "denominator": "100",
                                         "universe": "valid_residential_ape_certificates"}
        return registry, geometry, metrics, payload

    monkeypatch.setattr(example, "_inputs", with_partial_h05)
    out = example.build(tmp_path / "esempio")
    atlas = json.loads((out / "hub" / "atlas" / "atlas_data.json").read_text(encoding="utf-8"))
    policy = atlas["distribution_policy"]["chart_profiles"]["H05"]
    assert policy["municipalities_with_value"] == 25
    assert set(policy["missing_municipalities"]) == GAPS
    assert "dato mancante" in (out / "hub" / "atlas" / "charts" / "H05_distribution.svg").read_text()
    assert "Dato mancante (2)" in (out / "hub" / "atlas" / "charts" / "H05_map.svg").read_text()
    assert (out / "comuni" / "index.html").is_file()
    assert json.loads((out / "qa" / "hub.json").read_text(encoding="utf-8"))
