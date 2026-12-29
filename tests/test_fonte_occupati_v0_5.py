"""Synthetic tests for `epah fonti occupati` (no network, invented rates)."""
from __future__ import annotations

import csv
import io

import pytest

from epah_diagnosis import fonte_occupati_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè"}
HEADER = ["DATAFLOW", *fonte.DIMENSIONS, "TIME_PERIOD", "OBS_VALUE", "NOTE_DS", "UNIT_MEAS"]


def _csv(*cells, flow=fonte.FLOW, unit="VAL_PERC") -> bytes:
    """Rows from (Comune, year, value) or (Comune, year, value, other indicator)."""
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(HEADER)
    for code, year, value, *other in cells:
        writer.writerow([f"IT1:{flow}(1.0)", "A", code, *(other or [fonte.RATE]), year, value,
                         'nota con "virgolette", e virgole', unit])
    return stream.getvalue().encode("utf-8")


def _run(tmp_path, data):
    path = tmp_path / "istat.csv"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_only_the_rate_of_the_latest_year_and_missing_is_not_zero(tmp_path):
    manifest, rows = _run(tmp_path, _csv(
        ("001007", "2022", 50), ("001007", "2023", 61.26), ("001029", "2022", 70), ("001098", "2023", ""),
        ("001007", "2023", -3.5, "INC_NET_MIGRATION"), ("001029", "2024", 9, "COMP_FRAG_INDEX_DECILE_B2021")))
    assert manifest["reference_year"] == "2023" and manifest["coverage"] == "1/3"
    assert rows["001007"]["occupati_20_64_valore"] == "61,3 %" and rows["001007"]["occupati_20_64_pct"] == "61.26"
    assert manifest["missing_codes"] == ["001029", "001098"]  # older year only; empty cell
    for code in manifest["missing_codes"]:
        assert rows[code]["occupati_20_64_valore"] == ""
        assert "non vale zero" in rows[code]["occupati_20_64_nota"]
    assert manifest["publication_allowed"] is False
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


@pytest.mark.parametrize("data, message", [
    (_csv(("001007", "2023", 60), flow="DF_ALTRA_TAVOLA"), "tavola diversa"),
    (_csv(("001007", "2023", 4, "COMP_FRAG_INDEX_DECILE_B2021")), "nessun anno"),
    (_csv(("001007", "2023", 60), ("001007", "2023", 61)), "due valori"),
    (_csv(("001007", "2023", 101)), "oltre 100"),
    (_csv(("001007", "2023", 60), unit="DECILE_ASCEND"), "percentuale"),
])
def test_an_unexpected_table_stops_the_run(tmp_path, data, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, data)
    assert not (tmp_path / "out").exists()


def test_one_request_for_the_comuni_and_discovery(tmp_path):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(_csv(("001007", "2023", 60)))

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert len(seen) == 1 and seen[0].endswith(f"IT1,{fonte.FLOW},1.0/A.001007+001029+001098.")
    assert manifest["source_url"] == seen[0]
    assert registry.discovered()["occupati"] == "fonte_occupati_v0_5"


def test_missing_file_is_reported_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.csv"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
