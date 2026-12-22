"""Synthetic tests for `epah fonti redditi-mef` (no network, no real data)."""
from __future__ import annotations

import csv
import io
import json
import zipfile

import pytest

from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonte_redditi_mef_v0_5 as fonte
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis import workflow_cli as cli
from epah_diagnosis.fonti_atlante_v0_6 import atlas_series

TOWNS = out.registry()
CODES = sorted(TOWNS)
HEADER = ("Anno di imposta;Codice catastale;Codice Istat Comune;Denominazione Comune;Sigla Provincia;Regione;"
          "Codice Istat Regione;Numero contribuenti;Reddito da pensione - Frequenza;"
          "Reddito da pensione - Ammontare in euro;Reddito complessivo - Frequenza;"
          "Reddito complessivo - Ammontare in euro;"
          "Reddito complessivo minore o uguale a zero euro - Frequenza;"
          "Reddito complessivo da 0 a 10000 euro - Frequenza;"
          "Reddito complessivo da 10000 a 15000 euro - Frequenza")
MISSING = CODES[-1]          # absent from the file
NO_PENSION = CODES[1]        # empty pension cell
SMALL = CODES[2]             # 80 taxpayers


def _row(index, code):
    taxpayers = 80 if code == SMALL else 1000
    pension = "" if code == NO_PENSION else str(taxpayers * (4000 + index * 100))
    # Codice ISTAT as an integer for the first row (leading zeros dropped, as in some MEF files).
    shown = str(int(code)) if index == 0 else code
    return (f"2024;X{index:03d};{shown};{TOWNS[code].upper()};TO;Piemonte;1;{taxpayers};{taxpayers // 3};"
            f"{pension};{taxpayers};{taxpayers * 20000};5;100;100")


def _csv(header=HEADER) -> str:
    rows = [_row(i, c) for i, c in enumerate(CODES) if c != MISSING]
    rows.append("2024;Z999;001272;TORINO;TO;Piemonte;1;500000;1;1;500000;1;1;1;1")   # outside the 27
    return "\n".join(["Redditi e principali variabili IRPEF (dati sintetici)", header, *rows]) + "\n"


def _zip(tmp_path, text, name="Redditi_e_principali_variabili_IRPEF_su_base_comunale_CSV_2024.zip"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("leggimi.csv", "nota\n")
        archive.writestr("Redditi_comunali_2024.csv", text)
    return path


def _rows(folder):
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_registered_and_decidable():
    assert registry.sources()["redditi-mef"] == "fonte_redditi_mef_v0_5"
    assert dec.indicators()["redditi-mef"] == "redditi-mef"


def test_mean_income_and_pension_share_with_missing_values(tmp_path):
    folder = tmp_path / "fonti" / "redditi-mef-20261214-100000"
    manifest = fonte.run(folder, file=_zip(tmp_path, _csv()), municipalities=TOWNS)
    assert manifest["tax_year"] == "2024" and manifest["coverage"] == "26/27"
    assert manifest["publication_allowed"] is False and manifest["preview"]["prefix"] == "redditi-mef"
    rows = _rows(folder)
    first = rows[CODES[0]]                                                     # code read without leading zeros
    assert first["reddito_medio_valore"] == "20.000 €"
    assert first["reddito_medio_dettaglio"] == "20.000.000 € su 1.000 contribuenti"
    assert first["quota_reddito_pensione_valore"] == "20,0 %"                  # 4.000.000 / 20.000.000
    assert first["reddito_medio_segnala"] == "False"
    assert rows[NO_PENSION]["reddito_medio_valore"] == "20.000 €"
    assert rows[NO_PENSION]["quota_reddito_pensione_valore"] == ""             # missing, never zero
    assert "non vale zero" in rows[NO_PENSION]["quota_reddito_pensione_nota"]
    assert rows[SMALL]["reddito_medio_segnala"] == "True" and "meno di 100" in rows[SMALL]["reddito_medio_nota"]
    assert rows[MISSING]["reddito_medio_valore"] == "" and rows[MISSING]["reddito_medio_segnala"] == "True"
    assert manifest["missing_codes"] == {"reddito_medio": [MISSING],
                                         "quota_reddito_pensione": sorted([MISSING, NO_PENSION]),
                                         "pensione_media": sorted([MISSING, NO_PENSION])}
    # 4.000.000 € over 333 pensioners; the small Comune has 26 pensioners.
    assert first["pensione_media_valore"] == "12.012 €" and first["pensione_media_segnala"] == "False"
    assert first["pensione_media_dettaglio"] == "4.000.000 € su 333 contribuenti con reddito da pensione"
    assert "meno di 50 pensionati" in rows[SMALL]["pensione_media_nota"]
    assert rows[NO_PENSION]["pensione_media_valore"] == ""
    assert "001272" not in rows


def test_a_missing_column_stops_and_lists_the_file_columns(tmp_path):
    header = HEADER.replace("Reddito da pensione - Ammontare in euro", "Pensioni - Ammontare")
    with pytest.raises(ValueError, match="Reddito da pensione - Ammontare in euro.*Colonne del file:.*Pensioni"):
        fonte.run(tmp_path / "x", file=_zip(tmp_path, _csv(header)), municipalities=TOWNS)
    assert not (tmp_path / "x").exists()


def test_values_enter_the_atlas_from_the_machine_columns(tmp_path):
    fonti = tmp_path / "fonti"
    fonte.run(fonti / "redditi-mef-20261214-100000", file=_zip(tmp_path, _csv()), municipalities=TOWNS)
    preview = dec.latest_preview(fonti, "redditi-mef")
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [{
        "indicatore": "redditi-mef", "decisione": "approvato", "scelta": "", "atlante": True,
        "voci_approvate": ["reddito_medio", "quota_reddito_pensione"], "approvato_da": "Persona di prova",
        "ruolo": "manutentore", "data": "2026-12-14", "origine": "comando", "note": "", "limiti_aperti": [],
        "dati_verificati": {"cartella": preview.folder.name, "tabella_sha256": preview.sha256}}]}),
        encoding="utf-8")
    indicators, values, evidence, _ = atlas_series(fonti, register, TOWNS)
    by_id = {i["id"]: i for i in indicators}
    assert by_id["reddito_medio"]["unit"] == "€ per contribuente" and by_id["reddito_medio"]["count"] == 26
    assert by_id["quota_reddito_pensione"]["count"] == 25
    assert values["reddito_medio"][CODES[0]]["value"] == pytest.approx(20000.0)
    assert values["quota_reddito_pensione"][CODES[0]]["value"] == pytest.approx(20.0)
    assert MISSING not in values["reddito_medio"] and NO_PENSION not in values["quota_reddito_pensione"]
    assert evidence["reddito_medio"]["values_from"] == "colonne della tabella"


def test_cli_dispatch_offline(tmp_path, capsys):
    folder = tmp_path / "out"
    assert cli.main(["fonti", "redditi-mef", "--file", str(_zip(tmp_path, _csv())), "--out-dir", str(folder)]) == 0
    text = capsys.readouterr().out
    assert "NON PUBBLICARE" in text and "copertura 26/27" in text and MISSING in text


def test_year_comes_from_the_file_name_or_must_be_given(tmp_path):
    path = _zip(tmp_path, _csv(), name="redditi.zip")
    with pytest.raises(ValueError, match="--anno"):
        fonte.run(tmp_path / "x", file=path, municipalities=TOWNS)
    assert fonte.run(tmp_path / "y", file=path, year="2023", municipalities=TOWNS)["tax_year"] == "2023"


def test_csv_text_reads_a_plain_csv_too():
    text = _csv()
    assert fonte.csv_text(text.encode("latin-1", errors="replace"), "x.csv").startswith("Redditi")
    assert "Codice Istat Comune" in fonte.csv_text(io.BytesIO(text.encode()).getvalue(), "x.csv")
