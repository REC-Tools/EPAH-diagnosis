"""Synthetic tests for `epah fonti reddito-lavoro` (no network, invented incomes)."""
from __future__ import annotations

import csv

import pytest

from epah_diagnosis import fonte_reddito_lavoro_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = ("Anno di imposta;Codice Istat Comune;Denominazione Comune;Numero contribuenti;"
          "Reddito da lavoro dipendente e assimilati - Frequenza;"
          "Reddito da lavoro dipendente e assimilati - Ammontare in euro;Reddito complessivo - Frequenza;"
          "Reddito complessivo - Ammontare in euro;Reddito complessivo da 0 a 10000 euro - Frequenza")
ROWS = ["2024;1007;ALPETTE;300;200;4000000;300;9000000;50", "2024;001029;BORGIALLO;90;11;200000;90;1800000;20",
        "2024;001098;CUORGNE';900;;;900;18000000;90"]


def _run(tmp_path, rows=ROWS, header=HEADER, name="Redditi_IRPEF_CSV_2024.csv", **options):
    path = tmp_path / name
    path.write_text("\n".join([header, *rows]) + "\n", encoding="latin-1")
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS, **options)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_mean_is_per_person_with_a_wage_not_per_taxpayer(tmp_path):
    manifest, rows = _run(tmp_path)
    row = rows["001007"]
    assert row["reddito_lavoro_dipendente_valore"] == "20.000 €"
    assert row["reddito_lavoro_dipendente_dettaglio"].startswith("4.000.000 € su 200 persone")
    assert (row["reddito_lavoro_medio_euro"], row["lavoratori_dipendenti"]) == ("20000.00", "200")
    assert row["reddito_lavoro_dipendente_segnala"] == "False"
    assert "meno di 100 lavoratori" in rows["001029"]["reddito_lavoro_dipendente_nota"]
    for code in ("001098", "001133"):  # empty cells; not in the file
        assert rows[code]["reddito_lavoro_dipendente_valore"] == ""
        assert "non vale zero" in rows[code]["reddito_lavoro_dipendente_nota"]
    assert manifest["missing_codes"] == ["001098", "001133"] and manifest["reference_year"] == "2024"
    assert manifest["publication_allowed"] is False
    assert "Non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


@pytest.mark.parametrize("options, message", [
    ({"header": HEADER.replace("lavoro dipendente", "lavoro autonomo")}, "colonna MEF non trovata"),
    ({"rows": ROWS + ROWS[:1]}, "due volte"),
    ({"name": "redditi.csv"}, "--anno"),
])
def test_an_unexpected_file_stops_the_run(tmp_path, options, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, **options)
    assert not (tmp_path / "out").exists()


def test_discovery_and_missing_file_without_traceback(tmp_path, capsys):
    assert registry.discovered()["reddito-lavoro"] == "fonte_reddito_lavoro_v0_5"
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "2024.zip"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
