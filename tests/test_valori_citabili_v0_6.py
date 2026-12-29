"""Citable values of a run and the check of a Word report, on synthetic data."""
from __future__ import annotations

import csv
import hashlib
import json
import zipfile

import pytest

from epah_diagnosis import valori_citabili_v0_6 as mod
from epah_diagnosis import workflow_cli
from epah_diagnosis.atlas_observations_v0_4 import COLUMNS

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
TOWNS = {"001001": "Alfa", "001002": "Alfa Superiore"}


def _row(code, iid, value, unit, period, **extra):
    return {**dict.fromkeys(COLUMNS, ""), "municipality_code": code, "municipality": TOWNS[code],
            "indicator_id": iid, "indicator_name": f"Indicatore {iid}", "reference_period": period,
            "value": value, "unit": unit, "source": "Fonte di prova · epah fonti prova", **extra}


ROWS = [
    _row("001001", "anziani", "45.45", "%", "2026", note="Meno di 100 residenti (44): valore poco stabile.",
         note_flag="true"),
    _row("001002", "anziani", "30.04", "%", "2026"),
    _row("001001", "reddito", "22213.5", "€ per contribuente", "2024", note="Nota senza segnalazione."),
    _row("001001", "bambini", "6.82", "%", "2026-01-01"),
    _row("001001", "altitudine", "1407.37", "m", "2021"),
    _row("001001", "classe", "E", "categoria", "2020"),
    _row("001001", "gradi", "3497", "GG", "normativo"),
    _row("001002", "reddito", "", "€ per contribuente", "", missing_reason="no_source_record"),
]
TABLE = mod.citable(ROWS, "20261229-100000", "a" * 64)


def _docx(path, body, **parts):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document {NS}><w:body>{body}</w:body></w:document>")
        for name, text in parts.items():
            archive.writestr(f"word/{name}.xml", f"<w:{name} {NS}>{text}</w:{name}>")
    return path


def _p(*runs):
    return "<w:p>" + "".join(f'<w:r><w:t xml:space="preserve">{r}</w:t></w:r>' for r in runs) + "</w:p>"


def _check(text):
    return mod.check([mod.Block(text, text)], TABLE)


def test_table_has_available_values_only_as_they_are_to_be_written():
    assert len(TABLE) == 7 and "001002-reddito" not in TABLE
    row = TABLE["001001-anziani"]
    assert row["valore"] == "45,5 %" and row["citazione"] == "Alfa: 45,5 % (2026) [E:001001-anziani]"
    assert row["fonte"] == "Fonte di prova" and "44" in row["avvertenza"]
    assert TABLE["001001-reddito"]["avvertenza"] == ""
    assert row["run"] == "20261229-100000" and mod.STATUS in row["stato"]


@pytest.mark.parametrize("reference", sorted(TABLE))
def test_every_citation_of_the_table_passes_its_own_check(reference):
    report = _check(TABLE[reference]["citazione"])
    assert report.checked == 1 and report.errors == [] and report.unreferenced == []


@pytest.mark.parametrize("text", [
    "Nel 2026 ad Alfa il 45,5% dei residenti [E:001001-anziani] ha almeno 65 anni.",
    "Alfa, 2026: 45,5 per cento [E:001001-anziani]",
    "Nel 2024 il reddito medio di Alfa è 22.213,5 euro [E:001001-reddito]",
    "Ad Alfa il 6,8 % (1° gennaio 2026) [E:001001-bambini]",
    "Alfa Superiore: 30,0 % (2026) [E:001002-anziani]",
    "Alfa è a 1.407 metri (2021) [E:001001-altitudine]",
    "Alfa ha 3.497 gradi giorno [E:001001-gradi]",
])
def test_correct_prose_is_accepted(text):
    assert _check(text).errors == []


@pytest.mark.parametrize("text,expected", [
    ("Alfa: 54,5 % (2026) [E:001001-anziani]", "nel testo 54,5 %, nella run 45,5 %"),
    ("Alfa: 45 % (2026) [E:001001-anziani]", "nella run 45,5 %"),
    ("Alfa: 145,5 % (2026) [E:001001-anziani]", "nel testo 145,5 %"),
    ("Alfa: 45,5 € (2026) [E:001001-anziani]", "unità diversa o assente"),
    ("Alfa: 45,5 % (2024) [E:001001-anziani]", "periodo diverso: nel testo 2024"),
    ("Alfa: 45,5 % [E:001001-anziani]", "periodo non indicato"),
    ("Alfa Superiore: 45,5 % (2026) [E:001001-anziani]", "Comune diverso: nel testo Alfa Superiore"),
    ("Alfa è in classe C (2020) [E:001001-classe]", "classe della run: E"),
    ("Alfa (2026) [E:001001-anziani]", "manca il numero"),
    ("Alfa: 10 % (2026) [E:001001-inventato]", "riferimento assente"),
    ("Alfa Superiore: 9.000 € (2024) [E:001002-reddito]", "dato mancante"),
])
def test_wrong_value_unit_period_or_town_is_reported(text, expected):
    report = _check(text)
    assert len(report.errors) == 1 and expected in report.errors[0]
    assert report.unreferenced == []


def test_each_reference_answers_for_its_own_number():
    good = "Alfa, 2026: 45,5 % [E:001001-anziani] e 6,8 % [E:001001-bambini]"
    assert _check(good).errors == []
    swapped = "Alfa, 2026: 6,8 % [E:001001-anziani] e 45,5 % [E:001001-bambini]"
    assert len(_check(swapped).errors) == 2


def test_quantities_without_a_reference_are_listed_not_judged():
    report = _check("La mediana è 31,4 %; ad Alfa 45,5 % (2026) [E:001001-anziani], altrove 20 %.")
    assert report.errors == [] and len(report.unreferenced) == 2
    assert len(report.cautions) == 1 and "44" in report.cautions[0]


def test_word_text_split_runs_deletions_tables_notes_and_boxes(tmp_path):
    table = ("<w:tbl><w:tr><w:tc>" + _p("Comune") + "</w:tc><w:tc>" + _p("2026") + "</w:tc></w:tr>"
             "<w:sdt><w:sdtContent><w:tr><w:tc>" + _p("Alfa") + "</w:tc><w:tc>"
             + _p("45,5 % [E:001001-anziani]") + "</w:tc></w:tr></w:sdtContent></w:sdt></w:tbl>")
    deleted = '<w:p><w:del><w:r><w:delText>99 %</w:delText></w:r></w:del><w:r><w:t>Testo</w:t></w:r></w:p>'
    box = "<w:p><w:r><w:pict><w:txbxContent>" + _p("Alfa 6,8 % (2026) [E:001001-bambini]") + "</w:txbxContent></w:pict></w:r></w:p>"
    path = _docx(tmp_path / "r.docx", _p("Alfa: 45", ",5\u00a0% (20", "26) [E:0010", "01-anziani]") + table + deleted + box,
                 footnotes="<w:footnote>" + _p("Alfa: 7,0 % (2026) [E:001001-bambini]") + "</w:footnote>")
    report = mod.check(mod.read_docx(path), TABLE)
    assert report.checked == 4 and report.unreferenced == []
    assert len(report.errors) == 1 and "nel testo 7,0 %, nella run 6,8 %" in report.errors[0]


def test_unreadable_or_unsafe_files_are_refused(tmp_path):
    text = tmp_path / "a.docx"
    text.write_text("non è un docx", encoding="utf-8")
    with pytest.raises(ValueError, match="Word"):
        mod.read_docx(text)
    unsafe = tmp_path / "b.docx"
    with zipfile.ZipFile(unsafe, "w") as archive:
        archive.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    with pytest.raises(ValueError, match="XML non ammesso"):
        mod.read_docx(unsafe)


def _run(tmp_path):
    run = tmp_path / "20261229-100000"
    (run / "review").mkdir(parents=True)
    (run / "hub/atlas").mkdir(parents=True)
    (run / "hub/atlas/atlas_data.json").write_text("{}", encoding="utf-8")
    with (run / "review/observations.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(ROWS)
    digest = hashlib.sha256((run / "review/observations.csv").read_bytes()).hexdigest()
    (run / "review/manifest.json").write_text(json.dumps({
        "outputs_sha256": {"observations.csv": digest},
        "reference_atlas_sha256": {"atlas_data.json": "a" * 64}}), encoding="utf-8")
    return run


def test_run_table_is_written_once_and_bound_to_the_manifest(tmp_path):
    run = _run(tmp_path)
    with mod.write_table(run).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))
    assert [r["riferimento"] for r in rows] == [r["riferimento"] for r in TABLE.values()]
    with pytest.raises(FileExistsError):
        mod.write_table(run)
    with (run / "review/observations.csv").open("a", encoding="utf-8") as stream:
        stream.write("x")
    with pytest.raises(ValueError, match="manifest"):
        mod.read_run(run)


@pytest.mark.parametrize("text,code", [("Alfa: 45,5 % (2026) [E:001001-anziani]", 0),
                                       ("Alfa: 45,6 % (2026) [E:001001-anziani]", 1), ("Nessun numero", 1)])
def test_command_exit_code_and_report_is_not_changed(tmp_path, capsys, text, code):
    path = _docx(tmp_path / "r.docx", _p(text))
    before = path.read_bytes()
    assert workflow_cli.main(["report", "controlla", "--run-dir", str(_run(tmp_path)), str(path)]) == code
    assert "Confronto con la run 20261229-100000" in capsys.readouterr().out
    assert path.read_bytes() == before
