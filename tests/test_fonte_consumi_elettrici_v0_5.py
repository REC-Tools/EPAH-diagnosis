from __future__ import annotations

import csv
import io
import json
import zipfile

import pytest

from epah_diagnosis import fonte_consumi_elettrici_v0_5 as mod

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
HEADER = ["Anno", "Mese", "Regione", "Provincia", "Residenza", "Classe potenza", "Mercato",
          "Numero clienti", "Prelievo medio mensile (kWh)"]


def _num(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _zip(path, rows, header=HEADER, member="prelievi.csv", encoding="utf-8"):
    text = io.StringIO()
    writer = csv.writer(text, delimiter=";", lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("leggimi.txt", "nota senza colonne\n")
        archive.writestr(member, text.getvalue().encode(encoding))
    return path


def _province_rows(year=2024, months=range(1, 13), italy=True, torino=200.0, italia=220.0):
    rows = []
    for month in months:
        rows.append([year, month, "Piemonte", "Torino", "Residente", "Totale", "Totale", "", _num(torino)])
        rows.append([year, month, "Piemonte", "Torino", "Non residente", "Totale", "Totale", "", _num(999)])
        rows.append([year, month, "Piemonte", "Cuneo", "Residente", "Totale", "Totale", "", _num(150)])
        if italy:
            rows.append([year, month, "Italia", "Italia", "Residente", "Totale", "Totale", "", _num(italia)])
    return rows


def _read(folder):
    with (folder / mod.TABLE).open(encoding="utf-8") as stream:
        rows = {row["codice_istat"]: row for row in csv.DictReader(stream)}
    return rows, json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def test_same_provincial_value_for_every_comune_with_ratio(tmp_path):
    source = _zip(tmp_path / "prov.zip", _province_rows())
    manifest = mod.build(tmp_path / "out", files=[source], municipalities=TOWNS)
    rows, saved = _read(tmp_path / "out")
    assert manifest["coverage"] == "3/3" and saved["publication_allowed"] is False
    assert saved["origin"] == "file_locale" and saved["method_to_confirm"] is True
    assert saved["result"]["torino_kwh"] == pytest.approx(2400) and saved["result"]["italia_kwh"] == pytest.approx(2640)
    assert {row[f"{mod.ITEM_ID}_valore"] for row in rows.values()} == {"2.400 kWh/anno per cliente residente"}
    row = rows["001133"]
    assert "Rapporto Torino/Italia 0,91" in row[f"{mod.ITEM_ID}_dettaglio"] and row[f"{mod.ITEM_ID}_anno"] == "2024"
    assert "non del Comune; non include il riscaldamento" in row[f"{mod.ITEM_ID}_nota"]
    assert row["rapporto_torino_italia"] == "0.9091" and row[f"{mod.ITEM_ID}_segnala"] == "False"
    assert saved["input_files"][0]["sha256"] == mod._sha_file(source)
    assert saved["input_files"][0]["members"][0]["ignored"]  # the text file without columns is skipped


def test_national_value_missing_without_italy_row_or_weights(tmp_path):
    source = _zip(tmp_path / "prov.zip", _province_rows(italy=False))
    mod.build(tmp_path / "out", files=[source], municipalities=TOWNS)
    rows, saved = _read(tmp_path / "out")
    row = rows["001007"]
    assert row[f"{mod.ITEM_ID}_valore"].startswith("2.400") and row["rapporto_torino_italia"] == ""
    assert "non calcolabile" in row[f"{mod.ITEM_ID}_dettaglio"] and row[f"{mod.ITEM_ID}_segnala"] == "True"
    assert saved["result"]["italia_method"].startswith("mancante")


def test_weighted_values_from_classes_and_all_regions(tmp_path):
    prov = []
    for month in range(1, 13):
        prov.append([2023, month, "Piemonte", "001", "SI", "<=3 kW", "Tutela", "300", "100"])
        prov.append([2023, month, "Piemonte", "001", "SI", ">3 kW", "Libero", "100", "300"])
        prov.append([2023, month, "Piemonte", "001", "NO", ">3 kW", "Libero", "100", "900"])
    regions = []
    for month in range(1, 13):
        for index in range(20):
            regions.append([2023, month, f"Regione {index}", "SI", "Totale", "Totale", "10", "200" if index else "400"])
    region_header = ["Anno", "Mese", "Regione", "Residenza", "Classe potenza", "Mercato", "Numero clienti",
                     "Prelievo medio mensile (kWh)"]
    files = [_zip(tmp_path / "prov.zip", prov), _zip(tmp_path / "reg.zip", regions, header=region_header)]
    manifest = mod.build(tmp_path / "out", files=files, municipalities=TOWNS)
    result = manifest["result"]
    assert result["torino_monthly"]["01"] == pytest.approx(150) and result["torino_kwh"] == pytest.approx(1800)
    assert result["italia_kwh"] == pytest.approx(12 * 210) and "regioni" in result["italia_method"]
    assert "media pesata" in result["torino_method"]


def test_too_few_regions_do_not_make_a_national_value(tmp_path):
    regions = [[2023, m, f"R{i}", "Residente", "Totale", "Totale", "10", "200"] for m in range(1, 13) for i in range(5)]
    header = ["Anno", "Mese", "Regione", "Residenza", "Classe potenza", "Mercato", "Numero clienti", "Prelievo medio"]
    files = [_zip(tmp_path / "prov.zip", _province_rows(year=2023, italy=False)),
             _zip(tmp_path / "reg.zip", regions, header=header)]
    manifest = mod.build(tmp_path / "out", files=files, municipalities=TOWNS)
    assert manifest["result"]["ratio"] is None


def test_incomplete_year_and_year_choice(tmp_path, capsys):
    rows = _province_rows(year=2024) + _province_rows(year=2025, months=range(1, 12))
    source = _zip(tmp_path / "prov.zip", rows)
    assert mod.main(["--file", str(source), "--out-dir", str(tmp_path / "a")]) == 0
    assert json.loads((tmp_path / "a" / "manifest.json").read_text(encoding="utf-8"))["result"]["year"] == 2024
    with pytest.raises(SystemExit) as stop:
        mod.main(["--file", str(source), "--anno", "2025", "--out-dir", str(tmp_path / "b")])
    assert stop.value.code == 2 and not (tmp_path / "b").exists()
    assert "BLOCKED" in capsys.readouterr().err


def test_unknown_layout_lists_columns(tmp_path, capsys):
    source = _zip(tmp_path / "x.zip", [["2024", "1", "Torino", "12"]],
                  header=["Anno", "Mese", "Provincia", "Prelievo medio mensile"])
    with pytest.raises(SystemExit):
        mod.main(["--file", str(source), "--out-dir", str(tmp_path / "out")])
    err = capsys.readouterr().err
    assert "BLOCKED" in err and "residenza" in err and "prelievo_medio_mensile" in err


def test_conflicting_total_rows_block(tmp_path):
    rows = _province_rows() + [[2024, 3, "Piemonte", "TO", "Residente", "Totale", "Totale", "", "1,0"]]
    with pytest.raises(mod.Blocked, match="valori diversi"):
        mod.build(tmp_path / "out", files=[_zip(tmp_path / "p.zip", rows)], municipalities=TOWNS)


class _Response(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_download_stops_at_the_part_with_torino(tmp_path):
    no_torino = [[r[0], r[1], r[2], "Cuneo", *r[4:]] for r in _province_rows()]
    archives = {"Dati_regione_2024.zip": _zip(tmp_path / "r.zip", no_torino),
                "Dati_provincia_2024_-_Parte_I.zip": _zip(tmp_path / "p1.zip", no_torino),
                "Dati_provincia_2024_-_Parte_II.zip": _zip(tmp_path / "p2.zip", _province_rows())}
    calls = []

    def opener(request, timeout):
        calls.append((request.full_url, request.get_header("User-agent")))
        return _Response(archives[request.full_url.rsplit("/", 1)[1]].read_bytes())

    manifest = mod.build(tmp_path / "out", year=2024, municipalities=TOWNS, opener=opener, cache=tmp_path / "cache")
    assert [url.rsplit("/", 1)[1] for url, _ in calls] == list(archives)
    assert {agent for _, agent in calls} == {"EPAH-diagnosis/0.5"}
    assert manifest["origin"] == "download" and manifest["result"]["torino_kwh"] == pytest.approx(2400)
    assert manifest["input_files"][-1]["url"].startswith(mod.BASE)


def test_cp1252_csv_and_xlsx_members(tmp_path):
    rows = [[2024, m, "Piemonte", "Città metropolitana di Torino", "Residente", "Totale", "Totale", "", "200,0"]
            for m in range(1, 13)]
    source = _zip(tmp_path / "cp.zip", rows, encoding="cp1252")
    assert mod.build(tmp_path / "a", files=[source], municipalities=TOWNS)["result"]["torino_kwh"] == pytest.approx(2400)
    from openpyxl import Workbook
    book = Workbook()
    book.active.append(HEADER)
    for row in rows:
        book.active.append([*row[:-1], 200.0])
    buffer = io.BytesIO()
    book.save(buffer)
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as archive:
        archive.writestr("dati.xlsx", buffer.getvalue())
    manifest = mod.build(tmp_path / "b", files=[tmp_path / "x.zip"], municipalities=TOWNS)
    assert manifest["result"]["torino_kwh"] == pytest.approx(2400)
