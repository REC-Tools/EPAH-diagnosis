"""Synthetic tests for `epah fonti affitto` (V05-19 2021 in the atlas, no real data)."""
from __future__ import annotations

import csv
import json

import pytest

from test_rent_decision_v0_5 import decision_inputs  # noqa: F401  (fixture)
from test_rent_preview_v0_5 import pack  # noqa: F401  (fixture used by decision_inputs)

from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonte_affitto_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis.fonti_atlante_v0_6 import atlas_series
from epah_diagnosis.indicator_dashboard_v0_5 import encode


def _setup(decision_inputs, tmp_path):
    path, contract, preview, record = decision_inputs
    decision = tmp_path / "rent_decision.json"
    decision.write_bytes(encode(record))
    snapshot = json.loads((path / "snapshot.json").read_bytes())
    names = {m["istat_code"]: m["municipality"] for m in snapshot["municipalities"]}
    return path, decision, names, record


def test_registered_and_decidable():
    assert registry.sources()["affitto"] == "fonte_affitto_v0_5"
    assert dec.indicators()["affitto"] == "affitto"


def test_preview_reuses_the_approved_calculation_and_keeps_the_six_residuals(decision_inputs, tmp_path):
    path, decision, names, _ = _setup(decision_inputs, tmp_path)
    folder = tmp_path / "fonti" / "affitto-20261214-160000"
    manifest = fonte.run(folder, source_pack=path, decision=decision, municipalities=names)
    assert manifest["coverage"] == "27/27" and manifest["residual_count"] == 6
    assert manifest["decision"]["decided_on"] == "2026-11-24" and manifest["publication_allowed"] is False
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        rows = {r["codice_istat"]: r for r in csv.DictReader(stream)}
    flagged = {c for c, r in rows.items() if r["quota_affitto_segnala"] == "True"}
    assert flagged == set(fonte_residuals())
    some = next(iter(flagged))
    assert "conservato senza correzione" in rows[some]["quota_affitto_nota"]
    assert rows[some]["quota_affitto_anno"] == "2021"
    assert all(r["quota_affitto_valore"].endswith(" %") for r in rows.values())


def fonte_residuals():
    from epah_diagnosis.rent_preview_v0_5 import EXPECTED_RESIDUALS
    return EXPECTED_RESIDUALS


def test_enters_the_atlas_from_the_original_counts(decision_inputs, tmp_path):
    path, decision, names, _ = _setup(decision_inputs, tmp_path)
    fonti = tmp_path / "fonti"
    fonte.run(fonti / "affitto-20261214-160000", source_pack=path, decision=decision, municipalities=names)
    preview = dec.latest_preview(fonti, "affitto")
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [{
        "indicatore": "affitto", "decisione": "approvato", "scelta": "", "voci_approvate": ["quota_affitto"],
        "atlante": True, "approvato_da": "Persona di prova", "ruolo": "manutentore", "data": "2026-12-14",
        "origine": "comando", "note": "", "limiti_aperti": [],
        "dati_verificati": {"cartella": preview.folder.name, "tabella_sha256": preview.sha256}}]}), encoding="utf-8")
    indicators, values, evidence, _ = atlas_series(fonti, register, names)
    [item] = [i for i in indicators if i["id"] == "quota_affitto"]
    assert item["unit"] == "% delle famiglie (2021)" and item["family"] == "Abitazione" and item["count"] == 27
    assert item["years"] == ["2021"] and evidence["quota_affitto"]["values_from"] == "colonne della tabella"
    rows = {r["codice_istat"]: r for r in preview.rows()}
    code = sorted(names)[0]
    expected = float(rows[code]["famiglie_affitto"]) / float(rows[code]["famiglie_totali"]) * 100
    assert values["quota_affitto"][code]["value"] == pytest.approx(expected)


def test_a_decision_that_no_longer_matches_the_data_stops_the_run(decision_inputs, tmp_path):
    path, decision, names, record = _setup(decision_inputs, tmp_path)
    decision.write_bytes(encode({**record, "evidence_sha256": "0" * 64}))
    with pytest.raises(ValueError):
        fonte.run(tmp_path / "x", source_pack=path, decision=decision, municipalities=names)
    assert not (tmp_path / "x").exists()


def test_missing_pack_explains_how_to_rebuild_it(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--source-pack", str(tmp_path / "nessuno"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert "BLOCKED" in err and "tenure-acquire" in err and "--source-pack" in err


def test_comuni_must_match_the_registry(decision_inputs, tmp_path):
    path, decision, names, _ = _setup(decision_inputs, tmp_path)
    with pytest.raises(ValueError, match="non coincidono"):
        fonte.run(tmp_path / "x", source_pack=path, decision=decision, municipalities=dict(list(names.items())[:26]))
