"""Synthetic tests for `epah fonti patto-sindaci` (no network, no real data)."""
from __future__ import annotations

import csv
from datetime import date
import json

import pytest

from epah_diagnosis import fonte_patto_sindaci_v0_5 as ps
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis.online_previews_v0_5 import load_previews

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
TODAY = date(2026, 12, 7)


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _write(path, rows, delimiter=","):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=ps.COLUMNS, delimiter=delimiter, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def _filled(tmp_path):
    template = ps.write_template(tmp_path / "dati", TOWNS)
    rows = _rows(template)
    rows[0].update(firmatario="si", aderisce_tramite="Unione di prova", id_scheda_firmatario="99901",
                   anno_adesione="2012", impegno="2030", data_piano_azione="2016-05-10",
                   data_ultimo_monitoraggio="2020-03-01", misure_poverta_energetica="si",
                   descrizione_misure="Sportello energia sintetico", data_verifica="2026-11-30",
                   url_fonte="https://eu-mayors.ec.europa.eu/en/signatory/99901")
    rows[1].update(firmatario="no", url_fonte=ps.LIST_URL, data_verifica="2026-11-30")
    return _write(template, rows), rows


def test_template_has_27_style_rows_and_is_never_overwritten(tmp_path):
    template = ps.write_template(tmp_path, TOWNS)
    rows = _rows(template)
    assert list(rows[0]) == ps.COLUMNS
    assert [(r["codice_istat"], r["firmatario"]) for r in rows] == [(c, "da_verificare") for c in sorted(TOWNS)]
    assert all(r["id_scheda_firmatario"] == r["data_verifica"] == "" for r in rows)
    template.write_text("modificato a mano", encoding="utf-8")
    with pytest.raises(FileExistsError):
        ps.write_template(tmp_path, TOWNS)
    assert template.read_text(encoding="utf-8") == "modificato a mano"


def test_real_registry_template_has_27_comuni(tmp_path):
    rows = _rows(ps.write_template(tmp_path))
    assert len(rows) == 27 and len({r["codice_istat"] for r in rows}) == 27


def test_fresh_template_passes_check_but_blocks_preview(tmp_path):
    template = ps.write_template(tmp_path, TOWNS)
    assert ps.check(template, TOWNS, TODAY).errors == []
    with pytest.raises(ValueError, match="Nessun Comune verificato"):
        ps.build(template, tmp_path / "out", TOWNS, TODAY)
    assert not (tmp_path / "out").exists()


def test_check_reports_problems_row_by_row(tmp_path):
    template, rows = _filled(tmp_path)
    rows[0].update(data_piano_azione="10/05/2016", url_fonte="https://eu-mayors.ec.europa.eu/en/signatory/1",
                   impegno="2040", data_verifica="")
    rows[1].update(impegno="2030", misure_poverta_energetica="si")  # details for a non-signatory
    rows[2].update(firmatario="forse", note="?")
    errors = ps.check(_write(template, rows), TOWNS, TODAY).errors
    text = "\n".join(errors)
    assert "Riga 2 (001007 Alpette): data_piano_azione: '10/05/2016' sembra GG/MM/AAAA" in text
    assert "Riga 2 (001007 Alpette): data_verifica obbligatorio quando firmatario=si" in text
    assert "scheda 1, id_scheda_firmatario è 99901" in text and "impegno='2040'" in text
    assert "Riga 3 (001029 Borgiallo): firmatario=no ma compilati impegno" in text
    assert "misure_poverta_energetica deve restare vuoto o non_indicato" in text
    assert "Riga 4 (001133 Levone): note='?' è un segnaposto" in text
    assert "firmatario='forse'" in text


def test_check_rows_columns_dates_and_excel_quirks(tmp_path):
    template, rows = _filled(tmp_path)
    rows[0]["data_verifica"] = "2027-01-01"
    rows[1]["codice_istat"] = "1029"  # leading zeros lost by Excel
    result = ps.check(_write(tmp_path / "excel.csv", rows[:2], delimiter=";"), TOWNS, TODAY)
    assert any("data_verifica: '2027-01-01' è nel futuro" in e for e in result.errors)
    assert any("mancano 001133" in e for e in result.errors)
    assert any("'1029' letto come '001029'" in w for w in result.warnings)
    (tmp_path / "bad.csv").write_text("codice,nome\n001007,Alpette\n", encoding="utf-8")
    [error] = ps.check(tmp_path / "bad.csv", TOWNS, TODAY).errors
    assert error.startswith("Colonne mancanti: codice_istat") and "Colonne trovate: codice, nome" in error


def test_preview_items_and_missing_values(tmp_path):
    template, _ = _filled(tmp_path)
    folder = tmp_path / "fonti" / "patto-sindaci-20261207-100000"
    manifest = ps.build(template, folder, TOWNS, TODAY)
    assert manifest["origin"] == "file_locale" and manifest["verified_rows"] == "2/3"
    assert manifest["publication_allowed"] is False and manifest["no_ranking"] is True
    assert [i["id"] for i in manifest["preview"]["items"]] == ["PS01", "PS02", "PS03"]
    assert all(("pprossima" in i["note"] or "escrive" in i["note"]) for i in manifest["preview"]["items"])
    assert manifest["raw_sha256"]["patto_sindaci_compilato.csv"] == out.sha256(template.read_bytes())
    rows = {r["codice_istat"]: r for r in _rows(folder / ps.TABLE)}
    alpette, borgiallo, levone = rows["001007"], rows["001029"], rows["001133"]
    assert alpette["PS01_valore"] == "Sì" and "tramite Unione di prova" in alpette["PS01_dettaglio"]
    assert "impegno 2030" in alpette["PS01_dettaglio"] and alpette["PS01_segnala"] == "True"
    assert alpette["PS02_valore"] == "2016-05-10" and "PAESC" in alpette["PS02_dettaglio"]
    assert alpette["PS03_valore"] == "Sì" and alpette["PS03_dettaglio"] == "Sportello energia sintetico"
    assert borgiallo["PS01_valore"] == "No" and borgiallo["PS02_valore"] == "non risulta"
    assert borgiallo["PS03_valore"] == "Non indicato"
    assert levone["PS01_valore"] == "Da verificare" and levone["PS01_segnala"] == "True"
    assert "non vale 'No'" in levone["PS01_nota"]
    header = list(alpette)
    assert not any(word in name for name in header for word in ("punteggio", "rank", "classifica"))
    previews = load_previews(tmp_path / "fonti")
    assert previews["by_code"]["001007"][0]["value"] == "Sì"


def test_cli_actions(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ps.out, "registry", lambda: TOWNS)
    assert ps.main(["modello", "--dir", str(tmp_path / "dati")]) == 0
    template = tmp_path / "dati" / ps.TEMPLATE_NAME
    assert "Modello creato" in capsys.readouterr().out
    with pytest.raises(SystemExit) as stop:
        ps.main(["modello", "--dir", str(tmp_path / "dati")])
    assert stop.value.code == 2 and "non lo sovrascrivo" in capsys.readouterr().err
    rows = _rows(template)
    rows[0].update(firmatario="si")
    _write(template, rows)
    assert ps.main(["controlla", str(template)]) == 2
    printed = capsys.readouterr().out
    assert "ERRORE  Riga 2 (001007 Alpette): url_fonte obbligatorio" in printed and "BLOCKED" in printed
    rows[0].update(firmatario="no", url_fonte=ps.LIST_URL, data_verifica="2025-11-30")
    _write(template, rows)
    assert ps.main(["controlla", str(template)]) == 0
    out_dir = tmp_path / "anteprima"
    assert ps.main([str(template), "--out-dir", str(out_dir)]) == 0
    assert "BOZZA TECNICA" in capsys.readouterr().out
    assert json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))["coverage"] == "3/3"
