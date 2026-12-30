"""Synthetic regressions for the per-Comune offline dashboard."""
from __future__ import annotations

import copy
import json
import re

import pytest

from epah_diagnosis import municipal_dashboard_v0_5 as dashboard
from epah_diagnosis import workflow_cli as cli


def _snapshot(count: int = 3) -> dict:
    towns = [{"code": f"001{i:03d}", "name": f"Comune {i}", "values": {
        "A": {"value": float(i), "year": "2024"}}} for i in range(1, count + 1)]
    towns[-1]["values"] = {}  # explicitly missing, not zero
    return {"status": dashboard.STATUS, "publication_allowed": False,
            "scientific_approval": False, "no_composite_score": True,
            "municipality_count": count, "synthetic_fixture": True,
            "indicators": [
                {"id": "A", "name": "Indicatore A", "unit": "%", "family": "Demografia",
                 "source": "SYNTHETIC", "description": "d", "available": True,
                 "count": count - 1, "years": ["2024"],
                 "editorial": {"interpretation_limit": "Non misura la povertà"}},
                {"id": "B", "name": "Indicatore B", "unit": "%", "family": "Edifici",
                 "source": "SYNTHETIC", "description": "d", "available": False,
                 "count": 0, "years": []}],
            "municipalities": towns}


def _embedded(page: str) -> dict:
    match = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
    return json.loads(match.group(1))


def test_render_embeds_values_without_changing_them_or_adding_scores():
    page = dashboard.render(_snapshot())
    data = _embedded(page)
    assert [t["values"] for t in data["municipalities"]] == [
        t["values"] for t in _snapshot()["municipalities"]]
    assert data["status"] == "technical_draft_do_not_publish"
    assert data["municipalities"][-1]["values"] == {}
    assert "BOZZA TECNICA" in page and "non vale zero" in page
    assert not re.search(r"\b(rank|score|punteggio_composito)\b\s*[:=]", page)
    assert "http://" not in page.replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in page


@pytest.mark.parametrize("field,value", [
    ("status", "approved"), ("publication_allowed", True),
    ("scientific_approval", True), ("no_composite_score", False),
    ("municipality_count", 27)])
def test_render_refuses_publishable_scored_or_incomplete_snapshots(field, value):
    payload = _snapshot()
    payload[field] = value
    with pytest.raises(ValueError):
        dashboard.render(payload)


def test_render_refuses_bad_codes_and_unknown_indicator_values():
    payload = _snapshot()
    payload["municipalities"][0]["code"] = "1001"
    with pytest.raises(ValueError):
        dashboard.render(payload)
    payload = _snapshot()
    payload["municipalities"][0]["values"]["Z"] = {"value": 1, "year": "2024"}
    with pytest.raises(ValueError):
        dashboard.render(payload)


def test_hostile_names_cannot_close_the_data_script():
    payload = _snapshot()
    payload["municipalities"][0]["name"] = "</script><script>alert(1)</script>"
    page = dashboard.render(payload)
    assert page.count("</script>") == 2
    assert _embedded(page)["municipalities"][0]["name"] == payload["municipalities"][0]["name"]


def test_build_links_existing_sheets_and_never_overwrites(tmp_path):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps(_snapshot()), encoding="utf-8")
    sheets = tmp_path / "sheets"
    (sheets / "pdf").mkdir(parents=True)
    (sheets / "pdf" / "001001.pdf").write_bytes(b"%PDF-synthetic")
    out = tmp_path / "comuni" / "index.html"
    dashboard.build(atlas, out, sheets)
    towns = _embedded(out.read_text(encoding="utf-8"))["municipalities"]
    assert towns[0]["sheet"] == "../sheets/pdf/001001.pdf"
    assert towns[1]["sheet"] is None
    before = out.read_bytes()
    with pytest.raises(FileExistsError):
        dashboard.build(atlas, out, sheets)
    assert out.read_bytes() == before


def test_cli_builds_and_reports_blocked_destination(tmp_path, capsys):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps(_snapshot()), encoding="utf-8")
    out = tmp_path / "comuni.html"
    assert cli.main(["dashboard", "comuni", "--atlas-dir", str(atlas), "--out", str(out)]) == 0
    assert "NON PUBBLICARE" in capsys.readouterr().out
    with pytest.raises(SystemExit) as error:
        cli.main(["dashboard", "comuni", "--atlas-dir", str(atlas), "--out", str(out)])
    assert error.value.code == 2
    assert "BLOCKED:" in capsys.readouterr().err


def test_cli_blocks_publishable_snapshot(tmp_path, capsys):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    payload = copy.deepcopy(_snapshot())
    payload["publication_allowed"] = True
    (atlas / "atlas_data.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["dashboard", "comuni", "--atlas-dir", str(atlas),
                  "--out", str(tmp_path / "x.html")])
    assert "BLOCKED:" in capsys.readouterr().err
    assert not (tmp_path / "x.html").exists()


def _run(root, name, status):
    run = root / "work" / "runs" / name
    (run / "hub" / "atlas").mkdir(parents=True)
    snapshot = {**_snapshot(), "synthetic_fixture": False}  # stands for a run on real data
    (run / "hub" / "atlas" / "atlas_data.json").write_text(json.dumps(snapshot), encoding="utf-8")
    (run / "run.json").write_text(json.dumps({"status": status}), encoding="utf-8")
    return run


def test_run_targets_pick_latest_successful_run(tmp_path):
    _run(tmp_path, "20261203-090000", "technical_review_incomplete")
    good = _run(tmp_path, "20261203-100000", "technical_review_ready")
    _run(tmp_path, "20261203-110000", "failed")
    atlas, sheets, out = dashboard.run_targets(root=tmp_path)
    assert atlas == good / "hub" / "atlas"
    assert sheets == good / "hub" / "sheets" and out == good / "comuni.html"


def test_run_targets_explain_missing_runs(tmp_path):
    with pytest.raises(FileNotFoundError, match="outputs run"):
        dashboard.run_targets(root=tmp_path)


def test_cli_run_dir_needs_no_other_paths(tmp_path, capsys):
    run = _run(tmp_path, "20261203-100000", "technical_review_incomplete")
    assert cli.main(["dashboard", "comuni", "--run-dir", str(run)]) == 0
    assert (run / "comuni.html").is_file()
    capsys.readouterr()


def test_cli_reports_bad_paths_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["dashboard", "comuni", "--atlas-dir", str(tmp_path / "<run>"),
                  "--out", str(tmp_path / "x.html")])
    assert error.value.code == 2
    assert "BLOCKED: File non trovato" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["dashboard", "comuni", "--atlas-dir", str(tmp_path)])
    assert "--out is required" in capsys.readouterr().err


def test_real_atlas_without_scientific_approval_key_is_accepted():
    payload = _snapshot()
    del payload["scientific_approval"]
    assert "BOZZA TECNICA" in dashboard.render(payload)
    payload["scientific_approval"] = True
    with pytest.raises(ValueError):
        dashboard.render(payload)


def _fonti(tmp_path, *, complete=True, publishable=False):
    fonti = tmp_path / "fonti"
    fam = fonti / "istat-famiglie-20261203-112027"
    fam.mkdir(parents=True)
    (fam / "manifest.json").write_text(json.dumps({
        "status": dashboard.STATUS, "publication_allowed": publishable,
        "coverage": "27/27" if complete else "26/27", "reference_year": "2024"}), encoding="utf-8")
    (fam / "famiglie_per_comune.csv").write_text(
        "codice_istat,comune,anno,famiglie_totali,famiglie_1_componente,famiglie_5_e_piu_componenti,"
        "quota_1_componente_pct,quota_5_e_piu_pct,denominatore_piccolo,zeri_ricostruiti,stato\n"
        "001001,Comune 1,2024,42,38,0,90.5,0.0,True,N5 N6_GE,x\n", encoding="utf-8")
    gas = fonti / "gas-20261203-114924"
    gas.mkdir()
    (gas / "manifest.json").write_text(json.dumps({
        "status": dashboard.STATUS, "publication_allowed": False, "year": "2025",
        "network_counts": {"comune_non_in_gas_secondo_la_fonte": 1}}), encoding="utf-8")
    (gas / "gas_per_comune.csv").write_text(
        "codice_istat,comune,anno,rete_gas,distributori,anno_distributore,citygate_snam,consumo_domestico,"
        "stato_consumo_domestico,famiglie,anno_famiglie,consumo_domestico_per_famiglia,unita_da_verificare,stato\n"
        "001001,Comune 1,2025,comune_non_in_gas_secondo_la_fonte,,,,0,source_zero,42,2024,,True,x\n",
        encoding="utf-8")
    return fonti


def test_online_previews_are_embedded_separately_from_atlas_values(tmp_path):
    from epah_diagnosis.online_previews_v0_5 import load_previews
    previews = load_previews(_fonti(tmp_path))
    data = _embedded(dashboard.render(_snapshot(), previews=previews))
    items = {i["id"]: i for i in data["previews"]["by_code"]["001001"]}
    assert items["H32_1"]["value"] == "90,5 %" and items["H32_1"]["flag"] is True
    assert "anziani" in items["H32_1"]["note"] and "N5 N6_GE" in items["H32_5"]["note"]
    assert items["H12"]["value"] == "Comune non in gas"
    assert items["H06_gas"]["value"] == "0" and "verificare" in items["H06_gas"]["note"]
    assert [s["folder"] for s in data["previews"]["sources"]] == [
        "istat-famiglie-20261203-112027", "gas-20261203-114924"]
    assert data["municipalities"][0]["values"] == _snapshot()["municipalities"][0]["values"]


def test_incomplete_or_publishable_preview_runs_are_ignored(tmp_path):
    from epah_diagnosis.online_previews_v0_5 import load_previews
    previews = load_previews(_fonti(tmp_path / "a", complete=False))
    assert [s["folder"] for s in previews["sources"]] == ["gas-20261203-114924"]
    previews = load_previews(_fonti(tmp_path / "b", publishable=True))
    assert [s["folder"] for s in previews["sources"]] == ["gas-20261203-114924"]
    assert load_previews(tmp_path / "absent") is None


def test_cli_can_skip_previews(tmp_path, capsys):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps(_snapshot()), encoding="utf-8")
    fonti = _fonti(tmp_path)
    with_previews, without = tmp_path / "a.html", tmp_path / "b.html"
    assert cli.main(["dashboard", "comuni", "--atlas-dir", str(atlas), "--out", str(with_previews),
                     "--fonti-dir", str(fonti)]) == 0
    assert cli.main(["dashboard", "comuni", "--atlas-dir", str(atlas), "--out", str(without),
                     "--fonti-dir", str(fonti), "--senza-anteprime"]) == 0
    capsys.readouterr()
    assert _embedded(with_previews.read_text(encoding="utf-8"))["previews"] is not None
    assert _embedded(without.read_text(encoding="utf-8"))["previews"] is None


def test_default_page_name_never_overwrites_earlier_pages(tmp_path, capsys):
    run = _run(tmp_path, "20261203-100000", "technical_review_incomplete")
    for expected in ("comuni.html", "comuni-2.html", "comuni-3.html"):
        assert cli.main(["dashboard", "comuni", "--run-dir", str(run), "--senza-anteprime"]) == 0
        assert (run / expected).is_file()
    capsys.readouterr()
    assert dashboard.next_free(run / "nuova.html") == run / "nuova.html"


def test_charts_use_shared_brand_palette_only():
    from epah_diagnosis import brand_v0_5 as brand
    page = dashboard.render(_snapshot())
    for old in ("#0b6e8a", "#9aa7b2", "#a66a2c", "#8a3b12", "#f0b429", "#17324d", "#d5dde4"):
        assert old not in page.lower()
    for token in dashboard._PALETTE:
        assert token not in page
    for colour in (brand.BLUE, brand.NAVY, brand.LINE, brand.AMBER):
        assert colour in page
    assert f"--sel:{brand.BLUE}" in page and f"--med:{brand.NAVY}" in page
    # marks are styled by class, not by hard-coded attributes
    assert "fill:'#" not in page and "stroke:'#" not in page


def test_strip_has_tooltip_keyboard_and_text_for_missing_values():
    page = dashboard.render(_snapshot())
    assert "role','tooltip'" in page or 'id="tip" role="tooltip"' in page
    assert "pointermove" in page and "keydown" in page and "'focus'" in page
    assert "const MISSING='dato mancante'" in page
    assert "tabindex:0" in page
    assert "ordine di codice ISTAT" in page
    # selected dot r=7 (14px) and other dots r=4 (8px) stay >= 8px
    assert "r:7,class:'own'" in page and "r:4,class:'dot'" in page
    assert "@media print" in page and "#tip{display:none!important}" in page


def test_preview_missing_value_is_text_not_zero_and_warnings_use_amber_flag():
    page = dashboard.render(_snapshot())
    assert "el('p','missing',MISSING)" in page
    assert "'ctx flag'" in page
    assert ".ctx.flag{border-left:4px solid #F9AD32" in page


def test_print_keeps_group_headings_with_their_first_cards():
    printed = dashboard.render(_snapshot()).partition("@media print{")[2].partition("\n")[0]
    assert "h2{break-after:avoid}" in printed


def test_themes_fold_on_phones_and_all_print():
    page = dashboard.render(_snapshot())
    assert "(!stretto.matches||n===0)" in page and 'id="temi"' in page
    assert "addEventListener('beforeprint'" in page and "addEventListener('afterprint'" in page
    assert "details:not(.tema){display:none}" in page


def test_page_shows_no_internal_label_to_the_reader():
    page = dashboard.render(_snapshot())
    text = page[:page.index('<script id="data"')]  # what is written in the page, before data and code
    assert text.count("<script") == 0 and "</main>" in text
    assert "technical_draft" not in text and "epah fonti" not in text and "snapshot" not in text


def test_two_comuni_side_by_side_without_a_winner():
    page = dashboard.render(_snapshot())
    assert 'id="town-b"' in page and "Nessun altro Comune" in page
    assert "[town,other].sort(byCode)" in page  # ISTAT order, whichever was chosen first
    assert "non dice quale Comune sta meglio" in page
    assert not any(word in page.lower() for word in ("differenza:", "migliore di", "peggiore di"))
