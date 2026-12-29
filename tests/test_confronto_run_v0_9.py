"""What changed between two runs, on synthetic observations with known differences."""
from __future__ import annotations

import csv
import hashlib
import json

import pytest

from epah_diagnosis import confronto_run_v0_9 as mod
from epah_diagnosis import workflow_cli
from epah_diagnosis.atlas_observations_v0_4 import COLUMNS

TOWNS = {"001001": "Alfa", "001002": "Beta"}


def _series(iid, values, unit="%", period="2024", source="ISTAT · epah fonti x · anteprima x-1", **extra):
    return [{**dict.fromkeys(COLUMNS, ""), "municipality_code": code, "municipality": town, "indicator_id": iid,
             "indicator_name": f"Indicatore {iid}", "unit": unit, "source": source, "value": value or "",
             "reference_period": period if value else "", "missing_reason": "" if value else "no_source_record",
             "data_nature": "misura", "spatial_detail": "Comune", **extra}
            for (code, town), value in zip(TOWNS.items(), values, strict=True)]


BEFORE = [*_series("a", ["10.0", None]), *_series("b", ["1", "2"]), *_series("uscito", ["1", "2"]),
          *_series("c", ["5.01", "6"]), *_series("classe", ["E", "F"], unit="categoria")]
AFTER = [*_series("a", ["12.5", "3"], source="ISTAT · epah fonti x · anteprima x-2"),
         *_series("b", ["1.0", None], period="2025", source="MEF"), *_series("entrato", ["1", "2"]),
         *_series("c", ["5.02", "6"], note="Meno di 100 famiglie.", note_flag="true"),
         *_series("classe", ["E", "E"], unit="categoria")]


def _found(changes):
    return {(c["tipo"], c["indicatore_id"], c["comune"], c["prima"], c["dopo"]) for c in changes}


def test_known_differences_are_all_and_only_the_reported_ones():
    assert _found(mod.compare(BEFORE, AFTER)) == {
        ("indicatore uscito", "uscito", "", "presente", "assente"),
        ("indicatore entrato", "entrato", "", "assente", "presente"),
        ("valore cambiato", "a", "Alfa", "10,0 %", "12,5 %"),
        ("valore comparso", "a", "Beta", "dato mancante", "3,0 %"),
        ("valore mancante", "b", "Beta", "2,0 %", "dato mancante"),
        ("periodo cambiato", "b", "", "2024", "2025"),
        ("fonte cambiata", "b", "", "ISTAT", "MEF"),
        ("valore cambiato nei decimali non mostrati", "c", "Alfa", "5.01", "5.02"),
        ("avvertenza cambiata", "c", "Alfa", "nessuna", "Meno di 100 famiglie."),
        ("avvertenza cambiata", "c", "Beta", "nessuna", "Meno di 100 famiglie."),
        ("valore cambiato", "classe", "Beta", "F", "E"),
    }


def test_same_data_and_older_columns_give_no_difference():
    assert mod.compare(BEFORE, BEFORE) == []
    old = [{k: v for k, v in row.items() if k not in ("data_nature", "spatial_detail", "note", "note_flag")}
           for row in AFTER]
    assert mod.compare(old, AFTER) == []
    pending = [{**row, "missing_reason": "not_acquired", "value": ""} for row in _series("z", ["1", "2"])]
    assert mod.compare([*BEFORE, *pending], BEFORE) == []


def test_unit_change_is_reported():
    found = _found(mod.compare(_series("a", ["1", "2"]), _series("a", ["1", "2"], unit="€")))
    assert ("unità cambiata", "a", "", "%", "€") in found


def _run(base, name, rows, status="technical_review_ready"):
    review = base / name / "review"
    review.mkdir(parents=True)
    with (review / "observations.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    digest = hashlib.sha256((review / "observations.csv").read_bytes()).hexdigest()
    (review / "manifest.json").write_text(json.dumps({"outputs_sha256": {"observations.csv": digest}}))
    (base / name / "run.json").write_text(json.dumps({"status": status}))


def test_command_uses_the_last_two_good_runs_and_writes_a_new_csv(tmp_path, capsys):
    base = tmp_path / "runs"
    _run(base, "20261201-100000", BEFORE)
    _run(base, "20261202-100000", AFTER)
    _run(base, "20261203-100000", [], status="failed")
    out = tmp_path / "diff.csv"
    before = {p: p.read_bytes() for p in base.rglob("*") if p.is_file()}
    assert workflow_cli.main(["runs", "confronta", "--dir", str(base), "--csv", str(out)]) == 0
    text = capsys.readouterr().out
    assert "20261201-100000 (prima)" in text and "20261202-100000 (dopo)" in text
    assert "valore cambiato | Alfa: 10,0 % -> 12,5 %" in text and "non un errore" in text
    assert {p: p.read_bytes() for p in base.rglob("*") if p.is_file()} == before
    with out.open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.DictReader(stream, delimiter=";"))) == 11
    with pytest.raises(SystemExit):  # never overwritten
        workflow_cli.main(["runs", "confronta", "--dir", str(base), "--csv", str(out)])
    assert workflow_cli.main(["runs", "confronta", "20261202-100000", "20261202-100000", "--dir", str(base)]) == 0
    assert "Nessuna differenza" in capsys.readouterr().out
    assert workflow_cli.main(["runs", "confronta", "20261201-100000", "--dir", str(base)]) == 0
    assert "20261202-100000 (dopo)" in capsys.readouterr().out


def test_one_run_only_is_explained(tmp_path, capsys):
    _run(tmp_path / "runs", "20261201-100000", BEFORE)
    with pytest.raises(SystemExit) as stop:
        workflow_cli.main(["runs", "confronta", "--dir", str(tmp_path / "runs")])
    assert stop.value.code == 2 and "due run riuscite" in capsys.readouterr().err
