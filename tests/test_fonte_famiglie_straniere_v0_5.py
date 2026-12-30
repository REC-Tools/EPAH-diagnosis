"""Synthetic tests for `epah fonti famiglie-straniere` (no network, invented values)."""
from __future__ import annotations

import csv
import io

from openpyxl import Workbook
import pytest

from epah_diagnosis import fonte_famiglie_straniere_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
TOTAL = "Tavola 1.1 - Numero di famiglie al 31 dicembre per comune. Anni 2022-2023"
SHARE = "Tavola 2.1 - Famiglie con soli stranieri al 31 dicembre per comune. Anni 2022-2023"
HEADER = ["Denominazione comune", "Codice comune Istat", 2022, 2023]
TOTALS = [["Alpette", "001007", 210, 200], ["Borgiallo", 1029, 41, 40], ["Cuorgnè", "001098", 900, 900],
          ["Levone", "001133", 200, ".."]]
SHARES = [["Alpette", "001007", 5, 6.25], ["Borgiallo", 1029, 0, 0], ["Cuorgnè", "001098", 4, "."],
          ["Levone", "001133", 3, 3]]


def _book(shares=SHARES, totals=TOTALS, *, header=HEADER, share_titles=(SHARE,)) -> bytes:
    book = Workbook()
    book.active.append(["Indice delle Tavole"])
    tables = [(TOTAL, totals), *((title, shares) for title in share_titles),
              (SHARE.replace("per comune", "per provincia e regione"), [])]
    for number, (title, rows) in enumerate(tables):
        sheet = book.create_sheet(f"Tav. {number}")
        for row in [[title], ["INDICE"], header, *rows]:
            sheet.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def _run(tmp_path, data, **options):
    path = tmp_path / fonte.WORKBOOK
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS, **options)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_share_with_its_families_and_missing_values(tmp_path):
    manifest, rows = _run(tmp_path, _book())
    row = rows["001007"]
    assert row["famiglie_soli_stranieri_valore"] == "6,2 %" and row["famiglie_totali"] == "200"
    assert row["famiglie_soli_stranieri_dettaglio"] == "di 200 famiglie al 31/12/2023"
    assert rows["001029"]["famiglie_soli_stranieri_valore"] == "0,0 %"  # a zero in the source stays zero
    assert "meno di 100 famiglie" in rows["001029"]["famiglie_soli_stranieri_nota"]
    for code in ("001098", "001133"):  # no share; no number of families
        assert rows[code]["famiglie_soli_stranieri_valore"] == ""
        assert "non vale zero" in rows[code]["famiglie_soli_stranieri_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"] and manifest["publication_allowed"] is False
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


def test_share_and_families_come_from_the_same_year(tmp_path):
    manifest, rows = _run(tmp_path, _book(), year="2022")
    assert manifest["reference_year"] == "2022" and rows["001007"]["famiglie_totali"] == "210"
    assert manifest["coverage"] == "4/4"


@pytest.mark.parametrize("data, year, message", [
    (_book(share_titles=()), None, "trovate 0"),
    (_book(share_titles=(SHARE, SHARE)), None, "trovate 2"),
    (_book(header=["Comune", "Codice", 2022, 2023]), None, "intestazione"),
    (_book(), "2019", "anno 2019 assente"),
    (_book(header=HEADER[:2]), None, "nessun anno"),
    (_book(SHARES + SHARES[:1]), None, "due volte"),
    (_book([["Alpette", "001007", 1, 140]]), None, "fuori dai limiti"),
    (_book([["Alpette", "001007", 1, "circa 4"]]), None, "non numerico"),
])
def test_an_unexpected_table_stops_the_run(tmp_path, data, year, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, data, year=year)
    assert not (tmp_path / "out").exists()


def test_download_discovery_and_missing_file_without_traceback(tmp_path, capsys):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(_book())

    assert fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)["source_url"] == seen[0]
    assert seen == ["https://www.istat.it/storage/misura-comune/3-Famiglie.xlsx"]
    assert registry.discovered()["famiglie-straniere"] == "fonte_famiglie_straniere_v0_5"
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.xlsx"), "--out-dir", str(tmp_path / "altro")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
