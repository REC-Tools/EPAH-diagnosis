"""Synthetic regressions for `epah fonti tensione-abitativa` (no network, no real lists)."""
from __future__ import annotations

import csv
import io
import json

from openpyxl import Workbook
import pytest

from epah_diagnosis import fonte_tensione_abitativa_v0_5 as fonte

TOWNS = {"001066": "Castellamonte", "001098": "Cuorgnè", "001238": "San Colombano Belmonte",
         "001216": "Rivara"}
ATA_TEXT = "PIEMONTE\nAlessandria\nCuorgnè\nTorino\nVercelli\n"
ADA_CSV = ("Provincia;Comune;Classe\nTO;Castellamonte;Medio disagio abitativo\n"
           "TO;CUORGNE';Alto disagio abitativo\nTO;S. Colombano Belmonte;Basso disagio abitativo\n"
           "CN;Rivara;Alto disagio abitativo\n")


def _rows(folder):
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def _files(tmp_path, ata=ATA_TEXT, ada=ADA_CSV, ada_name="ada.csv"):
    (tmp_path / "ata.txt").write_text(ata, encoding="utf-8")
    target = tmp_path / ada_name
    target.write_bytes(ada) if isinstance(ada, bytes) else target.write_text(ada, encoding="utf-8")
    return tmp_path / "ata.txt", target


def test_local_files_give_yes_no_class_and_missing(tmp_path):
    ata, ada = _files(tmp_path)
    folder = tmp_path / "out"
    manifest = fonte.build(folder, ata_file=ata, ada_file=ada, municipalities=TOWNS,
                           opener=lambda *a, **k: pytest.fail("nessuna rete"))
    rows = _rows(folder)
    assert rows["001098"]["ATA_valore"] == "Sì" and rows["001098"]["ATA_anno"] == "2003"
    assert rows["001066"]["ATA_valore"] == "No (assente dall'elenco regionale)"
    assert "CIPE n. 87" in rows["001066"]["ATA_dettaglio"]
    assert rows["001066"]["ADA_valore"] == "Medio disagio abitativo"
    assert rows["001098"]["ADA_valore"] == "Alto disagio abitativo"  # "CUORGNE'" matches "Cuorgnè"
    assert rows["001238"]["ADA_valore"] == "Basso disagio abitativo"  # "S." for "San"
    assert "21-8447" in rows["001238"]["ADA_dettaglio"] and rows["001238"]["ADA_anno"] == "2019"
    # Rivara appears only with a province other than TO: missing, never zero or "no hardship".
    assert rows["001216"]["ADA_valore"] == "" and rows["001216"]["ADA_segnala"] == "True"
    assert "non vale zero" in rows["001216"]["ADA_nota"]
    assert manifest["origins"]["ATA"]["origine"] == "file_locale"
    assert manifest["publication_allowed"] is False and manifest["no_ranking"] is True
    assert manifest["ata_found"] == ["001098"] and manifest["ada_found"] == 3
    saved = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert set(saved["raw_sha256"]) == {"elenco_ata.txt", "elenco_ada.txt"}
    assert "descrive" in saved["preview"]["items"][1]["note"] and "povertà energetica" in saved["preview"]["items"][0]["note"]


def test_xlsx_with_istat_codes(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.append(["Elenco Comuni ADA Piemonte"])
    sheet.append(["Codice ISTAT", "Denominazione", "Classe disagio abitativo"])
    sheet.append([1066, "Castellamonte", "MDA"])
    sheet.append([1098, "Cuorgnè", "ADA"])
    stream = io.BytesIO()
    book.save(stream)
    ata, ada = _files(tmp_path, ada=stream.getvalue(), ada_name="ada.xlsx")
    manifest = fonte.build(tmp_path / "out", ata_file=ata, ada_file=ada, municipalities=TOWNS)
    rows = _rows(tmp_path / "out")
    assert rows["001066"]["ADA_valore"] == "MDA" and rows["001098"]["ADA_valore"] == "ADA"
    assert manifest["origins"]["ADA"]["formato"] == "xlsx" and manifest["coverage"] == "4/4"


def test_text_list_with_class_headings(tmp_path):
    ada = ("Elenco Comuni ADA Piemonte\nComuni ad Alto Disagio Abitativo (ADA)\nCuorgnè\n"
           "Comuni a Medio Disagio Abitativo (MDA)\nCastellamonte Rivara\n")
    ata, ada_path = _files(tmp_path, ada=ada, ada_name="ada.txt")
    fonte.build(tmp_path / "out", ata_file=ata, ada_file=ada_path, municipalities=TOWNS)
    rows = _rows(tmp_path / "out")
    assert rows["001098"]["ADA_valore"] == "Alto Disagio Abitativo (ADA)"
    assert rows["001066"]["ADA_valore"] == rows["001216"]["ADA_valore"] == "Medio Disagio Abitativo (MDA)"


def test_ambiguous_name_blocks(tmp_path):
    ada = ADA_CSV + "TO;Castellamonte;Basso disagio abitativo\n"
    ata, ada_path = _files(tmp_path, ada=ada)
    with pytest.raises(fonte.Blocked, match="Castellamonte"):
        fonte.build(tmp_path / "out", ata_file=ata, ada_file=ada_path, municipalities=TOWNS)
    assert not (tmp_path / "out").exists()


def test_missing_class_column_lists_columns(tmp_path, capsys):
    ata, ada_path = _files(tmp_path, ada="Comune;Provincia\nCuorgnè;TO\n")
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file-ata", str(ata), "--file-ada", str(ada_path), "--out-dir", str(tmp_path / "o")])
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert "BLOCKED" in err and "Colonne lette: Comune, Provincia" in err


def test_wrong_ata_file_blocks(tmp_path):
    ata, ada_path = _files(tmp_path, ata="Cuorgnè\nAlessandria\n")
    with pytest.raises(fonte.Blocked, match="Torino"):
        fonte.build(tmp_path / "out", ata_file=ata, ada_file=ada_path, municipalities=TOWNS)


def test_download_reads_page_links_and_rejects_html(tmp_path):
    page = ('<html><a href="/web/media/90001/download">Elenco dei Comuni ATA</a>'
            '<a href="/web/media/90002/download">Elenco Comuni ADA Piemonte</a>'
            '<a href="/web/media/1/download">Delibera Cipe n. 87</a></html>')
    served = {fonte.PAGE_URL: page.encode(),
              "https://www.regione.piemonte.it/web/media/90001/download": ATA_TEXT.encode(),
              "https://www.regione.piemonte.it/web/media/90002/download": ADA_CSV.encode("cp1252")}
    seen = []

    def opener(request, timeout):
        seen.append((request.full_url, request.get_header("User-agent")))
        return io.BytesIO(served[request.full_url])

    manifest = fonte.build(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert [url for url, _ in seen][1:] == [k for k in served][1:]
    assert all(agent == fonte.USER_AGENT for _, agent in seen)
    assert manifest["origins"]["ADA"]["origine"] == "download"
    assert _rows(tmp_path / "out")["001098"]["ADA_valore"] == "Alto disagio abitativo"

    served["https://www.regione.piemonte.it/web/media/90002/download"] = b"<!DOCTYPE html><p>errore</p>"
    with pytest.raises(fonte.Blocked, match="pagina web"):
        fonte.build(tmp_path / "out2", municipalities=TOWNS, opener=opener)


def test_page_unreadable_uses_known_links(tmp_path):
    def opener(request, timeout):
        if request.full_url == fonte.PAGE_URL:
            raise OSError("403")
        return io.BytesIO({fonte.ATA_URL: ATA_TEXT, fonte.ADA_URL: ADA_CSV}[request.full_url].encode())

    manifest = fonte.build(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert manifest["origins"]["ATA"]["url"] == fonte.ATA_URL


def test_old_xls_and_plain_names_normalise():
    with pytest.raises(fonte.Blocked, match="xlsx o CSV"):
        fonte.rows_from_bytes(b"\xd0\xcf\x11\xe0rest", "x")
    assert fonte.normal("Cuorgnè") == fonte.normal("CUORGNE'") == "CUORGNE"


def _pdf(lines):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
        {NameObject("/F1"): writer._add_object(font)})})
    body = "BT /F1 12 Tf 72 800 Td " + " ".join(f"({line}) Tj 0 -16 Td" for line in lines) + " ET"
    stream = DecodedStreamObject()
    stream.set_data(body.encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_pdf_lists_are_read_as_text(tmp_path):
    (tmp_path / "ata.pdf").write_bytes(_pdf(["PIEMONTE", "Torino", "Cuorgne'"]))
    (tmp_path / "ada.pdf").write_bytes(_pdf(["Castellamonte TO Medio disagio abitativo",
                                             "Cuorgne' TO Alto disagio abitativo"]))
    manifest = fonte.build(tmp_path / "out", ata_file=tmp_path / "ata.pdf", ada_file=tmp_path / "ada.pdf",
                           municipalities=TOWNS)
    rows = _rows(tmp_path / "out")
    assert manifest["origins"]["ATA"]["formato"] == "pdf" and rows["001098"]["ATA_valore"] == "Sì"
    assert rows["001066"]["ADA_valore"] == "Medio disagio abitativo"
