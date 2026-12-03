"""Synthetic regressions for `epah fonti clima` (no network, no real ARPA files)."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from epah_diagnosis import clima_nwioi_bridge_v0_5 as bridge

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("nwioi_fixture", ROOT / "tests/test_nwioi_hdd_extraction_v0_3.py")
_fixture = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _fixture
_spec.loader.exec_module(_fixture)


def make_root(tmp_path, **options):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    tmin, tmax, mask, geo, registry = _fixture.build_fixture(inputs, **options)
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    shutil.copy(registry, root / "data/municipalities.csv")
    (root / "data/geography").mkdir()
    shutil.copy(geo, root / "data/geography/municipalities_2026.geojson")
    return root, tmin, tmax, mask


def test_builds_h03_h04_package_with_hashes(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path)
    out = tmp_path / "work/fonti/clima-x"
    summary = bridge.build(out, tmin=tmin, tmax=tmax, mask=mask, root=root)
    assert summary["result"] == "h03_h04_preview_ready"
    assert (out / "h03/hdd_eurostat_annual_preview.csv").is_file()
    assert (out / "h03/manifest.json").is_file()
    assert (out / "h04/cdd_eurostat_annual_preview.csv").is_file()
    assert (out / "estrazione/extraction_qa.json").is_file()
    assert not (out / "estrazione/h03_preview").exists()
    assert summary["originals_sha256"]["mask_netcdf"] == bridge.sha256(mask)
    assert summary["scientific_approval"] is False
    saved = json.loads((out / "riepilogo.json").read_text(encoding="utf-8"))
    assert saved["originals_sha256"]["tmin_netcdf"] == bridge.sha256(tmin)
    assert not [p for p in out.parent.iterdir() if p.name.endswith(".parziale")]


def test_missing_mask_is_blocked_with_instructions(tmp_path):
    root, tmin, tmax, _ = make_root(tmp_path)
    with pytest.raises(bridge.Blocked, match="--maschera"):
        bridge.build(tmp_path / "o", tmin=tmin, tmax=tmax, mask=None, root=root)
    assert not (tmp_path / "o").exists()


def test_missing_boundaries_names_the_command(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path)
    (root / "data/geography/municipalities_2026.geojson").unlink()
    with pytest.raises(bridge.Blocked, match="acquire_municipality_boundaries.py"):
        bridge.build(tmp_path / "o", tmin=tmin, tmax=tmax, mask=mask, root=root, dati_dir=tmp_path / "nodati")


def test_incomplete_year_is_blocked_and_leaves_no_package(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path, days=300)
    out = tmp_path / "o"
    with pytest.raises(ValueError, match="Incomplete year"):
        bridge.build(out, tmin=tmin, tmax=tmax, mask=mask, root=root)
    assert not out.exists()


def test_downloads_both_files_when_not_given(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path)
    calls = []

    def fake(url, target):
        calls.append(url)
        shutil.copy(tmin if "tmin" in url else tmax, target)
        return target

    out = tmp_path / "work/fonti/clima-y"
    bridge.build(out, mask=mask, root=root, fetch=fake)
    assert calls == [bridge.TMIN_URL, bridge.TMAX_URL]
    assert (tmp_path / "work/fonti/clima-y-originali/NWIOItminDAY.nc").is_file()


def test_install_only_into_empty_slots(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path)
    out = tmp_path / "work/fonti/clima-z"
    bridge.build(out, tmin=tmin, tmax=tmax, mask=mask, root=root)
    dati = tmp_path / "dati"
    (dati / "h03").mkdir(parents=True)
    (dati / "h04").mkdir()
    bridge.install(out, dati)
    assert (dati / "h03/hdd_eurostat_annual_preview.csv").is_file()
    assert (dati / "h04/cdd_eurostat_annual_preview.csv").is_file()
    with pytest.raises(FileExistsError):
        bridge.install(out, dati)


def test_install_is_all_or_nothing(tmp_path):
    root, tmin, tmax, mask = make_root(tmp_path)
    out = tmp_path / "work/fonti/clima-w"
    bridge.build(out, tmin=tmin, tmax=tmax, mask=mask, root=root)
    dati = tmp_path / "dati"
    (dati / "h03").mkdir(parents=True)
    (dati / "h04").mkdir()
    (dati / "h04/old.csv").write_text("x")
    with pytest.raises(FileExistsError):
        bridge.install(out, dati)
    assert not any((dati / "h03").iterdir())


def test_cli_dispatch_and_blocked_exit(capsys):
    from epah_diagnosis.workflow_cli import main
    with pytest.raises(SystemExit) as stop:
        main(["fonti", "clima"])
    assert stop.value.code == 2
    assert "BLOCKED" in capsys.readouterr().err
