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
    assert "NON PUBBLICARE" in page and "non vale zero" in page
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
    (run / "hub" / "atlas" / "atlas_data.json").write_text(json.dumps(_snapshot()), encoding="utf-8")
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
