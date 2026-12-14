"""Gas (H12), residents beyond 1 km (H27) and one-person households (H32_1) in the atlas.

Maintainer decision of 2026-12-14: the three BUILTIN previews write the "preview"
block of the `fonte_*` commands, so `epah decisioni` and the atlas can use them.
Synthetic inputs only; a missing value stays absent, never zero or a category.
"""
from __future__ import annotations

import json

import pytest

from epah_diagnosis import bus_stops_1km_v0_5 as near
from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import gas_summary_v0_5 as gas
from epah_diagnosis import istat_household_intake_v0_5 as intake
from epah_diagnosis.fonti_atlante_v0_6 import atlas_series
from epah_diagnosis.online_previews_v0_5 import load_previews

import test_gas_summary_v0_5 as gas_fixtures
import test_istat_household_intake_v0_5 as household_fixtures


def _register(tmp_path, entries):
    path = tmp_path / "decisioni.json"
    path.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                "decisioni": entries}), encoding="utf-8")
    return path


def _approved(name, voci, preview):
    return {"indicatore": name, "decisione": "approvato", "scelta": "", "voci_approvate": voci, "atlante": True,
            "approvato_da": "Persona di prova", "ruolo": "manutentore", "data": "2026-12-14", "origine": "comando",
            "dati_verificati": {"cartella": preview.folder.name, "tabella_sha256": preview.sha256},
            "note": "", "limiti_aperti": []}


def test_the_three_commands_are_decidable_with_their_folder_prefix():
    known = dec.indicators()
    assert known["gas"] == "gas" and known["istat-famiglie"] == "istat-famiglie"
    assert known["fermate-1km"] == "distanza-fermate"


def test_gas_network_enters_the_atlas_as_category_and_absent_comuni_stay_missing(tmp_path):
    fonti = tmp_path / "work" / "fonti"
    gas.build(fonti / "gas-20261214-100000", years=[2024], registry=gas_fixtures.registry(tmp_path),
              fetch=gas_fixtures.fetcher(gas_fixtures.gas_csv({2024: 25}), []), now=gas_fixtures.CLOCK,
              root=tmp_path, households=None)
    preview = dec.latest_preview(fonti, "gas")
    assert preview is not None and [i["id"] for i in preview.manifest["preview"]["items"]] == ["H12", "H06_gas"]
    rows = {r["codice_istat"]: r for r in preview.rows()}
    codes = gas_fixtures.CODES
    assert rows[codes[0]]["H12_valore"] == "Presente"
    assert rows[codes[1]]["H12_valore"] == "Non indicato dalla fonte" and rows[codes[1]]["H12_segnala"] == "True"
    assert rows[codes[26]]["H12_valore"] == "" and "non vale zero" in rows[codes[26]]["H12_nota"]
    register = _register(tmp_path, [_approved("gas", ["H12"], preview)])
    names = {c: f"SYNTHETIC COMUNE {i:02d}" for i, c in enumerate(codes, 1)}
    indicators, values, _, missing = atlas_series(fonti, register, names)
    [h12] = [i for i in indicators if i["id"] == "H12"]
    assert h12["unit"] == "categoria" and h12["count"] == 25
    assert set(h12["categories"]) == {"Presente", "Non indicato dalla fonte"}
    assert codes[25] not in values["H12"] and codes[26] not in values["H12"]       # absent, not a category
    assert "H06_gas" not in values                                                 # consumption stays out


def test_gas_declared_not_in_gas_is_the_signal_category(tmp_path):
    row = {"rete_gas": "comune_non_in_gas_secondo_la_fonte", "distributori": "", "anno_distributore": "2020",
           "anno": "2025", "stato_consumo_domestico": "observed", "consumo_domestico_per_famiglia": "",
           "consumo_domestico": "1000", "anno_famiglie": ""}
    cells = gas.preview_cells(row)
    assert cells["H12_valore"] == "Comune non in gas" and cells["H12_anno"] == "2020"
    assert "legna, GPL, gasolio" in cells["H12_nota"]
    versi = json.loads((dec.ROOT / "docs" / "v0_5_versi_segnali.json").read_text(encoding="utf-8"))["versi"]
    assert versi["H12"] == {"verso": "categoria", "categorie": ["Comune non in gas"],
                            "nota": versi["H12"]["nota"]}


def test_residents_beyond_one_km_and_missing_population():
    cells = near.h27_cells(p=600, p_in=450, s=4, s_in=3)
    assert cells["H27_valore"] == "25,0 %" and cells["H27_segnala"] == "False"
    assert cells["H27_dettaglio"] == "150 su 600 residenti oltre 1 km; 1 su 4 sezioni"
    empty = near.h27_cells(p=0, p_in=0, s=2, s_in=0)
    assert empty["H27_valore"] == "" and empty["H27_segnala"] == "True" and "non vale zero" in empty["H27_nota"]


def test_one_person_households_enter_the_atlas_as_numbers(tmp_path):
    structure, data = household_fixtures.files(tmp_path)
    fonti = tmp_path / "fonti"
    manifest = intake.acquire(fonti / "istat-famiglie-20261214-100000", structure_file=structure, data_file=data)
    assert manifest["preview"]["complete"] is True and manifest["preview"]["prefix"] == "istat-famiglie"
    preview = dec.latest_preview(fonti, "istat-famiglie")
    first = preview.rows()[0]
    assert first["H32_1_valore"] == "40,0 %" and first["H32_1_dettaglio"] == "40 su 100 famiglie"
    assert "anziani" in first["H32_1_nota"] and first["quota_1_componente_pct"] == "40.0"   # raw column kept
    register = _register(tmp_path, [_approved("istat-famiglie", ["H32_1"], preview)])
    names = {r["codice_istat"]: r["comune"] for r in preview.rows()}
    indicators, values, _, _ = atlas_series(fonti, register, names)
    [h32] = [i for i in indicators if i["id"] == "H32_1"]
    assert h32["unit"] == "% delle famiglie" and h32["count"] == 27
    assert values["H32_1"][first["codice_istat"]]["value"] == pytest.approx(40.0)


def test_old_folders_without_preview_block_keep_their_dashboard_cards_once(tmp_path):
    fonti = tmp_path / "fonti"
    structure, data = household_fixtures.files(tmp_path)
    old = fonti / "istat-famiglie-20261201-100000"   # written before 2026-12-14: no "preview" block
    intake.acquire(old, structure_file=structure, data_file=data)
    manifest = json.loads((old / "manifest.json").read_text(encoding="utf-8"))
    del manifest["preview"]
    (old / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    first = household_fixtures.CODES[0]
    ids = [i["id"] for i in load_previews(fonti, None)["by_code"][first]]
    assert ids.count("H32_1") == 1 and ids.count("H32_5") == 1      # legacy cards still shown
    intake.acquire(fonti / "istat-famiglie-20261214-100000", structure_file=structure, data_file=data)
    cards = [i for i in load_previews(fonti, None)["by_code"][first] if i["id"] == "H32_1"]
    assert [c["value"] for c in cards] == ["40,0 %"]                 # new block only, no duplicate
