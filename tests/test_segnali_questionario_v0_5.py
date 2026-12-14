"""Synthetic regressions for the page "Segnali per il questionario" (atlas/segnali.html)."""
from __future__ import annotations

import csv
import io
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
    assert manifest["no_ranking"] and manifest["no_composite_score"] and not manifest["no_signal_count"]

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


def _read_csv(atlas):
    raw = (atlas / segnali.CSV_FILE).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM: Excel on Windows reads the accents
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))


def test_csv_one_row_per_town_and_indicator_by_istat_code_without_totals(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    path = atlas / "atlas_data.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for town in payload["municipalities"]:
        town["values"]["anziani"]["year"] = "2025"
        if town["code"] == "001001":
            town["values"]["anziani"]["value"] = 10.125
    path.write_text(json.dumps(payload), encoding="utf-8")
    page = segnali.build(atlas, catalog_path=_catalog(tmp_path))
    rows = _read_csv(atlas)

    assert list(rows[0]) == ["codice_istat", "comune", "indicatore_id", "indicatore", "valore", "unita",
                             "periodo", "segnale", "criterio", "origine", "stato"]
    assert [(r["codice_istat"], r["indicatore_id"]) for r in rows] == [
        (f"00100{i}", iid) for i in range(1, 6) for iid in ("anziani", "tempo")]
    assert rows[0]["valore"] == "10,125" and rows[0]["periodo"] == "2025" and rows[0]["segnale"] == "no"
    assert rows[8]["segnale"] == "sì" and rows[8]["criterio"] == "soglia ≥ 40 %"
    missing = next(r for r in rows if r["codice_istat"] == "001002" and r["indicatore_id"] == "tempo")
    assert missing["valore"] == missing["segnale"] == missing["periodo"] == "dato mancante"
    assert {r["stato"] for r in rows} == {"bozza tecnica · technical_draft_do_not_publish"}
    text = page.read_text(encoding="utf-8")
    assert f'href="{segnali.CSV_FILE}"' in text
    assert json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))["csv"] == segnali.CSV_FILE


def test_csv_neutralises_spreadsheet_formulas_but_keeps_negative_numbers(tmp_path):
    atlas = _atlas(tmp_path, {1: (-10.5, 5.0), 2: (20.0, 6.0), 3: (30.0, 15.0), 4: (40.0, 25.0)})
    path = atlas / "atlas_data.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["indicators"][0]["name"] = '=HYPERLINK("x")'
    payload["municipalities"][-1]["name"] = "@SUM(A1)"
    path.write_text(json.dumps(payload), encoding="utf-8")
    segnali.build(atlas, catalog_path=_catalog(tmp_path))
    first = _read_csv(atlas)[0]
    assert first["comune"] == "'@SUM(A1)" and first["indicatore"] == "'=HYPERLINK(\"x\")"
    assert first["valore"] == "-10,5"


def test_foreign_csv_is_not_overwritten(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    (atlas / segnali.CSV_FILE).write_text("mio", encoding="utf-8")
    with pytest.raises(FileExistsError):
        segnali.build(atlas, catalog_path=_catalog(tmp_path))
    assert (atlas / segnali.CSV_FILE).read_text(encoding="utf-8") == "mio"
    assert not (atlas / segnali.PAGE).exists()


def test_page_states_missing_data_and_has_a4_print_layout(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    text = segnali.build(atlas, catalog_path=_catalog(tmp_path)).read_text(encoding="utf-8")
    block = text[text.index('id="non-coperto"'):text.index("</section>", text.index('id="non-coperto"'))]
    assert "Tempo: senza valore per Comune 2 (001002)" in block
    assert "Anziani &lt;65+&gt;: senza valore" not in block
    assert text.count("Altitudine: verso") == 1  # excluded indicators are listed once
    assert "@page{size:A4 landscape" in text and "@media print" in text
    printed = text[text.index('<div class="print-only">'):text.index('id="non-coperto"')]
    assert "BOZZA TECNICA" in printed.split("</thead>")[0]  # repeated on every printed sheet
    assert "non si sommano" in printed.split("</thead>")[0]
    assert printed.index("001001") < printed.index("001005") and "dato mancante" in printed


def test_print_tables_split_many_indicators(tmp_path):
    atlas = _atlas(tmp_path, VALUES)
    path = atlas / "atlas_data.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for n in range(10):
        payload["indicators"].append({"id": f"x{n}", "name": f"Extra {n}", "unit": "%"})
        for i, town in enumerate(payload["municipalities"]):
            town["values"][f"x{n}"] = {"value": float(i)}
    path.write_text(json.dumps(payload), encoding="utf-8")
    versi = _versi(tmp_path, {f"x{n}": {"verso": "higher"} for n in range(10)})
    text = segnali.build(atlas, catalog_path=_catalog(tmp_path), versi_path=versi).read_text(encoding="utf-8")
    assert text.count('<table class="print-table">') == 2  # 12 indicators, 7 per sheet


def test_count_column_keeps_track_without_reordering():
    payload = {"municipalities": [
        {"code": "002", "name": "B", "values": {"X": 9.0, "Y": 1.0}},
        {"code": "001", "name": "A", "values": {"X": 1.0}},
        {"code": "003", "name": "C", "values": {"X": 2.0, "Y": 5.0}},
        {"code": "004", "name": "D", "values": {"X": 3.0, "Y": 6.0}},
        {"code": "005", "name": "E", "values": {"X": 4.0, "Y": 7.0}}],
        "indicators": [{"id": "X", "name": "X", "unit": "%"}, {"id": "Y", "name": "Y", "unit": "%"}]}
    result = segnali.compute(payload, {"X": "higher", "Y": "lower"})
    rows = {r["codice"]: r for r in result["comuni"]}
    assert [r["codice"] for r in result["comuni"]] == ["001", "002", "003", "004", "005"]
    assert (rows["002"]["segnali"], rows["002"]["con_dato"]) == (2, 2)
    assert (rows["001"]["segnali"], rows["001"]["con_dato"]) == (0, 1)  # missing Y is not counted
    page = segnali.render_page(result, identical=[], links={})
    assert segnali.COUNT_HEAD in page and '<td class="count">2 su 2</td>' in page
    assert '<td class="count">0 su 1</td>' in page
