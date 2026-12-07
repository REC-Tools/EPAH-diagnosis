"""Synthetic tests for `epah fonti urbanizzazione` (no network, no real data)."""
from __future__ import annotations

import csv
import io
import json

from openpyxl import Workbook
import pytest

from epah_diagnosis import fonte_urbanizzazione_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = ["NUTS 3 CODE", "LAU CODE", "LAU NAME NATIONAL", "LAU NAME LATIN", "POPULATION",
          "TOTAL AREA (m2)", "DEGURBA", "DEGURBA change compared to last year"]


def _xlsx(rows, *, sheet="IT", header=HEADER, preamble=0) -> bytes:
    book = Workbook()
    book.active.title = "Overview"
    book.active.append(["Synthetic file, not Eurostat data"])
    target = book.create_sheet(sheet)
    for _ in range(preamble):
        target.append(["nota sintetica"])
    target.append(header)
    for row in rows:
        target.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


ROWS = [
    ["ITC11", "001007", "Alpette", "Alpette", 250, 1, 3, "no"],
    ["ITC11", 1029, "Borgiallo", "Borgiallo", 1234.0, 1, "3", "no"],
    ["ITC11", "001098", "Cuorgnè", "Cuorgne", 9876, 1, 2.0, "no"],
    ["FRK21", "001133", "Ailleurs", "Ailleurs", 100, 1, 1, "no"],  # same digits, other country
]


def _read(folder):
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_xlsx_classes_in_words_and_missing_comune(tmp_path):
    path = tmp_path / "EU-27-LAU-2024-NUTS-2024.xlsx"
    path.write_bytes(_xlsx(ROWS, preamble=2))
    folder = tmp_path / "out"
    manifest = fonte.run(folder, file=path, municipalities=TOWNS)
    rows = _read(folder)
    assert rows["001007"]["degurba_valore"] == "Aree rurali (3)"
    assert rows["001029"]["degurba_dettaglio"] == "LAU 2024; popolazione nella fonte 1.234"
    assert rows["001098"]["degurba_valore"] == "Piccole città e sobborghi (2)"
    assert rows["001098"]["degurba_segnala"] == "False" and rows["001098"]["degurba_anno"] == "2024"
    # Levone appears only with a French NUTS code: missing, never a class.
    assert rows["001133"]["degurba_valore"] == "" and rows["001133"]["degurba_segnala"] == "True"
    assert "non vale zero" in rows["001133"]["degurba_nota"]
    assert rows["001133"]["degurba_classe"] == ""
    assert manifest["coverage"] == "3/4" and manifest["missing_codes"] == ["001133"]
    assert manifest["origin"] == "file_locale" and manifest["lau_year"] == "2024"
    assert manifest["publication_allowed"] is False and manifest["preview"]["complete"] is True
    assert manifest["reading"]["columns"]["degurba"] == "DEGURBA"
    assert manifest["raw_sha256"][path.name] == fonte.out.sha256(path.read_bytes())
    note = manifest["preview"]["items"][0]["note"]
    assert "non misura la povertà energetica" in note and "mai come valore del Comune" in note


def test_csv_export_of_italy_sheet_and_name_mismatch(tmp_path):
    path = tmp_path / "lau_italia.csv"
    path.write_text("LAU_CODE;LAU_NAME_NATIONAL;DEGURBA;POPULATION\n"
                    "1007;Alpette;3;250\n1029;Altro nome;3;\n1098;Cuorgnè;9;9876\n", encoding="utf-8")
    folder = tmp_path / "out"
    manifest = fonte.run(folder, file=path, year="2021", municipalities=TOWNS)
    rows = _read(folder)
    assert rows["001007"]["degurba_dettaglio"] == "LAU 2021; popolazione nella fonte 250"
    assert rows["001029"]["degurba_segnala"] == "True" and "Altro nome" in rows["001029"]["degurba_nota"]
    assert rows["001029"]["degurba_dettaglio"] == "LAU 2021"
    assert rows["001098"]["degurba_valore"] == "" and "non valida" in rows["001098"]["degurba_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"]


def test_conflicting_classes_are_not_used(tmp_path):
    path = tmp_path / "EU-27-LAU-2022-NUTS-2021.xlsx"
    path.write_bytes(_xlsx(ROWS[:1] + [["ITC11", "001007", "Alpette", "Alpette", 250, 1, 2, "yes"]]))
    fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    rows = _read(tmp_path / "out")
    assert rows["001007"]["degurba_valore"] == "" and "classi diverse" in rows["001007"]["degurba_nota"]


def test_unknown_layout_is_blocked_with_columns_found(tmp_path, capsys):
    path = tmp_path / "EU-27-LAU-2024-NUTS-2024.xlsx"
    path.write_bytes(_xlsx(ROWS, header=["NUTS", "CODICE", "NOME", "X", "POP", "AREA", "CLASSE", "Y"]))
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("BLOCKED:") and "CLASSE" in err and "LAU CODE" in err
    assert not (tmp_path / "out").exists()


def test_file_without_year_asks_for_anno(tmp_path, capsys):
    path = tmp_path / "lau.csv"
    path.write_text("LAU CODE,DEGURBA\n1007,3\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "--anno" in capsys.readouterr().err


def test_main_writes_preview(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(fonte.out, "registry", lambda: TOWNS)
    path = tmp_path / "lau.csv"
    path.write_text("LAU CODE,DEGURBA\n1007,3\n", encoding="utf-8")
    assert fonte.main(["--file", str(path), "--anno", "2023", "--out-dir", str(tmp_path / "out")]) == 0
    printed = capsys.readouterr().out
    assert "BOZZA TECNICA" in printed and "1/4" in printed and "001029" in printed


def test_no_matching_code_is_blocked(tmp_path):
    path = tmp_path / "lau.csv"
    path.write_text("LAU CODE,DEGURBA\nIT_999999,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="999999"):
        fonte.run(tmp_path / "out", file=path, year="2024", municipalities=TOWNS)


def test_combined_sheet_without_country_is_blocked(tmp_path):
    path = tmp_path / "EU-27-LAU-2024-NUTS-2024.xlsx"
    path.write_bytes(_xlsx([r[1:] for r in ROWS], sheet="Combined", header=HEADER[1:]))
    with pytest.raises(ValueError, match="Paese"):
        fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_download_uses_known_url_and_user_agent(tmp_path):
    seen = {}

    def opener(request, timeout):
        seen["url"], seen["agent"], seen["timeout"] = request.full_url, request.get_header("User-agent"), timeout
        return _Response(_xlsx(ROWS))

    manifest = fonte.run(tmp_path / "out", year="2021", municipalities=TOWNS, opener=opener, timeout=5)
    assert seen == {"url": fonte.URLS["2021"], "agent": "EPAH-diagnosis/0.5", "timeout": 5}
    assert manifest["origin"] == "download_eurostat" and manifest["source_url"] == fonte.URLS["2021"]
    assert list(manifest["raw_sha256"]) == ["EU-27-LAU-2021-NUTS-2021.xlsx"]
    stored = json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8"))
    assert stored["preview"]["source"].endswith("LAU 2021")


def test_download_too_large_or_html_is_refused(tmp_path):
    with pytest.raises(RuntimeError, match="oltre"):
        fonte.download("https://example.invalid/x.xlsx", opener=lambda r, timeout: _Response(b"x" * 300),
                       max_bytes=200)
    path = tmp_path / "EU-27-LAU-2024-NUTS-2024.xlsx"
    path.write_bytes(b"<!doctype html><html>pagina</html>")
    with pytest.raises(ValueError, match="pagina web"):
        fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)


def test_command_is_discovered_with_help():
    assert registry.discovered()["urbanizzazione"] == "fonte_urbanizzazione_v0_5"
    assert any(line.split()[:3] == ["epah", "fonti", "urbanizzazione"] and "DEGURBA" in line
               for line in registry.help_lines())
