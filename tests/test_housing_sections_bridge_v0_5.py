"""Synthetic regressions for the ISTAT 2023 section -> ADD-HOUSING-01 bridge."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import zipfile

from openpyxl import Workbook
import pytest

from epah_diagnosis import housing_sections_bridge_v0_5 as housing
from epah_diagnosis import visual_atlas_v0_4 as atlas

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/municipalities.csv"


def codes():
    with REGISTRY.open(encoding="utf-8-sig", newline="") as stream:
        return {r["istat_code"]: r["municipality"] for r in csv.DictReader(stream)}


def workbook(path: Path, *, break_total=False, drop=None):
    book = Workbook()
    sheet = book.active
    sheet.append(["PROCOM", "SEZ21_ID", "PF1", "A2", "A3", "A5", "A8"])
    for i, code in enumerate(sorted(codes())):
        if code == drop:
            continue
        for section in (1, 2):
            a2, a3 = 30 + i, 10
            a8 = a2 + a3 + (1 if break_total and i == 0 and section == 1 else 0)
            sheet.append([int(code), int(f"{int(code)}{section:07d}"), 50, a2, a3, 0, a8])
    sheet.append([1272, 12720000001, 999, 999, 999, 0, 1998])   # Torino, outside the registry
    book.save(path)
    return path


def test_bridge_builds_a_package_the_atlas_accepts(tmp_path):
    xlsx = workbook(tmp_path / "R01_Piemonte_2023_sezioni.xlsx")
    summary = housing.build(tmp_path / "out", workbook=xlsx)
    assert summary["sections_used"] == 54 and summary["reference_date"] == "2023-12-31"
    values, _ = atlas.load_housing(tmp_path / "out" / "abitazioni", "ADD-HOUSING-01", codes(), REGISTRY)
    first = sorted(values)[0]
    assert len(values) == 27 and values[first]["value"] == 25.0          # 20 of 80
    assert values[first]["numerator"] == "20" and values[first]["denominator"] == "80"


def test_zip_member_is_found_and_unrelated_members_ignored(tmp_path):
    xlsx = workbook(tmp_path / "x.xlsx")
    archive = tmp_path / "Dati_regionali_2023.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(xlsx, "Dati_regionali_2023/R01_Piemonte_2023_sezioni.xlsx")
        bundle.writestr("Dati_regionali_2023/R02_ValleAosta_2023_sezioni.xlsx", b"x")
        bundle.writestr("Dati_regionali_2023/tracciato.xlsx", b"x")
    summary = housing.build(tmp_path / "out", archive=archive)
    assert summary["workbook"] == "R01_Piemonte_2023_sezioni.xlsx"


def test_online_download_uses_the_official_zip(tmp_path):
    xlsx = workbook(tmp_path / "x.xlsx")
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as bundle:
        bundle.write(xlsx, "R01_Piemonte_2023_sezioni.xlsx")
    calls = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        calls.append(request.full_url)
        return Response(payload.getvalue())

    summary = housing.build(tmp_path / "out", opener=opener)
    assert calls == [housing.ZIP_URL] and summary["origin"] == housing.ZIP_URL


def test_inconsistent_totals_or_missing_municipality_stop(tmp_path):
    with pytest.raises(ValueError, match="A2 \\+ A3"):
        housing.build(tmp_path / "a", workbook=workbook(tmp_path / "a.xlsx", break_total=True))
    with pytest.raises(ValueError, match="senza sezioni"):
        housing.build(tmp_path / "b", workbook=workbook(tmp_path / "b.xlsx", drop="001007"))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.xlsx", "b.xlsx"]


def test_ambiguous_zip_lists_its_contents(tmp_path):
    archive = tmp_path / "z.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("altro.xlsx", b"x")
    with pytest.raises(ValueError, match="altro.xlsx"):
        housing.build(tmp_path / "out", archive=archive)
