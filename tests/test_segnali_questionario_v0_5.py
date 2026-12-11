"""Synthetic regressions for the page "Segnali per il questionario" (atlas/segnali.html)."""
from __future__ import annotations

import json
import re

import pytest

from epah_diagnosis import segnali_questionario_v0_5 as segnali

LOCAL = re.compile(r"/home/|/Users/|/tmp/|[A-Za-z]:\\\\?Users")


def _catalog(tmp_path):
    path = tmp_path / "indicators.json"
    path.write_text(json.dumps({"indicators": [
        {"id": "anziani", "interpretation_direction": "higher"},
        {"id": "altitudine", "interpretation_direction": "contextual"},
        {"id": "tempo", "interpretation_direction": "higher"},
    ]}), encoding="utf-8")
    return path


def _atlas(tmp_path, values):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    payload = {
        "status": "technical_draft_do_not_publish",
        "identical_numeric_series": [["tempo", "anziani"]],
        "indicators": [{"id": "anziani", "name": "Anziani <65+>", "unit": "%"},
                       {"id": "altitudine", "name": "Altitudine", "unit": "m"},
                       {"id": "tempo", "name": "Tempo", "unit": "min"},
                       {"id": "nuovo", "name": "Senza verso", "unit": "%"}],
        # Deliberately not in ISTAT order: the page must sort by code, never by value.
        "municipalities": [
            {"code": f"00100{i}", "name": f"Comune {i}",
             "values": {"anziani": {"value": a}, "altitudine": {"value": 500.0 + i},
                        "tempo": {"value": t}, "nuovo": {"value": 1.0}}}
            for i, (a, t) in sorted(values.items(), reverse=True)
        ],
    }
    (atlas / "atlas_data.json").write_text(json.dumps(payload), encoding="utf-8")
    return atlas


VALUES = {1: (10.0, 5.0), 2: (20.0, None), 3: (30.0, 15.0), 4: (40.0, 25.0), 5: (50.0, 35.0)}


def test_signals_mark_least_favourable_quarter_only_for_directed_indicators(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    page = segnali.build(atlas, catalog_path=_catalog(tmp_path))
    manifest = json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))

    assert [i["id"] for i in manifest["usati"]] == ["anziani", "tempo"]
    assert {i["id"] for i in manifest["esclusi"]} == {"altitudine", "nuovo"}
    assert manifest["usati"][0]["soglia"] == pytest.approx(40.0)  # Q3 inclusive of 10..50
    codes = [r["codice"] for r in manifest["comuni"]]
    assert codes == sorted(codes)
    flags = {r["codice"]: r["celle"]["anziani"]["segnale"] for r in manifest["comuni"]}
    assert flags == {"001001": False, "001002": False, "001003": False, "001004": True, "001005": True}
    missing = next(r for r in manifest["comuni"] if r["codice"] == "001002")["celle"]["tempo"]
    assert missing == {"valore": None, "segnale": None}
    assert manifest["no_ranking"] and manifest["no_composite_score"] and manifest["no_signal_count"]

    text = page.read_text(encoding="utf-8")
    assert "dato mancante" in text and "Anziani &lt;65+&gt;" in text
    assert "technical_draft_do_not_publish" in text
    assert not re.search(r"(?i)punteggio totale|classifica dei comuni|totale segnali", text)
    assert not LOCAL.search(text)


def test_without_catalog_no_indicator_is_used(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    segnali.build(atlas, catalog_path=tmp_path / "manca.json")
    manifest = json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["usati"] == [] and len(manifest["esclusi"]) == 4
    assert "nessun segnale" in (atlas / segnali.PAGE).read_text(encoding="utf-8")


def test_rebuild_replaces_own_files_but_not_foreign_ones(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    catalog = _catalog(tmp_path)
    segnali.build(atlas, catalog_path=catalog)
    segnali.build(atlas, catalog_path=catalog)
    (atlas / segnali.MANIFEST).write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError):
        segnali.build(atlas, catalog_path=catalog)


def test_rejects_publishable_snapshot(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    data = json.loads((atlas / "atlas_data.json").read_text(encoding="utf-8"))
    data["status"] = "published"
    (atlas / "atlas_data.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        segnali.build(atlas, catalog_path=_catalog(tmp_path))


def _versi(tmp_path, versi):
    path = tmp_path / "versi.json"
    path.write_text(json.dumps({"schema_version": segnali.VERSI_SCHEMA, "deciso_da": "Prova", "data": "2026-12-10",
                                "versi": versi}), encoding="utf-8")
    return path


def _open_source_in_atlas(atlas):
    """The same open-source items the page read from integrativi.json in v0.5, now inside atlas_data.json."""
    path = atlas / "atlas_data.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    values = {"CLASSE_A": {"001001": 1.0, "001002": 2.0, "001003": 3.0, "001004": 4.0, "001005": 5.0},
              "ATA": {"001001": "Sì", "001003": "No"}, "CTX": {"001001": 1.0}}
    for iid, name, unit in (("CLASSE_A", "APE classe A", "%"), ("ATA", "Elenco ATA", "categoria"),
                            ("CTX", "Contesto", "valore")):
        payload["indicators"].append({"id": iid, "name": name, "unit": unit, "origin": "fonte_aperta",
                                      "command": "epah fonti fonte-prova"})
        for town in payload["municipalities"]:
            if town["code"] in values[iid]:
                town["values"][iid] = {"value": values[iid][town["code"]], "year": "2025"}
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_open_source_items_join_with_lower_and_category_directions(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    _open_source_in_atlas(atlas)
    versi = _versi(tmp_path, {"CLASSE_A": {"verso": "lower"}, "nuovo": {"verso": "higher"},
                              "ATA": {"verso": "categoria", "categorie": ["Sì"]}, "CTX": {"verso": "contesto"}})
    page = segnali.build(atlas, catalog_path=_catalog(tmp_path), versi_path=versi)
    manifest = json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))

    used = {i["id"]: i for i in manifest["usati"]}
    assert set(used) == {"anziani", "tempo", "CLASSE_A", "ATA"}
    assert "stesso valore" in next(i["motivo"] for i in manifest["esclusi"] if i["id"] == "nuovo")
    assert used["CLASSE_A"]["soglia"] == pytest.approx(2.0) and used["CLASSE_A"]["fonte_verso"] == "registro dei versi"
    assert used["anziani"]["fonte_verso"] == "catalogo"
    cells = {r["codice"]: r["celle"] for r in manifest["comuni"]}
    assert [cells[c]["CLASSE_A"]["segnale"] for c in sorted(cells)] == [True, True, False, False, False]
    assert cells["001001"]["ATA"] == {"valore": "Sì", "segnale": True}
    assert cells["001003"]["ATA"]["segnale"] is False and cells["001002"]["ATA"]["valore"] is None
    assert "CTX" in {i["id"] for i in manifest["esclusi"]}
    assert manifest["versi_decisi_da"] == "Prova"
    text = page.read_text(encoding="utf-8")
    assert "soglia ≤ 2" in text and "segnale se: Sì" in text and "integrativ" not in text.lower()
    assert used["CLASSE_A"]["origine"] == used["ATA"]["origine"] == "fonte aperta: fonte-prova"
    # A stale integrativi.json of v0.5 is no longer read: atlas_data.json is the single source.
    (atlas / "integrativi.json").write_text(json.dumps({"status": "technical_draft_do_not_publish", "indicatori": [
        {"indicatore": "x", "valori_per_voce": {"ALTRO": {"tipo": "numeric", "valori": {"001001": 9.0}}}}]}))
    segnali.build(atlas, catalog_path=_catalog(tmp_path), versi_path=versi)
    again = json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))
    assert again["usati"] == manifest["usati"] and again["comuni"] == manifest["comuni"]
    assert "ALTRO" not in json.dumps(again)


def test_invalid_direction_register_is_refused(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    with pytest.raises(ValueError):
        segnali.build(atlas, catalog_path=_catalog(tmp_path), versi_path=_versi(tmp_path, {"X": {"verso": "alto"}}))
    with pytest.raises(ValueError):
        segnali.build(atlas, catalog_path=_catalog(tmp_path),
                      versi_path=_versi(tmp_path, {"X": {"verso": "categoria"}}))


def test_repository_direction_register_is_valid():
    versi = segnali.load_versi()
    assert versi["deciso_da"] and versi["versi"]["APE_A"]["verso"] == "lower"
