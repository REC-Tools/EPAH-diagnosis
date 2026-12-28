"""POSAS revision of December 2026: local H47 package and changed-file alert (synthetic data)."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from pathlib import Path

import pytest

from epah_diagnosis import h47_posas_v0_6 as h47
from epah_diagnosis import source_monitor
from epah_diagnosis.visual_atlas_v0_3 import EXTRA, REGISTRY, load_h47_zip, read_registry

ROOT = Path(__file__).resolve().parents[1]


def _source_zip(tmp_path: Path) -> Path:
    lines = ['"Popolazione residente per età, sesso e stato civile al 1° gennaio 2026"',
             "Codice comune;Comune;Età;Totale maschi;Totale femmine;Totale"]
    for code, name in read_registry(REGISTRY).items():
        lines += [f"{code};{name};{age};1;2;3" for age in range(101)]
        lines.append(f"{code};{name};999;101;202;303")
    path = tmp_path / "posas.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("POSAS_2026_it_Comuni.csv", ("\n".join(lines) + "\n").encode("utf-8-sig"))
    return path


def _entry(path: Path) -> dict:
    return {**h47.reviewed_source(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def test_package_is_accepted_by_the_atlas_and_keeps_the_original(tmp_path):
    source = _source_zip(tmp_path)
    out = tmp_path / "out"
    assert h47.build(out, file=source, source=_entry(source))["municipality_coverage"] == "27/27"
    assert (out / h47.SOURCE_NAME).read_bytes() == source.read_bytes()
    metric = next(m for m in EXTRA if m.id == "H47")
    values, _ = load_h47_zip(out / "h47" / h47.REVIEW_NAME, metric, read_registry(REGISTRY), REGISTRY)
    assert {v["value"] for v in values.values()} == {11.88}


def test_a_republished_file_stops_and_leaves_nothing(tmp_path):
    source = _source_zip(tmp_path)
    with pytest.raises(ValueError, match="non è quello verificato"):
        h47.build(tmp_path / "out", file=source, source={**_entry(source), "sha256": "0" * 64})
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(("body", "status"), [(b"same", "ok"), (b"new", "update_available")])
def test_monitor_compares_file_content(monkeypatch, body, status):
    monkeypatch.setattr(source_monitor, "_probe_url", lambda *a, **k: (True, 200))
    monkeypatch.setattr(source_monitor, "urlopen", lambda *a, **k: io.BytesIO(body))
    result = source_monitor.check_source({
        "id": "x", "name": "x", "data_url": "https://example.test/x.zip", "reference_year": 2026,
        "checks": ["reachable", "content_sha256"], "sha256": hashlib.sha256(b"same").hexdigest()})
    assert result.status == status


def test_monitor_reports_a_failed_content_check(monkeypatch):
    def broken(*args, **kwargs):
        raise TimeoutError
    monkeypatch.setattr(source_monitor, "_probe_url", lambda *a, **k: (True, 200))
    monkeypatch.setattr(source_monitor, "urlopen", broken)
    result = source_monitor.check_source({
        "id": "x", "name": "x", "data_url": "https://example.test/x.zip", "reference_year": 2026,
        "checks": ["content_sha256"], "sha256": "0" * 64})
    assert result.status == "error"


def test_matrix_shares_match_the_counts_in_their_notes():
    with (ROOT / "data/verification_matrix.csv").open(encoding="utf-8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["indicator_id"] == "population_65_plus"]
    assert len(rows) == 27
    for row in rows:
        older, total = map(int, re.fullmatch(r"Residenti 65\+: (\d+); residenti totali: (\d+)", row["notes"]).groups())
        assert row["value"] == f"{older / total * 100:.2f}"
