"""Synthetic tests for `epah fonti pm10-legna` (no network, invented values)."""
from __future__ import annotations

import csv
import io
import json

import pytest

from epah_diagnosis import fonte_pm10_legna_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis.fonti_atlante_v0_6 import item_values

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}


def _payload(rows, **extra) -> bytes:
    features = [{"attributes": {"istat": c, "nome_com": n, "anno": y, "p2l": v}} for c, n, y, v in rows]
    return json.dumps({"features": features, "padding": "x" * 100, **extra}).encode()


ROWS = [("001007", "Alpette", 2019, 3.0), ("001007", "Alpette", 2015, 9.0),
        ("001029", "Borgiallo", 2019, 0.0), ("001029", "Borgiallo", 2015, 1.0)]


@pytest.fixture
def households(tmp_path):
    """Invented ISTAT folder: 2020 (used with 2019 emissions) and 2025 (too far)."""
    folder = tmp_path / "istat-famiglie-20260101-000000"
    folder.mkdir()
    lines = ["REF_AREA,NUM_MEMB,TIME_PERIOD,OBS_VALUE"]
    for code, old, new in (("001007", 150, 300), ("001029", 80, 90), ("001133", 200, 210)):
        lines += [f"{code},TOT,2020,{old}", f"{code},N1,2020,7", f"{code},TOT,2025,{new}"]
    (folder / fonte.HOUSEHOLD_RAW).write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "codebook.json").write_text(json.dumps({
        "dimension": "NUM_MEMB", "total_code": "TOT", "years_complete_27": ["2020", "2025"]}), encoding="utf-8")
    return folder


def _run(tmp_path, households, data, **kwargs):
    path = tmp_path / "irea.json"
    path.write_bytes(data)
    manifest = fonte.run(tmp_path / "out", file=path, households=households, municipalities=TOWNS, **kwargs)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_kg_per_family_uses_latest_emissions_and_the_nearest_household_year(tmp_path, households):
    manifest, rows = _run(tmp_path, households, _payload(ROWS))
    # 3 t = 3000 kg over the 150 families of 2020, not the 300 of 2025
    assert rows["001007"]["pm10_legna_famiglia_valore"] == "20,0 kg per famiglia"
    assert rows["001007"]["pm10_legna_famiglia_dettaglio"] == "3,0 t nel 2019 su 150 famiglie (2020)"
    assert rows["001007"]["pm10_legna_kg_per_famiglia"] == "20.00" and rows["001007"]["famiglie_totali"] == "150"
    assert manifest["emissions_year"] == "2019" and manifest["households_year"] == "2020"
    assert manifest["publication_allowed"] is False and manifest["scientific_approval"] is False


def test_source_zero_stays_zero_and_absent_comune_stays_missing(tmp_path, households):
    manifest, rows = _run(tmp_path, households, _payload(ROWS))
    assert rows["001029"]["pm10_legna_famiglia_valore"] == "0,0 kg per famiglia"
    assert rows["001029"]["pm10_legna_famiglia_segnala"] == "True"  # 80 families: small denominator
    assert rows["001133"]["pm10_legna_famiglia_valore"] == "" and rows["001133"]["pm10_legna_tonnellate"] == ""
    assert "non vale zero" in rows["001133"]["pm10_legna_famiglia_nota"]
    assert manifest["coverage"] == "2/3" and manifest["missing_codes"] == ["001133"]


def test_requested_year_and_unavailable_year(tmp_path, households):
    manifest, rows = _run(tmp_path, households, _payload(ROWS), year="2015")
    assert manifest["emissions_year"] == "2015" and rows["001007"]["pm10_legna_tonnellate"] == "9.0"
    with pytest.raises(ValueError, match="2015, 2019"):
        fonte.run(tmp_path / "b", file=tmp_path / "irea.json", households=households,
                  municipalities=TOWNS, year="2018")


@pytest.mark.parametrize("data, message", [
    (_payload(ROWS + [ROWS[0]]), "più righe"),
    (_payload(ROWS, exceededTransferLimit=True), "incompleta"),
    (json.dumps({"error": {"code": 400, "message": "Invalid query"}, "padding": "x" * 100}).encode(), "Invalid query"),
    (_payload([("001007", "Alpette", 2019, -1)]), "non valido"),
    (_payload([]), "nessuna riga"),
])
def test_unreliable_answers_stop_the_run(tmp_path, households, data, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, households, data)
    assert not (tmp_path / "out").exists()


def test_missing_households_folder_says_which_command_to_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fonte, "latest_household_run", lambda: None)
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "epah fonti istat-famiglie" in capsys.readouterr().err


def test_download_asks_only_for_the_given_comuni_and_is_discovered(tmp_path, households):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(_payload(ROWS))

    manifest = fonte.run(tmp_path / "out", households=households, municipalities=TOWNS, opener=opener)
    assert len(seen) == 1 and seen[0].startswith(fonte.QUERY_URL) and "001133" in seen[0]
    assert manifest["source_url"] == seen[0] and manifest["raw_sha256"]
    assert registry.discovered()["pm10-legna"] == "fonte_pm10_legna_v0_5"


def test_atlas_reads_the_numeric_column_and_keeps_missing_apart_from_zero(tmp_path, households):
    _, rows = _run(tmp_path, households, _payload(ROWS))
    values = item_values("pm10_legna_famiglia", list(rows.values()))
    assert values["values"] == {"001007": 20.0, "001029": 0.0}  # Levone is missing, never zero
    assert values["unit"] == "kg di PM10 all'anno per famiglia" and values["from"] == "colonne della tabella"
