"""Synthetic tests for `epah fonti pendolari` (no network, invented counts)."""
from __future__ import annotations

import csv
import io

import pytest

from epah_diagnosis import fonte_pendolari_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = ["DATAFLOW", *fonte.DIMENSIONS, "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
FULL = {"OMPUR": 900, "SMPUR": 300, "ALL": 1200}
TINY = {"OMPUR": 9, "SMPUR": 3, "ALL": 12}


def _csv(*towns, year="2019", flow=fonte.FLOW, head=True, status=None, **changed) -> bytes:
    stream = io.StringIO()
    writer = csv.writer(stream)
    if head:
        writer.writerow(HEADER)
    codes = {**fonte.CHOSEN, **changed}
    for code, counts in towns:
        for place, value in counts.items():
            row = {"FREQ": "A", "REF_AREA": code, "LOC_DEST": place, **codes}
            writer.writerow([f"IT1:{flow}(1.0)", *(row[name] for name in fonte.DIMENSIONS), year, value,
                             (status or {}).get((code, place), "")])
    return stream.getvalue().encode("utf-8")


def _run(tmp_path, data):
    path = tmp_path / "istat.csv"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_only_work_trips_of_both_sexes_in_the_latest_year(tmp_path):
    other = [_csv(("001007", {"OMPUR": 1, "SMPUR": 1, "ALL": 2}), head=False, **change)
             for change in ({"year": "2018"}, {"GENDER": "F"}, {"REAS_COMMUTING": "STD"})]
    manifest, rows = _run(tmp_path, _csv(("001007", FULL), ("001029", TINY)) + b"".join(other))
    row = rows["001007"]
    assert manifest["reference_year"] == "2019" and row["lavoro_fuori_comune_valore"] == "75,0 %"
    assert row["lavoro_fuori_comune_dettaglio"] == "900 su 1.200 residenti che si spostano ogni giorno per lavoro"
    assert (row["pendolari_lavoro_fuori"], row["pendolari_lavoro"]) == ("900", "1200")
    assert row["lavoro_fuori_comune_segnala"] == "False" and rows["001029"]["lavoro_fuori_comune_segnala"] == "True"
    assert "meno di 100 persone" in rows["001029"]["lavoro_fuori_comune_nota"]
    assert manifest["publication_allowed"] is False
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


def test_wrong_zeros_and_sums_that_do_not_match_are_missing(tmp_path):
    towns = (("001007", FULL), ("001029", {"OMPUR": 12, "SMPUR": 0, "ALL": 12}), ("001098", {**FULL, "ALL": 1300}))
    manifest, rows = _run(tmp_path, _csv(*towns, status={("001029", "SMPUR"): "JTEST"}))
    assert manifest["missing_codes"] == ["001029", "001098", "001133"] and manifest["coverage"] == "1/4"
    for code in manifest["missing_codes"]:
        assert rows[code]["lavoro_fuori_comune_valore"] == ""
        assert "non vale zero" in rows[code]["lavoro_fuori_comune_nota"]


@pytest.mark.parametrize("data, message", [
    (_csv(("001007", FULL), flow="DF_ALTRA_TAVOLA"), "tavola diversa"),
    (_csv(("001007", {"ALL": 200})), "nessun anno"),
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
    assert registry.discovered()["pendolari"] == "fonte_pendolari_v0_5"


def test_missing_file_is_reported_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.csv"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
