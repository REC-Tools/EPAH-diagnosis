"""Synthetic tests for `epah fonti fibra` (no network, invented values)."""
from __future__ import annotations

import csv
import io

from openpyxl import Workbook
import pytest

from epah_diagnosis import fonte_fibra_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
TITLE = "Tavola 2.1 - Copertura rete Fiber To The Home (FTTH)  per comune. Anni 2023-2024"
ROWS = [["Alpette", "001007", 90, 40.25], ["Borgiallo", 1029, 5, 0], ["Cuorgnè", "001098", 30, "."]]


def _book(title=TITLE) -> bytes:
    book = Workbook()
    book.active.append(["Indice delle Tavole"])
    for name, rows in ((title, ROWS), (TITLE.replace("per comune", "per provincia e regione"), [])):
        sheet = book.create_sheet()
        for row in [[name], ["Denominazione comune", "Codice comune Istat", 2023, 2024], *rows]:
            sheet.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def test_latest_year_zero_and_missing_are_kept_apart(tmp_path):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(_book())

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        rows = {row["codice_istat"]: row for row in csv.DictReader(stream)}
    assert seen == ["https://www.istat.it/storage/misura-comune/13-Ricerca-innovazione.xlsx"]
    assert rows["001007"]["copertura_fibra_valore"] == "40,2 %" and rows["001007"]["copertura_fibra_anno"] == "2024"
    assert rows["001007"]["copertura_fibra_pct"] == "40.2500"
    assert rows["001029"]["copertura_fibra_valore"] == "0,0 %"  # no fibre is a real zero
    for code in ("001098", "001133"):  # "." in the source; not in the table
        assert rows[code]["copertura_fibra_valore"] == "" and "non vale zero" in rows[code]["copertura_fibra_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"] and manifest["publication_allowed"] is False
    note = manifest["preview"]["items"][0]["note"]
    assert "Conta aree, non famiglie" in note and "Non misura la povertà energetica" in note


def test_another_table_or_a_missing_file_is_reported_without_traceback(tmp_path, capsys):
    assert registry.discovered()["fibra"] == "fonte_fibra_v0_5"
    wrong = tmp_path / "altro.xlsx"
    wrong.write_bytes(_book("Tavola 2.1 - Altro indicatore per comune"))
    for path in (wrong, tmp_path / "assente.xlsx"):
        with pytest.raises(SystemExit) as stop:
            fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
        assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
