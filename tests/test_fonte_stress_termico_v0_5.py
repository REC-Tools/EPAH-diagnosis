"""Synthetic tests for `epah fonti stress-termico` (no network, invented days)."""
from __future__ import annotations

import csv
import json

from netCDF4 import Dataset
import numpy as np
import pytest

from epah_diagnosis import fonte_stress_termico_v0_5 as fonte
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = out.registry()
CODES = sorted(TOWNS)
LATS, LONS = [45.5, 45.25], [7.25, 7.5, 7.75]  # cell borders at 45.375, 7.375 and 7.625
HEAT = [[40, 40, 100], [40, 40, 100]]
COLD = [[330, 330, 270], [330, 330, 270]]


def _square(west, south, east, north):
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def _boundaries(tmp_path, special):
    """Every Comune is a small square in the first cell, except those in ``special``."""
    inner = {"type": "Polygon", "coordinates": [_square(7.2, 45.45, 7.3, 45.55)]}
    path = tmp_path / "confini.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": special.get(code, inner),
         "properties": {"municipality_code": code, "municipality": TOWNS[code], "boundary_year": 2026}}
        for code in CODES]}), encoding="utf-8")
    return path


def _netcdf(path, *, heat=HEAT, cold=COLD, lost_day=None, masked=None, last_hour=8759, method="time: maximum"):
    with Dataset(path, "w") as ds:
        for name, size in (("time", 1), ("lat", 2), ("lon", 3), ("bnds", 2)):
            ds.createDimension(name, size)
        for name, values, units in (("lat", LATS, "degrees_north"), ("lon", LONS, "degrees_east"),
                                    ("time", [0], "hours since 2025-1-1 00:00:00")):
            variable = ds.createVariable(name, "f8", (name,))
            variable.units, variable[:] = units, values
        ds["time"].calendar, ds["time"].bounds = "proleptic_gregorian", "time_bnds"
        ds.createVariable("time_bnds", "f8", ("time", "bnds"))[:] = [[0, last_hour]]
        for measure, days, cell_methods in zip(fonte.MEASURES, (heat, cold), (method, "time: minimum")):
            days = np.array(days, dtype=float)
            rest = 365 - days
            if lost_day:
                rest[lost_day] -= 1
            for name, grid in ((measure.count, days), (measure.others[0], rest), (measure.others[1], rest * 0)):
                variable = ds.createVariable(name, "f4", ("time", "lat", "lon"), fill_value=-999.0)
                variable.cell_methods = cell_methods
                variable[:] = np.ma.masked_array(grid, mask=False)[None]
                if masked:
                    variable[0, masked[0], masked[1]] = np.ma.masked
    return path


def _run(tmp_path, special=None, **options):
    manifest = fonte.run(tmp_path / "out", file=_netcdf(tmp_path / "annuale.nc", **options),
                         boundaries=_boundaries(tmp_path, special or {}))
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_days_are_weighted_by_surface_and_shared_values_are_declared(tmp_path):
    split = {"type": "Polygon", "coordinates": [_square(7.6, 45.45, 7.7, 45.55)]}  # 1/4 west, 3/4 east
    holed = {"type": "Polygon", "coordinates": [_square(7.6, 45.45, 7.7, 45.55), _square(7.65, 45.46, 7.69, 45.54)]}
    manifest, rows = _run(tmp_path, {CODES[1]: split, CODES[2]: holed})
    assert rows[CODES[0]]["stress_caldo_valore"] == "40 giorni" and rows[CODES[0]]["stress_caldo_celle"] == "1"
    assert rows[CODES[0]]["stress_freddo_valore"] == "330 giorni"
    assert rows[CODES[1]]["stress_caldo_giorni"] == "85.00" and rows[CODES[1]]["stress_freddo_giorni"] == "285.00"
    # the hole (0.0032) leaves 0.0025 west and 0.0043 east
    assert float(rows[CODES[2]]["stress_caldo_giorni"]) == pytest.approx((40 * 25 + 100 * 43) / 68, abs=0.01)
    assert manifest["measures"]["stress_caldo"]["distinct_cell_values"] == 2
    assert "2 valori diversi" in rows[CODES[0]]["stress_caldo_dettaglio"]
    assert manifest["publication_allowed"] is False and manifest["reference_year"] == 2025
    assert all("non misura la povertà energetica" in item["note"] for item in manifest["preview"]["items"])


@pytest.mark.parametrize("options", [{"lost_day": (0, 2)}, {"masked": (0, 2)}])
def test_an_incomplete_cell_or_a_comune_off_the_grid_is_missing(tmp_path, options):
    split = {"type": "Polygon", "coordinates": [_square(7.6, 45.45, 7.7, 45.55)]}
    outside = {"type": "Polygon", "coordinates": [_square(7.2, 45.55, 7.3, 45.7)]}  # half beyond the grid
    manifest, rows = _run(tmp_path, {CODES[1]: split, CODES[2]: outside}, **options)
    for code in CODES[1:3]:
        for item in ("stress_caldo", "stress_freddo"):
            assert rows[code][f"{item}_valore"] == "" and "non vale zero" in rows[code][f"{item}_nota"]
    assert manifest["measures"]["stress_caldo"]["missing_codes"] == CODES[1:3]


@pytest.mark.parametrize("options, message", [
    ({"last_hour": 5000}, "non copre tutto"), ({"method": "time: mean"}, "statistica giornaliera")])
def test_an_unexpected_file_stops_the_run(tmp_path, options, message):
    with pytest.raises(fonte.Blocked, match=message):
        _run(tmp_path, **options)
    assert not (tmp_path / "out").exists()


def test_missing_file_and_discovery(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.nc"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
    assert registry.discovered()["stress-termico"] == "fonte_stress_termico_v0_5"
