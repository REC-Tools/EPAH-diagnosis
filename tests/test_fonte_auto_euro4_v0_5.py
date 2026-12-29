"""Synthetic tests for `epah fonti auto-euro4` (no network, invented values)."""
from __future__ import annotations

import csv
import io

from openpyxl import Workbook
import pytest

from epah_diagnosis import fonte_auto_euro4_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
TITLE = ("Tavola 8.1 - Autovetture circolanti con standard di emissioni inferiori alla classe Euro 4 per comune "
         "(Incidenza su totale autovetture). Anni 2022-2023")
HEADER = ["Ripartizione", "Provincia", "Denominazione comune", "Codice comune Istat", 2022, 2023]
ROWS = [["Nord-ovest", "Torino", "Alpette", "001007", 41, 40.25], ["Nord-ovest", "Torino", "Borgiallo", 1029, 10, 0],
        ["Nord-ovest", "Torino", "Cuorgnè", "001098", 30, "-"]]


def _book(rows=ROWS, *, title=TITLE, header=HEADER, copies=1) -> bytes:
    book = Workbook()
    book.active.append(["Indice delle Tavole"])
    region = book.create_sheet("Tav. 8.2 Province e regioni")
    region.append([TITLE.replace("per comune", "per provincia e regione")])
    for number in range(copies):
        sheet = book.create_sheet(f"Tav. 8.1 Comuni {number}")
        for row in [[title], ["INDICE"], header, *rows]:
            sheet.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def _run(tmp_path, data, **kwargs):
    path = tmp_path / "11-Territorio-e-ambiente.xlsx"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS, **kwargs)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_latest_year_zero_and_missing_are_kept_apart(tmp_path):
    manifest, rows = _run(tmp_path, _book())
    assert manifest["reference_year"] == "2023" and manifest["coverage"] == "2/4"
    assert rows["001007"]["auto_sotto_euro4_valore"] == "40,2 %"
    assert rows["001007"]["auto_sotto_euro4_pct"] == "40.2500"
    assert rows["001029"]["auto_sotto_euro4_valore"] == "0,0 %"  # a zero in the source stays zero
    for code in ("001098", "001133"):  # "-" in the source, and a Comune not listed
        assert rows[code]["auto_sotto_euro4_valore"] == "" and "non vale zero" in rows[code]["auto_sotto_euro4_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"]


def test_manifest_declares_nature_detail_and_missing_counts(tmp_path):
    manifest, _ = _run(tmp_path, _book(), year="2022")
    assert manifest["reference_year"] == "2022" and manifest["coverage"] == "3/4"
    assert manifest["publication_allowed"] is False and manifest["scientific_approval"] is False
    assert manifest["data_nature"].startswith("misura") and manifest["territorial_detail"] == "Comune"
    assert "non pubblicati" in manifest["numerator_denominator"]
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


@pytest.mark.parametrize("data, year, message", [
    (_book(title="Tavola 8.1 - Altro indicatore per comune"), None, "trovate 0"),
    (_book(copies=2), None, "trovate 2"),
    (_book(header=HEADER[:3] + ["Codice", 2022, 2023]), None, "intestazione"),
    (_book(), "2019", "anno 2019 assente"),
    (_book(ROWS + [ROWS[0]]), None, "due volte"),
    (_book([["Nord-ovest", "Torino", "Alpette", "001007", 1, 140]]), None, "fuori da 0-100"),
    (_book([["Nord-ovest", "Torino", "Alpette", "001007", 1, "circa 40"]]), None, "non numerico"),
])
def test_a_changed_workbook_stops_the_run(tmp_path, data, year, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, data, year=year)
    assert not (tmp_path / "out").exists()


def test_download_uses_the_istat_file_and_is_discovered(tmp_path):
    seen, payload = [], _book()

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(payload)

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert seen == [fonte.URL] and manifest["origin"] == "download_istat" and manifest["raw_sha256"]
    assert registry.discovered()["auto-euro4"] == "fonte_auto_euro4_v0_5"


def test_unreadable_file_is_reported_without_traceback(tmp_path, capsys):
    path = tmp_path / "pagina.xlsx"
    path.write_text("<html>errore</html>", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
