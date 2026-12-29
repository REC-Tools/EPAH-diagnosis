"""Synthetic regressions for the fixed local real-data folder and inventory."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

import pytest

from epah_diagnosis import local_data_folder_v0_5 as folder
from epah_diagnosis import review_workflow_v0_4 as workflow
from epah_diagnosis import workflow_cli as cli


def _write(path: Path, text: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    _write(target / "pilota" / "indicators" / "matrix.csv", "a,b\n")
    for name in folder.PILOT_ROOT_FILES:
        _write(target / "pilota" / name, "{}")
    return target


def _slot(report, name):
    return next(s for s in report["slots"] if s["folder"] == name)


def test_init_creates_layout_and_never_overwrites(tmp_path):
    target = tmp_path / "dati"
    created = folder.init(target)["created"]
    assert {"pilota", "h47", "abitazioni", "riservato", "LEGGIMI.txt"} <= set(created)
    (target / "LEGGIMI.txt").write_text("mia nota", encoding="utf-8")
    assert folder.init(target)["created"] == []
    assert (target / "LEGGIMI.txt").read_text(encoding="utf-8") == "mia nota"


def test_init_refuses_tracked_repository_paths(tmp_path):
    repo = tmp_path / "repo"
    (repo / "work").mkdir(parents=True)
    with pytest.raises(ValueError):
        folder.init(Path("data/dati-reali"), root=repo)
    assert not (repo / "data").exists()
    assert folder.init(Path("work/dati-reali"), root=repo)["created"]


def test_inventory_reports_presence_gaps_and_is_read_only(data):
    before = sorted((p.relative_to(data), p.stat().st_mtime_ns) for p in data.rglob("*"))
    report = folder.inventory(data)
    assert sorted((p.relative_to(data), p.stat().st_mtime_ns) for p in data.rglob("*")) == before
    assert _slot(report, "pilota")["state"] == "presente"
    assert _slot(report, "pilota")["sha256"]
    assert report["required_missing"] == [] and report["invalid"] == []
    assert "h47" in report["pending"] and "abitazioni" in report["pending"]
    assert report["publication_allowed"] is report["scientific_approval"] is False


def test_reserved_material_is_counted_but_never_named_or_hashed(data):
    _write(data / "riservato" / "questionario_famiglia_Rossi.xlsx", "personale")
    report = folder.inventory(data)
    text = folder.format_inventory(report) + json.dumps(report)
    assert report["reserved_files"] == 1
    assert "Rossi" not in text and "questionario" not in text
    inputs, _ = folder.resolve_inputs(data)
    assert all("riservato" not in str(getattr(inputs, f)) for f in inputs.__dataclass_fields__)


def test_fingerprint_changes_only_when_contents_change(data):
    first = folder.inventory(data)["fingerprint"]
    _write(data / "pilota" / ".DS_Store", "ignored")
    assert folder.inventory(data)["fingerprint"] == first
    _write(data / "pilota" / "indicators" / "matrix.csv", "a,b\n1,2\n")
    assert folder.inventory(data)["fingerprint"] != first


def test_h47_needs_exactly_one_zip_and_h03_h04_go_together(data):
    _write(data / "h47" / "a.zip")
    _write(data / "h47" / "b.zip")
    _write(data / "h03" / "hdd.csv")
    report = folder.inventory(data)
    assert _slot(report, "h47")["state"] == "non_valida"
    assert _slot(report, "h03")["state"] == "non_valida"
    assert "BLOCCANTE" in folder.format_inventory(report)
    with pytest.raises(ValueError, match="h47"):
        folder.resolve_inputs(data)


def test_resolve_maps_layout_to_review_inputs(data):
    _write(data / "h47" / "h47-review.zip")
    _write(data / "h03" / "hdd.csv")
    _write(data / "h04" / "cdd.csv")
    inputs, configuration = folder.resolve_inputs(data)
    assert inputs.bundle == data.resolve() / "pilota"
    assert inputs.h47_zip == data.resolve() / "h47" / "h47-review.zip"
    assert inputs.h03_dir == data.resolve() / "h03" and inputs.h50_dir is None
    assert inputs.registry == workflow.ROOT / "data/municipalities.csv"
    assert configuration["inventory_fingerprint"] == folder.inventory(data)["fingerprint"]


def test_missing_pilot_blocks_resolution(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    with pytest.raises(ValueError, match="pilota"):
        folder.resolve_inputs(target)


def test_default_run_dir_is_timestamped_under_work_runs():
    path = folder.default_run_dir(datetime(2026, 12, 3, 10, 5, 9))
    assert path == workflow.ROOT / "work/runs/20261203-100509"


def test_outputs_plan_accepts_data_dir_without_listing_paths(data, tmp_path, capsys):
    out = tmp_path / "run-01"
    assert cli.main(["outputs", "plan", "--data-dir", str(data), "--out-dir", str(out)]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["inputs"]["bundle"] == str(data.resolve() / "pilota")
    assert plan["input_configuration"]["data_folder"] == str(data.resolve())
    assert "h47_zip" in plan["missing_candidate_arguments"]
    assert not out.exists()


def test_outputs_data_dir_defaults_run_dir_and_rejects_mixing(data, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(folder, "default_run_dir", lambda: tmp_path / "runs" / "auto")
    assert cli.main(["outputs", "plan", "--data-dir", str(data)]) == 0
    assert json.loads(capsys.readouterr().out)["destination"] == str(tmp_path / "runs" / "auto")
    for extra in (["--h50-dir", str(data)], ["--out-dir", str(data / "run")]):
        with pytest.raises(SystemExit):
            cli.main(["outputs", "plan", "--data-dir", str(data), *extra])
        assert "BLOCKED:" in capsys.readouterr().err


def test_outputs_still_requires_out_dir_without_data_dir(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["outputs", "plan", "--bundle", str(tmp_path)])
    assert "--out-dir is required" in capsys.readouterr().err


def test_dati_cli_inventory_text_and_json(data, capsys):
    assert cli.main(["dati", "inventario", "--dir", str(data)]) == 0
    assert "Pronto: epah outputs run" in capsys.readouterr().out
    assert cli.main(["dati", "inventario", "--dir", str(data), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema_version"] == folder.SCHEMA_VERSION
    with pytest.raises(SystemExit):
        cli.main(["dati", "inventario", "--dir", str(data / "assente")])
    assert "BLOCKED:" in capsys.readouterr().err


def test_nested_pilot_copy_is_flagged_with_a_fix(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    for name in folder.PILOT_ROOT_FILES:
        _write(target / "pilota" / "v0.1.0-pilot" / name, "{}")
    report = folder.inventory(target)
    pilot = _slot(report, "pilota")
    assert pilot["state"] == "non_valida" and pilot["sha256"] is None
    assert "v0.1.0-pilot" in pilot["problem"]
    assert report["required_missing"] == [] and report["invalid"] == ["pilota"]
    assert "BLOCCANTE" in folder.format_inventory(report)
    with pytest.raises(ValueError, match="pilota"):
        folder.resolve_inputs(target)


def test_pilot_without_root_files_is_not_ready(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    _write(target / "pilota" / "note.txt")
    pilot = _slot(folder.inventory(target), "pilota")
    assert pilot["state"] == "non_valida" and "release_manifest.json" in pilot["problem"]


def test_folder_of_the_covenant_template_is_explained_not_unrecognised(data):
    from epah_diagnosis.fonte_patto_sindaci_v0_5 import DEFAULT_DIR
    assert DEFAULT_DIR.name == folder.PATTO_DIR
    before = folder.inventory(data)
    assert "patto-sindaci" not in folder.format_inventory(before)
    _write(data / folder.PATTO_DIR / "patto_sindaci_27_comuni.csv")
    _write(data / "altro" / "file.csv")
    report = folder.inventory(data)
    assert report["unrecognised_entries"] == ["altro"]
    assert report["fingerprint"] == before["fingerprint"]
    text = folder.format_inventory(report)
    assert "patto-sindaci/: raccolta a mano" in text and "(ignorati): altro" in text
