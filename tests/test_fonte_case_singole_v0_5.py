"""Synthetic tests for `epah fonti case-singole` (no network, invented counts)."""
from __future__ import annotations

import csv
import io

import pytest

from epah_diagnosis import fonte_case_singole_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = ["DATAFLOW", *fonte.DIMENSIONS, "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
FULL = {"N_DW_1": 60.4, "N_DW_2": 50.3, "N_DW_GE3": 87.3, "RB": 198, "NOTRB": 2, "TOTAL": 200}
TINY = {"N_DW_2": 15, "N_DW_GE3": 25, "RB": 40, "TOTAL": 40}  # no single homes: ISTAT leaves the row out


def _csv(*towns, year="2021", indicator="DW_RESPERS", flow=fonte.FLOW, head=True) -> bytes:
    stream = io.StringIO()
    writer = csv.writer(stream)
    if head:
        writer.writerow(HEADER)
    for code, counts in towns:
        for kind, value in counts.items():
            writer.writerow([f"IT1:{flow}(1.0)", "A", code, indicator, "T", "99", "WORLD", "ALL", "ALL", "TOT", kind,
                             year, value, ""])
    return stream.getvalue().encode("utf-8")


def _run(tmp_path, data):
    path = tmp_path / "istat.csv"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_only_occupied_homes_of_the_latest_year_with_building_types(tmp_path):
    empty_homes = _csv(("001007", {"N_DW_1": 900, "TOTAL": 900}), indicator="NUM_UNOCC_DW_AV", head=False)
    total_only = _csv(("001007", {"TOTAL": 210}), year="2023", head=False)
    manifest, rows = _run(tmp_path, _csv(("001007", FULL)) + empty_homes + total_only)
    row = rows["001007"]
    assert manifest["reference_year"] == "2021" and row["abitazioni_edificio_singolo_anno"] == "2021"
    assert row["abitazioni_edificio_singolo_valore"] == "30,2 %"
    assert row["abitazioni_edificio_singolo_dettaglio"] == "circa 60 su 200 abitazioni occupate da residenti"
    assert (row["abitazioni_edificio_singolo"], row["abitazioni_occupate"]) == ("60.40", "200.00")
    assert row["abitazioni_edificio_singolo_segnala"] == "False"
    assert manifest["publication_allowed"] is False and manifest["data_nature"].startswith("stima")
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


def test_absent_categories_are_zero_only_when_the_others_add_up(tmp_path):
    manifest, rows = _run(tmp_path, _csv(("001007", FULL), ("001029", TINY), ("001098", {**TINY, "TOTAL": 41})))
    assert rows["001029"]["abitazioni_edificio_singolo_valore"] == "0,0 %"
    assert "meno di 100 abitazioni" in rows["001029"]["abitazioni_edificio_singolo_nota"]
    for code in ("001098", "001133"):  # does not add up; not in the file
        assert rows[code]["abitazioni_edificio_singolo_valore"] == ""
        assert "non vale zero" in rows[code]["abitazioni_edificio_singolo_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"] and manifest["coverage"] == "2/4"


@pytest.mark.parametrize("data, message", [
    (_csv(("001007", FULL), flow="DF_ALTRA_TAVOLA"), "tavola diversa"),
    (_csv(("001007", {"TOTAL": 200})), "nessun anno"),
    (_csv(("001007", FULL), ("001007", FULL)), "due valori"),
])
def test_an_unexpected_table_stops_the_run(tmp_path, data, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, data)
    assert not (tmp_path / "out").exists()


def test_one_request_for_the_comuni_and_discovery(tmp_path):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(_csv(("001007", FULL)))

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert len(seen) == 1 and seen[0].endswith(f"IT1,{fonte.FLOW},1.0/A.001007+001029+001098+001133........")
    assert manifest["source_url"] == seen[0]
    assert registry.discovered()["case-singole"] == "fonte_case_singole_v0_5"


def test_missing_file_is_reported_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.csv"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
