"""Synthetic tests for `epah fonti monogenitori` (no network, invented counts)."""
from __future__ import annotations

import csv
import io

import pytest

from epah_diagnosis import fonte_monogenitori_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = ["DATAFLOW", *fonte.DIMENSIONS, "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
FULL = {"HH": 200, "1PHH": 80, "1FHH": 110, "GE2_FHH": 5, "LONEM": 20, "LONEM_1": 3, "LONEF": 6, "LONEF_1": 1,
        "COUPF_W_C": 45, "COUPF_W_C_1": 5, "COUPF_WH_C": 28, "COUPF_WH_C_1": 2}
TINY = {"HH": 40, "1FHH": 10, "COUPF_W_C": 6, "COUPF_WH_C": 4}  # no lone parents, categories left out


def _csv(towns, *, flow=fonte.FLOW, year="2021", header=HEADER) -> bytes:
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(header)
    for code, counts in towns:
        for kind, value in counts.items():
            writer.writerow([f"IT1:{flow}(1.0)", "A", code, "NPHH_AV", "T", "TOTAL", "RES_POP_HH", "TOT", kind,
                             year, value, ""])
    return stream.getvalue().encode("utf-8")


def _run(tmp_path, data):
    path = tmp_path / "istat.csv"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_all_lone_parents_over_all_households(tmp_path):
    manifest, rows = _run(tmp_path, _csv([("001007", FULL)]))
    row = rows["001007"]
    assert row["famiglie_monogenitore_valore"] == "15,0 %"  # (20 + 3 + 6 + 1) / 200
    assert row["famiglie_monogenitore_dettaglio"] == "30 su 200 famiglie"
    assert (row["famiglie_monogenitore"], row["famiglie_totali"]) == ("30", "200")
    assert row["famiglie_monogenitore_segnala"] == "False" and row["famiglie_monogenitore_anno"] == "2021"
    assert manifest["publication_allowed"] is False and manifest["territorial_detail"] == "Comune"
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


def test_absent_categories_are_zero_only_when_the_others_add_up(tmp_path):
    gap = {**TINY, "1FHH": 11}  # one household is in a category that the file does not show
    manifest, rows = _run(tmp_path, _csv([("001029", TINY), ("001098", gap)]))
    assert rows["001029"]["famiglie_monogenitore_valore"] == "0,0 %"
    assert rows["001029"]["famiglie_monogenitore_segnala"] == "True"  # fewer than 100 households
    assert "meno di 100 famiglie" in rows["001029"]["famiglie_monogenitore_nota"]
    for code in ("001007", "001098", "001133"):  # not in the file; does not add up; not in the file
        assert rows[code]["famiglie_monogenitore_valore"] == ""
        assert "non vale zero" in rows[code]["famiglie_monogenitore_nota"]
    assert manifest["missing_codes"] == ["001007", "001098", "001133"] and manifest["coverage"] == "1/4"


def test_only_the_latest_year_is_read(tmp_path):
    older = _csv([("001007", {**FULL, "LONEM": 0, "COUPF_W_C": 65})], year="2011").decode().split("\r\n", 1)[1]
    manifest, rows = _run(tmp_path, _csv([("001007", FULL)]) + older.encode())
    assert manifest["reference_year"] == "2021" and rows["001007"]["famiglie_monogenitore"] == "30"


@pytest.mark.parametrize("data, message", [
    (_csv([("001007", FULL)], flow="DF_ALTRA_TAVOLA"), "tavola diversa"),
    (_csv([("001007", FULL)], header=["X", *HEADER[1:]]), "non è la tavola"),
    (_csv([("001007", FULL), ("001007", FULL)]), "due valori"),
    (_csv([("001007", {**FULL, "LONEM": -1})]), "non valido"),
    (_csv([("001007", {**TINY, "HH": 5})]), "più numerose"),
])
def test_an_unexpected_table_stops_the_run(tmp_path, data, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, data)
    assert not (tmp_path / "out").exists()


def test_one_request_for_the_comuni_and_discovery(tmp_path):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        assert request.get_header("Accept").startswith("application/vnd.sdmx.data+csv")
        return io.BytesIO(_csv([("001007", FULL)]))

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert len(seen) == 1 and seen[0].endswith(f"IT1,{fonte.FLOW},1.0/A.001007+001029+001098+001133......")
    assert manifest["origin"] == "api_istat_sdmx" and manifest["source_url"] == seen[0]
    assert registry.discovered()["monogenitori"] == "fonte_monogenitori_v0_5"


def test_missing_file_is_reported_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.csv"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
