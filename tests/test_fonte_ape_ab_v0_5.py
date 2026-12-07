"""Synthetic regressions for `epah fonti ape-ab` (no network, no real data)."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from epah_diagnosis import fonte_ape_ab_v0_5 as ape_ab
from epah_diagnosis import fonti_registry_v0_5 as fonti
from epah_diagnosis import open_energy_intake as intake
from epah_diagnosis.online_previews_v0_5 import load_previews

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/municipalities.csv"
CLOCK = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)


def municipalities():
    with REGISTRY.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def ape_payload(skip=(), classes=("A1", "B", "C", "F")):
    """Synthetic OData page: per Comune the given classes plus one excluded nonresidential A4."""
    records, n = [], 0
    for index, row in enumerate(municipalities()):
        if index in skip:
            continue
        for cls in classes:
            n += 1
            records.append({"internalId": f"{n:024x}", "id_certificato": f"S-{n}",
                            "desc_comune": row["municipality"], "codice_comune_catastale": f"A{index:03d}",
                            "flg_residenziale": "S", "classe_energetica": cls, "flg_attivo": 1,
                            "data_invio_file": "/Date(1735686000000+0120)/",
                            "data_scadenza": "/Date(2051218800000+0120)/"})
        n += 1
        records.append({**records[-1], "internalId": f"{n:024x}", "id_certificato": f"S-{n}",
                        "flg_residenziale": "N", "classe_energetica": "A4"})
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


def no_network(url):
    raise AssertionError(f"rete non attesa: {url}")


def rows(folder):
    with (folder / ape_ab.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_download_gives_both_shares_and_missing_is_not_zero(tmp_path):
    fonti_dir = tmp_path / "fonti"
    folder = fonti_dir / "ape-ab-20261203-110000"
    manifest = ape_ab.build(folder, download=True, fonti_dir=fonti_dir, registry_path=REGISTRY,
                            fetch=fetcher(ape_payload(skip=(25, 26))), now=CLOCK)
    assert manifest["origin"] == "download" and manifest["coverage"] == "25/27"
    assert manifest["status"] == "technical_draft_do_not_publish" and manifest["publication_allowed"] is False
    assert manifest["residential_filter_verified"] is False and len(manifest["municipalities_without_eligible_certificates"]) == 2
    assert "solo A4-A1" in manifest["epah_indicator"]["decision"] and manifest["preview"]["complete"] is True
    assert set(manifest["raw_sha256"]) == {"run.json", "coverage.csv", "qa.json", "ape_classi_normalizzate.csv"}
    table = rows(folder)
    assert len(table) == 27
    codes = sorted(r["istat_code"].zfill(6) for r in municipalities())
    first, gap = table[codes[0]], table[sorted(codes)[-1]]
    # A1, B, C, F residential; the nonresidential A4 is excluded by the eligibility filter.
    assert (first["APE_A_valore"], first["APE_A_dettaglio"]) == ("25,0 %", "1 su 4 APE validi")
    assert (first["APE_AB_valore"], first["APE_AB_dettaglio"]) == ("50,0 %", "2 su 4 APE validi")
    assert first["APE_A_anno"] == manifest["reference_date"] and first["APE_A_segnala"] == "False"
    assert (first["ape_validi"], first["ape_a4_a1"], first["ape_a4_b"]) == ("4", "1", "2")
    missing = [r for r in table.values() if r["APE_A_valore"] == ""]
    assert len(missing) == 2
    for row in missing:
        assert row["APE_AB_valore"] == "" and row["APE_A_segnala"] == "True" and "non vale zero" in row["APE_A_nota"]
        assert row["ape_validi"] == ""
    assert gap in missing


def test_dashboard_shows_both_items_and_note_states_the_decision(tmp_path):
    fonti_dir = tmp_path / "fonti"
    ape_ab.build(fonti_dir / "ape-ab-20261203-110000", download=True, fonti_dir=fonti_dir,
                 registry_path=REGISTRY, fetch=fetcher(ape_payload()), now=CLOCK)
    previews = load_previews(fonti_dir, decisions_path=None)  # no decision register applied
    code = sorted(r["istat_code"].zfill(6) for r in municipalities())[0]
    items = {item["id"]: item for item in previews["by_code"][code]}
    assert set(items) == {"APE_A", "APE_AB"}
    assert items["APE_A"]["value"] == "25,0 %" and "esclusa" in items["APE_A"]["note"]
    assert items["APE_AB"]["value"] == "50,0 %" and "inclusa" in items["APE_AB"]["note"]
    assert "non abitazioni" in items["APE_AB"]["note"]
    for note in (items["APE_A"]["note"], items["APE_AB"]["note"]):
        assert "solo la quota A4–A1" in note and "2026-12-07" in note and "Decisione aperta" not in note
    assert "approval" not in items["APE_A"]
    # A register like the repository one (2026-12-07): only A4-A1 approved, class B excluded.
    # Synthetic, so later decisions recorded by the maintainer do not change this test.
    from epah_diagnosis import decisioni_indicatori_v0_5 as dec
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "status": "technical_draft",
                                    "scientific_approval": False, "decisioni": [{
        "indicatore": "ape-ab", "decisione": "approvato", "scelta": "solo A4–A1 (classe B esclusa)",
        "voci_approvate": ["APE_A"], "atlante": True, "approvato_da": "Persona di prova",
        "ruolo": "manutentore", "data": "2026-12-07", "origine": "chat", "dati_verificati": None,
        "note": "", "limiti_aperti": []}]}, ensure_ascii=False), encoding="utf-8")
    approved = load_previews(fonti_dir, decisions_path=register)["by_code"][code]
    assert [item["id"] for item in approved] == ["APE_A"]
    assert approved[0]["approval"].startswith("Approvato da manutentore il 2026-12-07")


def test_reuses_newest_ape_fg_snapshot_without_network(tmp_path):
    fonti_dir = tmp_path / "fonti"
    old = fonti_dir / "ape-fg-20261101-100000" / "acquisizione"
    new = fonti_dir / "ape-fg-20261203-100000" / "acquisizione"
    intake.acquire("ape", REGISTRY, old, fetch=fetcher(ape_payload(classes=("G", "F"))),
                   now=datetime(2026, 11, 1, 10, tzinfo=timezone.utc))
    intake.acquire("ape", REGISTRY, new, fetch=fetcher(ape_payload()), now=CLOCK)
    (fonti_dir / "ape-acquisizione-20261204-100000").mkdir()   # interrupted, no run.json: ignored
    assert ape_ab.find_snapshot(fonti_dir) == new
    folder = fonti_dir / "ape-ab-20261204-110000"
    manifest = ape_ab.build(folder, fonti_dir=fonti_dir, registry_path=REGISTRY, fetch=no_network, now=CLOCK)
    assert manifest["origin"] == "acquisizione_esistente" and manifest["ape_run"] == "acquisizione"
    assert manifest["coverage"] == "27/27" and rows(folder)[sorted(rows(folder))[0]]["APE_AB_valore"] == "50,0 %"
    # --run accepts the ape-fg package folder too.
    other = ape_ab.build(tmp_path / "ape-ab-x", run=old.parent, registry_path=REGISTRY, fetch=no_network, now=CLOCK)
    assert other["origin"] == "acquisizione_indicata"
    assert rows(tmp_path / "ape-ab-x")[sorted(rows(folder))[0]]["APE_AB_valore"] == "0,0 %"


def test_tampered_snapshot_is_blocked(tmp_path, capsys):
    run = tmp_path / "acquisizione"
    intake.acquire("ape", REGISTRY, run, fetch=fetcher(ape_payload()), now=CLOCK)
    text = (run / "coverage.csv").read_text(encoding="utf-8").replace(",4,", ",5,", 1)
    (run / "coverage.csv").write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        ape_ab.main(["--run", str(run), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_no_eligible_certificates_anywhere_is_blocked(tmp_path):
    run = tmp_path / "acquisizione"
    intake.acquire("ape", REGISTRY, run, fetch=fetcher(ape_payload(skip=range(27))), now=CLOCK)
    with pytest.raises(ValueError, match="Nessun Comune"):
        ape_ab.build(tmp_path / "out", run=run, registry_path=REGISTRY, fetch=no_network, now=CLOCK)
    assert not (tmp_path / "out").exists()


def test_command_is_discovered_with_help():
    assert fonti.sources()["ape-ab"] == "fonte_ape_ab_v0_5"
    assert any(line.split()[:3] == ["epah", "fonti", "ape-ab"] and "migliore di B" in line
               for line in fonti.help_lines())
