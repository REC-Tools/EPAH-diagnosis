"""Synthetic regressions for listing local runs and setting failed ones aside."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from epah_diagnosis import local_runs_v0_5 as runs
from epah_diagnosis import workflow_cli as cli


def _run(base: Path, name: str, status, **extra) -> Path:
    path = base / name
    (path / "logs").mkdir(parents=True)
    (path / "logs" / "atlas.log").write_text("log", encoding="utf-8")
    if status is not None:
        (path / "run.json").write_text(json.dumps({"status": status, **extra}), encoding="utf-8")
    return path


@pytest.fixture
def base(tmp_path):
    root = tmp_path / "runs"
    _run(root, "20261203-101526", "failed", failed_step="atlas")
    _run(root, "20261203-103147", "technical_review_incomplete",
         indicators_available=["a"] * 9)
    _run(root, "20261203-110000", "running")
    _run(root, "20261203-120000", None)  # unreadable: no run.json
    _run(root, "20261203-090000", "failed", failed_step="hub")
    return root


def test_inventory_lists_newest_first_and_marks_latest_success(base):
    items = runs.inventory(base)
    assert [r["name"] for r in items][0] == "20261203-120000"
    latest = [r["name"] for r in items if r["latest_successful"]]
    assert latest == ["20261203-103147"]
    success = next(r for r in items if r["name"] == "20261203-103147")
    assert success["indicators_available"] == 9 and success["comuni"] is False
    text = runs.format_inventory(items, base)
    assert "fermata a: atlas" in text and "2 run fallite" in text and "ultima riuscita" in text


def test_labels_use_one_plain_word_and_say_what_is_missing(tmp_path):
    root = tmp_path / "runs"
    _run(root, "20261213-100000", "technical_review_incomplete",
         indicators_available=["a"] * 12, indicators_pending=["H03", "H04", "H05", "X"])
    ready = _run(root, "20261213-090000", "technical_review_ready",
                 indicators_available=["a"] * 12, indicators_pending=[])
    (ready / "comuni.html").write_text("<html></html>", encoding="utf-8")
    items = runs.inventory(root)
    assert [r["label"] for r in items] == ["da completare", "completa"]
    assert [r["indicators_pending"] for r in items] == [4, 0]
    text = runs.format_inventory(items, root)
    assert "riuscita (" not in text and "incompleta" not in text
    first, second = (line for line in text.splitlines() if line.startswith("2026"))
    assert "da completare" in first and "4 indicatori in attesa di dati" in first
    assert "comuni.html da creare (epah dashboard comuni)" in first
    assert "in attesa" not in second and "da creare" not in second
    assert "12 indicatori" in second and "comuni.html" in second


def test_clean_moves_only_failed_runs_and_deletes_nothing(base):
    before = sorted(p.read_bytes() for p in base.rglob("*") if p.is_file())
    moved = runs.set_aside_failed(base)
    assert sorted(m["name"] for m in moved) == ["20261203-090000", "20261203-101526"]
    left = sorted(p.name for p in base.iterdir())
    assert left == ["20261203-103147", "20261203-110000", "20261203-120000", runs.TRASH]
    assert sorted(p.name for p in (base / runs.TRASH).iterdir()) == [
        "20261203-090000", "20261203-101526"]
    assert sorted(p.read_bytes() for p in base.rglob("*") if p.is_file()) == before
    assert (base / runs.TRASH / "20261203-101526" / "run.json").is_file()
    assert runs.set_aside_failed(base) == []
    assert all(r["name"] != runs.TRASH for r in runs.inventory(base))


def test_dry_run_moves_nothing(base):
    moved = runs.set_aside_failed(base, dry_run=True)
    assert len(moved) == 2
    assert not (base / runs.TRASH).exists()
    assert (base / "20261203-101526").is_dir()


def test_name_collisions_in_trash_are_kept_side_by_side(base):
    (base / runs.TRASH / "20261203-101526").mkdir(parents=True)
    moved = {m["name"]: Path(m["to"]).name for m in runs.set_aside_failed(base)}
    assert moved["20261203-101526"] == "20261203-101526-2"
    assert (base / runs.TRASH / "20261203-101526").is_dir()


def test_missing_runs_folder_is_explained(tmp_path):
    assert runs.inventory(tmp_path / "none") == []
    assert "epah outputs run" in runs.format_inventory([], tmp_path / "none")


def test_cli_list_and_clean(base, capsys):
    assert cli.main(["runs", "elenco", "--dir", str(base)]) == 0
    assert "ultima riuscita" in capsys.readouterr().out
    assert cli.main(["runs", "elenco", "--dir", str(base), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 5
    assert cli.main(["runs", "pulisci", "--dir", str(base), "--prova"]) == 0
    assert "Sposterei 2" in capsys.readouterr().out and not (base / runs.TRASH).exists()
    assert cli.main(["runs", "pulisci", "--dir", str(base)]) == 0
    assert "Niente è stato cancellato" in capsys.readouterr().out
    assert cli.main(["runs", "pulisci", "--dir", str(base)]) == 0
    assert "Nessuna run fallita" in capsys.readouterr().out


def _dated(path: Path, year: int) -> Path:
    stamp = datetime(year, 1, 1, 12).timestamp()
    os.utime(path / "run.json", (stamp, stamp))
    return path


def test_the_most_recent_run_wins_whatever_its_name(tmp_path):
    ok = "technical_review_ready"
    _dated(_run(tmp_path, "prova-vecchia", ok), 2025)  # no created_at, no date in the name
    _run(tmp_path, "20261203-100000", ok)
    assert runs.latest_successful(tmp_path).name == "20261203-100000"
    _run(tmp_path, "a-mano", ok, created_at="2026-12-22T18:00:00+01:00")
    assert [r["name"] for r in runs.inventory(tmp_path)] == ["a-mano", "20261203-100000", "prova-vecchia"]
    # the recorded date counts, not the date of a copied or edited file
    _dated(_run(tmp_path, "zz-copiata", ok, created_at="2026-11-01T10:00:00+01:00"), 2027)
    assert runs.latest_successful(tmp_path).name == "a-mano"


def test_test_data_are_labelled_and_never_the_latest(tmp_path):
    _run(tmp_path, "20261203-100000", "technical_review_ready")
    trial = _run(tmp_path, "20261204-100000", "technical_review_ready")
    (trial / "hub" / "atlas").mkdir(parents=True)
    (trial / "hub" / "atlas" / "atlas_data.json").write_text('{"synthetic_fixture": true}', encoding="utf-8")
    assert runs.latest_successful(tmp_path).name == "20261203-100000"
    items = runs.inventory(tmp_path)
    assert [(r["synthetic"], r["latest_successful"]) for r in items] == [(True, False), (False, True)]
    assert "dati di prova" in runs.format_inventory(items, tmp_path)


@pytest.mark.parametrize("content", ["[]", "null", "{", '{"status": ["x"]}',
                                     '{"status": "failed", "indicators_available": 1, "created_at": 5}'])
def test_damaged_receipts_do_not_stop_the_list(tmp_path, content):
    (_run(tmp_path, "20261204-100000", None) / "run.json").write_text(content, encoding="utf-8")
    _run(tmp_path, "20261203-100000", "technical_review_ready")
    assert runs.latest_successful(tmp_path).name == "20261203-100000"
    assert "20261204-100000" in runs.format_inventory(runs.inventory(tmp_path), tmp_path)
