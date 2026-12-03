"""Synthetic regressions for the APE -> H05 bridge (no network)."""
from __future__ import annotations

from datetime import datetime, timezone
import csv
import json
from pathlib import Path

import pytest

from epah_diagnosis import ape_fg_bridge_v0_5 as bridge
from epah_diagnosis import open_energy_intake as intake
from epah_diagnosis import visual_atlas_v0_4 as atlas

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/municipalities.csv"
CLOCK = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)


def municipalities():
    with REGISTRY.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def ape_payload(skip_last=False):
    records, n = [], 0
    for index, row in enumerate(municipalities()):
        if skip_last and index == 26:
            continue
        for cls in ("G", "F", "E", "C"):
            n += 1
            records.append({"internalId": f"{n:024x}", "id_certificato": f"S-{n}",
                            "desc_comune": row["municipality"], "codice_comune_catastale": f"A{index:03d}",
                            "flg_residenziale": "S", "classe_energetica": cls, "flg_attivo": 1,
                            "data_invio_file": "/Date(1735686000000+0120)/",
                            "data_scadenza": "/Date(2051218800000+0120)/"})
        n += 1   # one non-residential certificate, must be excluded
        records.append({**records[-1], "internalId": f"{n:024x}", "id_certificato": f"S-{n}",
                        "flg_residenziale": "N", "classe_energetica": "G"})
    return json.dumps({"d": {"__count": str(len(records)), "results": records}}).encode()


def fetcher(payload):
    def fetch(url):
        if "metadataapi" in url:
            code = intake.SOURCE_CODES["ape"]
            return json.dumps({"dataset": {"code": code, "datasetId": int(code.rsplit("_", 1)[1])},
                               "visibility": "public", "license": "CC BY 4.0",
                               "opendata": {"isOpendata": True},
                               "components": [{"name": f} for f in sorted(intake.FIELDS["ape"] - {"internalId"})]}).encode()
        return payload
    return fetch


def test_bridge_builds_an_h05_package_the_atlas_accepts(tmp_path):
    out = tmp_path / "ape-fg"
    summary = bridge.build(out, fetch=fetcher(ape_payload()), now=CLOCK)
    assert summary["result"] == "h05_preview_ready" and summary["total_certificates"] == 27 * 4
    assert summary["weighted_share_pct"] == "50.00"           # F and G out of G, F, E, C
    registry = {r["istat_code"]: r["municipality"] for r in municipalities()}
    values, receipt = atlas.load_housing(out / "h05", "H05", registry, REGISTRY)
    assert len(values) == 27 and all(v["value"] == 50.0 for v in values.values())
    manifest = json.loads((out / "h05" / "manifest.json").read_text())
    assert manifest["original_export_sha256"] == bridge._prepare_module().sha256(out / "acquisizione" / "run.json")


def test_missing_municipality_becomes_an_explicit_gap_not_a_zero(tmp_path):
    out = tmp_path / "ape-fg"
    summary = bridge.build(out, fetch=fetcher(ape_payload(skip_last=True)), now=CLOCK)
    assert summary["result"] == "h05_preview_ready_partial" and summary["coverage"] == "26/27"
    assert len(summary["municipalities_without_eligible_certificates"]) == 1
    registry = {r["istat_code"]: r["municipality"] for r in municipalities()}
    last = sorted(registry)[-1]
    rows = list(csv.DictReader((out / "h05" / "h05_ape_fg_preview.csv").open(encoding="utf-8")))
    gap = next(r for r in rows if r["municipality_code"] == last)
    assert (gap["numerator"], gap["denominator"], gap["value_pct"]) == ("", "0", "")
    values, _ = atlas.load_housing(out / "h05", "H05", registry, REGISTRY)
    assert len(values) == 26 and last not in values
    qa = json.loads((out / "h05" / "qa.json").read_text())["qa"]
    assert qa["missing_municipalities"] == [last] and qa["total_denominator"] == 26 * 4
    assert [p.name for p in tmp_path.iterdir()] == ["ape-fg"]


def test_no_certificates_anywhere_still_stops(tmp_path, monkeypatch):
    out = tmp_path / "ape-fg"
    payload = json.dumps({"d": {"__count": "0", "results": []}}).encode()
    with pytest.raises((ValueError, RuntimeError)):
        bridge.build(out, fetch=fetcher(payload), now=CLOCK)
    assert not (out / "h05").exists()


def test_install_only_into_an_empty_slot(tmp_path):
    out = tmp_path / "ape-fg"
    bridge.build(out, fetch=fetcher(ape_payload()), now=CLOCK)
    slot = tmp_path / "dati" / "h05"
    slot.mkdir(parents=True)
    bridge.install(out / "h05", slot)
    assert {p.name for p in slot.iterdir()} == {"h05_ape_fg_preview.csv", "qa.json", "manifest.json"}
    with pytest.raises(FileExistsError):
        bridge.install(out / "h05", slot)


def test_offline_reuse_of_existing_acquisition(tmp_path):
    first = tmp_path / "first"
    bridge.build(first, fetch=fetcher(ape_payload()), now=CLOCK)
    second = tmp_path / "second"
    bridge.build(second, ape_run=first / "acquisizione")
    assert (second / "h05" / "h05_ape_fg_preview.csv").read_bytes() == (
        first / "h05" / "h05_ape_fg_preview.csv").read_bytes()
