"""Synthetic SDMX regressions for the ISTAT household-size intake (no network)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from epah_diagnosis import istat_household_intake_v0_5 as intake
from epah_diagnosis import workflow_cli as cli

ROOT = Path(__file__).resolve().parents[1]
CODES = sorted(intake.registry(ROOT / "data/municipalities.csv"))

SIZE_LABELS = {"TOT": "Totale", "1": "1 componente", "2": "2 componenti", "3": "3 componenti",
               "4": "4 componenti", "5": "5 componenti", "6_MORE": "6 componenti e più"}


def structure(size_labels=SIZE_LABELS, extra_dim=False) -> bytes:
    codes = "".join(f'<str:Code id="{c}"><com:Name xml:lang="it">{l}</com:Name>'
                    f'<com:Name xml:lang="en">x</com:Name></str:Code>' for c, l in size_labels.items())
    extra = ('<str:Dimension id="DATA_TYPE" position="3"><str:LocalRepresentation><str:Enumeration>'
             '<Ref id="CL_TYPE" class="Codelist"/></str:Enumeration></str:LocalRepresentation></str:Dimension>'
             if extra_dim else "")
    return f"""<?xml version="1.0"?>
<mes:Structure xmlns:mes="m" xmlns:str="s" xmlns:com="c">
 <mes:Structures>
  <str:Codelists><str:Codelist id="CL_SIZE">{codes}</str:Codelist></str:Codelists>
  <str:DataStructures><str:DataStructure id="DSD">
   <str:Dimension id="FREQ" position="1"/>
   <str:Dimension id="REF_AREA" position="2"/>
   {extra}
   <str:Dimension id="NUMB_MEMBERS" position="{4 if extra_dim else 3}"><str:LocalRepresentation>
     <str:Enumeration><Ref id="CL_SIZE" class="Codelist"/></str:Enumeration></str:LocalRepresentation></str:Dimension>
  </str:DataStructure></str:DataStructures>
 </mes:Structures></mes:Structure>""".encode()


def data_csv(years=("2023", "2024"), skip=None, size_labels=SIZE_LABELS, extra=False) -> str:
    out = io.StringIO()
    fields = ["DATAFLOW", "FREQ", "REF_AREA"] + (["DATA_TYPE"] if extra else []) + [
        "NUMB_MEMBERS", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    sizes = {"1": 40, "2": 30, "3": 15, "4": 10, "5": 3, "6_MORE": 2}
    for year in years:
        for i, code in enumerate(CODES):
            if skip and (year, code) == skip:
                continue
            for size in size_labels:
                value = 100 * (i + 1) if size == "TOT" else sizes[size] * (i + 1)
                row = {"DATAFLOW": "IT1:X", "FREQ": "A", "REF_AREA": code, "NUMB_MEMBERS": size,
                       "TIME_PERIOD": year, "OBS_VALUE": value, "OBS_STATUS": ""}
                if extra:
                    for kind in ("FAM", "PERS"):
                        writer.writerow({**row, "DATA_TYPE": kind})
                else:
                    writer.writerow(row)
    # Rows for another municipality and frequency must be ignored.
    writer.writerow({"DATAFLOW": "IT1:X", "FREQ": "A", "REF_AREA": "001272", "NUMB_MEMBERS": "TOT",
                     "TIME_PERIOD": "2024", "OBS_VALUE": 999999, "OBS_STATUS": "",
                     **({"DATA_TYPE": "FAM"} if extra else {})})
    return out.getvalue()


def files(tmp_path, **kwargs):
    s, d = tmp_path / "s.xml", tmp_path / "d.csv"
    s.write_bytes(structure(**{k: v for k, v in kwargs.items() if k in ("size_labels", "extra_dim")}))
    d.write_text(data_csv(**{k: v for k, v in kwargs.items() if k not in ("extra_dim",)}), encoding="utf-8")
    return s, d


def test_offline_intake_builds_shares_from_official_labels(tmp_path):
    s, d = files(tmp_path)
    out = tmp_path / "out"
    manifest = intake.acquire(out, structure_file=s, data_file=d)
    assert manifest["coverage"] == "27/27" and manifest["reference_year"] == "2024"
    assert manifest["publication_allowed"] is manifest["scientific_approval"] is False
    rows = list(csv.DictReader((out / "famiglie_per_comune.csv").open(encoding="utf-8")))
    assert len(rows) == 27 and all(r["stato"] == intake.STATUS for r in rows)
    first = rows[0]
    assert first["codice_istat"] == CODES[0] and first["famiglie_totali"] == "100"
    assert first["famiglie_1_componente"] == "40" and first["famiglie_5_e_piu_componenti"] == "5"
    assert first["quota_1_componente_pct"] == "40.0" and first["quota_5_e_piu_pct"] == "5.0"
    assert first["denominatore_piccolo"] == "False"
    codebook = json.loads((out / "codebook.json").read_text(encoding="utf-8"))
    assert codebook["dimension"] == "NUMB_MEMBERS" and codebook["five_plus_codes"] == ["5", "6_MORE"]
    assert set(json.loads((out / "manifest.json").read_text())["files_sha256"]) >= {
        "ISTAT_struttura_famiglie.xml", "ISTAT_famiglie_originale.csv", "famiglie_per_comune.csv"}


def test_latest_year_with_all_27_is_used(tmp_path):
    s, d = files(tmp_path, skip=("2024", CODES[3]))
    out = tmp_path / "out"
    assert intake.acquire(out, structure_file=s, data_file=d)["reference_year"] == "2023"


def test_small_denominators_are_flagged_not_hidden(tmp_path):
    s, d = files(tmp_path)
    out = tmp_path / "out"
    intake.acquire(out, structure_file=s, data_file=d)
    rows = list(csv.DictReader((out / "famiglie_per_comune.csv").open(encoding="utf-8")))
    assert [r["denominatore_piccolo"] for r in rows if r["famiglie_totali"] == "100"] == ["False"]
    tiny = intake._pct(1, 50)
    assert tiny == 2.0


def test_ambiguous_labels_stop_with_evidence_and_codebook(tmp_path):
    labels = {**SIZE_LABELS, "6_MORE": "persone sole e altro"}
    s, d = files(tmp_path, size_labels=labels)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="numero di componenti"):
        intake.acquire(out, structure_file=s, data_file=d)
    assert (out / "ISTAT_famiglie_originale.csv").is_file()
    assert json.loads((out / "codebook.json").read_text())["status"] == "mapping_needed"
    assert not (out / "famiglie_per_comune.csv").exists()


def test_extra_varying_dimension_is_not_guessed(tmp_path):
    s, d = files(tmp_path, extra_dim=True, extra=True)
    with pytest.raises(ValueError, match="altre dimensioni variabili"):
        intake.acquire(tmp_path / "out", structure_file=s, data_file=d)


def test_overlapping_open_categories_are_refused(tmp_path):
    labels = {**SIZE_LABELS, "6_MORE": "5 componenti e più"}
    s, d = files(tmp_path, size_labels=labels)
    with pytest.raises(ValueError, match="sovrapposte"):
        intake.acquire(tmp_path / "out", structure_file=s, data_file=d)


def test_online_mode_makes_exactly_two_requests(tmp_path):
    s, d = files(tmp_path)
    calls = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        calls.append(request.full_url)
        return Response(s.read_bytes() if "dataflow" in request.full_url else d.read_bytes())

    manifest = intake.acquire(tmp_path / "out", opener=opener)
    assert len(calls) == 2 and calls[0] == intake.METADATA_URL
    assert "+".join(CODES) in calls[1].replace("%2B", "+") and manifest["origin"] == "api_istat_sdmx"


def test_never_overwrites(tmp_path):
    s, d = files(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(FileExistsError):
        intake.acquire(out, structure_file=s, data_file=d)


def test_cli_dispatch_and_unknown_source(tmp_path, capsys):
    s, d = files(tmp_path)
    out = tmp_path / "cli"
    assert cli.main(["fonti", "istat-famiglie", "--out-dir", str(out),
                     "--structure-file", str(s), "--data-file", str(d)]) == 0
    assert "NON PUBBLICARE" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["fonti", "sconosciuta"])
    assert "istat-famiglie" in capsys.readouterr().err


def _drop(text: str, code: str, size: str) -> str:
    lines = text.splitlines()
    return "\n".join(l for l in lines if not (f",{code}," in l and f",{size},2024," in l)) + "\n"


def test_absent_rows_become_zero_only_when_the_total_adds_up(tmp_path):
    s, d = files(tmp_path)
    text = d.read_text(encoding="utf-8")
    # Municipality 0: drop size 5 and lower the total by the same amount -> true zero.
    lines = []
    for line in text.splitlines():
        if f",{CODES[0]},5,2024," in line:
            continue
        if f",{CODES[0]},TOT,2024," in line:
            line = line.replace(",2024,100,", ",2024,97,")
        lines.append(line)
    text = "\n".join(lines) + "\n"
    # Municipality 1: drop size 6+ without changing the total -> genuinely unknown.
    text = _drop(text, CODES[1], "6_MORE")
    d.write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    intake.acquire(out, structure_file=s, data_file=d)
    rows = {r["codice_istat"]: r for r in csv.DictReader((out / "famiglie_per_comune.csv").open(encoding="utf-8"))}
    rebuilt, unknown = rows[CODES[0]], rows[CODES[1]]
    assert rebuilt["zeri_ricostruiti"] == "5" and rebuilt["famiglie_5_e_piu_componenti"] == "2"
    assert rebuilt["quota_5_e_piu_pct"] == "2.1"
    assert unknown["zeri_ricostruiti"] == "" and unknown["famiglie_5_e_piu_componenti"] == ""
    codebook = json.loads((out / "codebook.json").read_text(encoding="utf-8"))
    assert codebook["zero_cells_rebuilt"] == {CODES[0]: ["5"]}
