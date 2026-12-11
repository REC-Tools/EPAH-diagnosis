"""Synthetic tests for `epah fonti ondate-calore-freddo` (no network, no real data)."""
from __future__ import annotations

import csv
import json
import zipfile

import numpy as np
import pytest
import xarray as xr

from epah_diagnosis import fonte_ondate_calore_freddo_v0_5 as fonte
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = out.registry()
CODES = sorted(TOWNS)
TINY, EMPTY = CODES[-2], CODES[-1]


def _square(west, south, size):
    return [[[west, south], [west + size, south], [west + size, south + size], [west, south + size],
             [west, south]]]


def _boundaries(tmp_path):
    """25 squares of 0.2 degrees (4 cell centres each), one tiny Comune, one where the grid is empty."""
    features = []
    for index, code in enumerate(CODES[:-2]):
        west, south = 7.5 + 0.2 * (index % 5), 45.3 + 0.2 * (index // 5)
        features.append((code, _square(round(west, 2), round(south, 2), 0.2)))
    features.append((TINY, _square(7.56, 45.36, 0.02)))  # no centre inside
    features.append((EMPTY, _square(9.0, 44.6, 0.1)))
    path = tmp_path / "confini.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": coords},
         "properties": {"municipality_code": code, "municipality": TOWNS[code], "boundary_year": 2026}}
        for code, coords in features]}), encoding="utf-8")
    return path


def _netcdf(path, variable, years=(2040, 2041), units="day", offset=0.0, attrs=None):
    lat = np.round(np.arange(44.55, 46.6, 0.1), 2)
    lon = np.round(np.arange(7.05, 9.6, 0.1), 2)
    base = (lat[:, None] - 45.0) * 10 + (lon[None, :] - 7.0) + offset
    data = np.stack([base + k for k in range(len(years))]).astype("float32")
    data[:, lat < 45.0, :] = np.nan  # the EMPTY Comune sits on missing cells
    ds = xr.Dataset({variable: (("time", "lat", "lon"), data, {"units": units})},
                    coords={"time": [np.datetime64(f"{y}-01-01") for y in years], "lat": lat, "lon": lon},
                    attrs=attrs or {})
    ds.to_netcdf(path)
    return path


def _run(tmp_path, files, **kwargs):
    folder = tmp_path / "uscita"
    manifest = fonte.build(folder, files, boundaries=_boundaries(tmp_path), **kwargs)
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_heat_and_cold_per_comune_with_declared_cells(tmp_path):
    heat = _netcdf(tmp_path / "HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health")
    cold = _netcdf(tmp_path / "CSD_national_rcp45_mean_v1.0.nc", "CSD_merged", offset=-1.0)
    manifest, rows = _run(tmp_path, [heat, cold], year=2041)
    first = rows[CODES[0]]
    # centres 7.55/7.65 x 45.35/45.45: lat part 4.0 + lon part 0.6, +1 for 2041
    assert first["calore_giorni_anno"] == "5.600" and first["calore_celle"] == "4"
    assert first["ondate_calore_valore"] == "5,6 giorni/anno"
    assert first["ondate_freddo_valore"] == "4,6 giorni/anno"
    assert "scenario RCP4.5" in first["ondate_calore_dettaglio"]
    assert "europea legata alla salute" in first["ondate_calore_dettaglio"]
    assert "nazionale/regionale" in first["ondate_freddo_dettaglio"]
    assert first["ondate_calore_anno"] == "2041 (media 30 anni)" and first["ondate_calore_segnala"] == "False"
    tiny = rows[TINY]
    assert tiny["calore_celle"] == "1" and tiny["calore_metodo"] == "cella_piu_vicina"
    assert "cella più vicina" in tiny["ondate_calore_dettaglio"]
    assert "condivise con 1 altri Comuni" in tiny["ondate_calore_dettaglio"]
    empty = rows[EMPTY]
    assert empty["ondate_calore_valore"] == "" and empty["ondate_calore_segnala"] == "True"
    assert "non vale zero" in empty["ondate_calore_nota"]
    assert manifest["coverage"] == "26/27" and manifest["publication_allowed"] is False
    assert manifest["origin"] == "file_locale" and manifest["grid_to_municipality"]["to_be_confirmed"] is True
    assert manifest["data_nature"] == "climate_model_projection_not_observation"
    assert set(manifest["input_files_sha256"]) == {heat.name, cold.name}
    assert manifest["fields"]["calore"]["central_years_in_file"] == "2040-2041"
    assert "PROIEZIONE" in manifest["preview"]["items"][0]["note"]


def test_only_heat_file_leaves_cold_missing_not_zero(tmp_path):
    heat = _netcdf(tmp_path / "HWD_EU_health_rcp85_mean_v1.0.nc", "HWD_EU_health", years=(2050,))
    manifest, rows = _run(tmp_path, [heat])
    row = rows[CODES[0]]
    assert row["ondate_calore_valore"] and row["ondate_freddo_valore"] == ""
    assert "Nessun file di ondate di freddo" in row["ondate_freddo_nota"]
    assert manifest["preview"]["year"] == "2050" and "RCP8.5" in row["ondate_calore_dettaglio"]


def test_zip_from_cds_is_accepted(tmp_path):
    heat = _netcdf(tmp_path / "HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health", years=(2030,))
    archive = tmp_path / "download.zip"
    with zipfile.ZipFile(archive, "w") as stream:
        stream.write(heat, heat.name)
        stream.writestr("LEGGIMI.txt", "x")
    manifest, rows = _run(tmp_path, [archive])
    assert manifest["fields"]["calore"]["file"] == f"download.zip/{heat.name}"
    assert list(manifest["input_files_sha256"]) == ["download.zip"]


@pytest.mark.parametrize("name,variable,kwargs,year,message", [
    ("HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health", {}, None, "scegliere l'anno centrale con --anno"),
    ("HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health", {}, 1990, "anno centrale 1990 assente"),
    ("HWD_EU_health_rcp45_std_v1.0.nc", "HWD_EU_health", {}, 2040, "deviazione standard"),
    ("HWD_EU_health_mean_v1.0.nc", "HWD_EU_health", {}, 2040, "scenario RCP non indicato"),
    ("HWD_EU_health_rcp45_v1.0.nc", "HWD_EU_health", {}, 2040, "media d'insieme"),
    ("HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health", {"units": "K"}, 2040, "unità"),
    ("dati_rcp45_mean.nc", "indice", {}, 2040, "calore o di freddo"),
])
def test_unclear_files_are_blocked(tmp_path, name, variable, kwargs, year, message):
    path = _netcdf(tmp_path / name, variable, **kwargs)
    with pytest.raises(fonte.Blocked, match=message):
        _run(tmp_path, [path], year=year)
    assert not (tmp_path / "uscita").exists()


def test_two_heat_files_and_ambiguous_variables_are_blocked(tmp_path):
    a = _netcdf(tmp_path / "HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health")
    b = _netcdf(tmp_path / "HWD_national_rcp45_mean_v1.0.nc", "HWD_merged")
    with pytest.raises(fonte.Blocked, match="un solo file per tipo"):
        _run(tmp_path, [a, b], year=2040)
    both = tmp_path / "doppio_rcp45_mean.nc"
    with xr.open_dataset(a) as first, xr.open_dataset(b) as second:
        xr.merge([first, second]).rename({"HWD_EU_health": "x", "HWD_merged": "y"}).to_netcdf(both)
    with pytest.raises(fonte.Blocked, match=r"trovate \['x', 'y'\]"):
        _run(tmp_path, [both], year=2040)


def test_main_without_file_explains_cds_download(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--out-dir", str(tmp_path / "x")])
    assert stop.value.code == 2
    error = capsys.readouterr().err
    assert error.startswith("BLOCKED: Nessun file indicato") and fonte.DATASET_URL in error


def test_main_writes_preview(tmp_path, capsys):
    heat = _netcdf(tmp_path / "HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health")
    code = fonte.main(["--file", str(heat), "--anno", "2040", "--confini", str(_boundaries(tmp_path)),
                       "--out-dir", str(tmp_path / "x")])
    assert code == 0 and (tmp_path / "x" / fonte.TABLE).is_file()
    printed = capsys.readouterr().out
    assert "BOZZA TECNICA" in printed and "Proiezioni climatiche" in printed


def test_command_is_registered():
    assert registry.sources()["ondate-calore-freddo"] == "fonte_ondate_calore_freddo_v0_5"
    assert any("ondate-calore-freddo" in line and "Copernicus" in line for line in registry.help_lines())


def test_cold_file_without_values_is_declared_not_available(tmp_path, capsys):
    heat = _netcdf(tmp_path / "HWD_EU_health_rcp45_mean_v1.0.nc", "HWD_EU_health")
    cold = _netcdf(tmp_path / "CSD_national_rcp45_mean_v1.0.nc", "CSD_merged", offset=np.nan)
    code = fonte.main(["--file", str(heat), "--file", str(cold), "--anno", "2040",
                       "--confini", str(_boundaries(tmp_path)), "--out-dir", str(tmp_path / "x")])
    printed = capsys.readouterr().out
    assert code == 0
    assert "Ondate di calore: 26/27 Comuni con valore" in printed
    assert "Ondate di freddo: 0/27 Comuni con valore, NON DISPONIBILE" in printed
    manifest = json.loads((tmp_path / "x" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["items_coverage"] == {"ondate_calore": "26/27", "ondate_freddo": "0/27"}
    notes = {entry["id"]: entry["note"] for entry in manifest["preview"]["items"]}
    assert notes["ondate_freddo"].startswith("NON DISPONIBILE: 0/27 Comuni con valore (mancante, non zero)")
    assert notes["ondate_calore"].startswith("26/27 Comuni con valore")
    with (tmp_path / "x" / fonte.TABLE).open(encoding="utf-8") as stream:
        assert all(row["ondate_freddo_valore"] == "" for row in csv.DictReader(stream))
