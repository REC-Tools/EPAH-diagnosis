"""Quirks of the ARPA NWIOI originals, reproduced on synthetic files.

The distributed mask carries a one-step time axis, temperature coordinates are
rounded to three decimals, and temperatures declare no ``units`` attribute, only
the GRIB1 table 2 parameter code (15 maximum, 16 minimum; both in kelvin).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import xarray as xr

_spec = importlib.util.spec_from_file_location(
    "nwioi_fixture", Path(__file__).with_name("test_nwioi_hdd_extraction_v0_3.py"))
_fixture = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fixture)
build_fixture, run_extract = _fixture.build_fixture, _fixture.run_extract

OFFSET = 0.0625  # cell centres of the real grid have four decimals


def _rewrite(path, change):
    with xr.open_dataset(path) as ds:
        new = change(ds.load())
    path.unlink()
    new.to_netcdf(path)


def _like_arpa(tmp_path, *, codes=(16, 15), table=2, rounding=3, time_axis=1):
    fixture = build_fixture(tmp_path, kelvin=True)
    tmin, tmax, mask, geography, _ = fixture
    shift = lambda ds: ds.assign_coords(lat=ds.lat + OFFSET, lon=ds.lon + OFFSET)
    shapes = json.loads(geography.read_text(encoding="utf-8"))
    for feature in shapes["features"]:
        feature["geometry"]["coordinates"] = [[[x + OFFSET, y + OFFSET] for x, y in ring]
                                              for ring in feature["geometry"]["coordinates"]]
    geography.write_text(json.dumps(shapes), encoding="utf-8")

    for path, name, code in ((tmin, "TN", codes[0]), (tmax, "TX", codes[1])):
        def change(ds, name=name, code=code):
            ds = shift(ds)
            ds = ds.assign_coords(lat=np.floor(ds.lat * 10**rounding + 0.5 + 1e-6) / 10**rounding,
                                  lon=np.floor(ds.lon * 10**rounding + 0.5 + 1e-6) / 10**rounding)
            ds[name].attrs = {} if code is None else {"code": code, "table": table}
            return ds
        _rewrite(path, change)

    def change_mask(ds):
        ds = shift(ds)
        return ds.expand_dims(time=np.arange(time_axis)) if time_axis else ds
    _rewrite(mask, change_mask)
    return fixture


def test_arpa_like_originals_are_read_in_kelvin(tmp_path):
    records, qa = run_extract(_like_arpa(tmp_path))
    assert len(records) == 27 * 365
    assert float(records[0]["tmin_c"]) == pytest.approx(12.0)
    assert float(records[0]["tmax_c"]) == pytest.approx(16.0)
    assert "GRIB1" in qa["temperature_units_tmin"] and "K" in qa["temperature_units_tmin"]
    assert qa["grid_coordinate_max_difference_degrees"] == pytest.approx(0.0005, abs=1e-6)


@pytest.mark.parametrize("codes,table", [((None, None), 2), ((15, 16), 2), ((16, 15), 128)])
def test_without_matching_grib_code_the_unit_is_still_refused(tmp_path, codes, table):
    with pytest.raises(ValueError, match="unknown units"):
        run_extract(_like_arpa(tmp_path, codes=codes, table=table))


def test_a_larger_grid_difference_is_still_refused(tmp_path):
    with pytest.raises(ValueError, match="not aligned"):
        run_extract(_like_arpa(tmp_path, rounding=2))


def test_a_mask_with_several_time_steps_is_refused(tmp_path):
    with pytest.raises(ValueError, match="mask"):
        run_extract(_like_arpa(tmp_path, time_axis=2))
