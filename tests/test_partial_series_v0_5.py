"""H05 with 25/27 municipalities flows through atlas, review, hub, sheets and dashboard.

The default synthetic example leaves two fictional Comuni without H05, as Levone
and Locana in the real data: every output must say "dato mancante", never zero.
"""
from __future__ import annotations

import csv
import json

from pypdf import PdfReader

from epah_diagnosis import synthetic_example_v0_4 as example

GAPS = set(example.MISSING_CODES)


def test_default_example_shows_missing_values_as_missing_in_every_output(tmp_path):
    assert example.PARTIAL_INDICATOR == "H05" and GAPS == {"001026", "001027"}
    out = example.build(tmp_path / "esempio")

    # Atlas: distribution policy, chart and map.
    atlas = json.loads((out / "hub" / "atlas" / "atlas_data.json").read_text(encoding="utf-8"))
    policy = atlas["distribution_policy"]["chart_profiles"]["H05"]
    assert policy["municipalities_with_value"] == 25
    assert set(policy["missing_municipalities"]) == GAPS
    assert "dato mancante" in (out / "hub" / "atlas" / "charts" / "H05_distribution.svg").read_text()
    assert "Dato mancante (2)" in (out / "hub" / "atlas" / "charts" / "H05_map.svg").read_text()

    # Observations CSV: empty value with a reason, never 0.
    with (out / "hub" / "review" / "observations.csv").open(encoding="utf-8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["indicator_id"] == "H05"]
    assert len(rows) == 27
    for row in rows:
        if row["municipality_code"] in GAPS:
            assert row["value"] == "" and row["numerator"] == "" and row["missing_reason"]
        else:
            assert row["value"] != "" and row["missing_reason"] == ""

    # PDF sheet of a missing Comune: "Dato mancante", comparison on the 25 Comuni with a value.
    text = "".join(page.extract_text() for page in PdfReader(out / "hub/sheets/pdf/001026.pdf").pages)
    h05 = text[text.index("APE residenziali validi in classe F/G"):][:120]
    assert "Dato mancante" in h05 and "(25 Comuni)" in h05
    assert "0,0 %" not in h05.split("(25 Comuni)")[0].split("Dato mancante")[0]

    # Per-Comune dashboard: the missing Comuni carry no H05 value at all (shown as "dato mancante").
    html = (out / "comuni" / "index.html").read_text(encoding="utf-8")
    assert "Dato mancante per questo Comune" in html
    decoder = json.JSONDecoder()
    for code in ("001025", *sorted(GAPS)):
        start = html.rindex("{", 0, html.index(f'"code": "{code}"'))
        town, _ = decoder.raw_decode(html, start)
        assert town["code"] == code
        assert ("H05" in town["values"]) is (code not in GAPS)

    # Receipt: H05 is available (25 values), not pending.
    receipt = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert "H05" in receipt["indicators_available"]
    assert json.loads((out / "qa" / "hub.json").read_text(encoding="utf-8"))
