"""Synthetic regressions for the 1 km bus-stop accessibility step (no network, no real data)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import zipfile

import pytest
import shapefile

from epah_diagnosis import bus_stops_1km_v0_5 as near
from epah_diagnosis import workflow_cli as cli

ROOT = Path(__file__).resolve().parents[1]
X0, Y0 = 400000.0, 5000000.0
UTM32N_PRJ = ('PROJCS["WGS_1984_UTM_Zone_32N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",'
              'SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],'
              'UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
              'PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],'
              'PARAMETER["Central_Meridian",9.0],PARAMETER["Scale_Factor",0.9996],'
              'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')


def registry_file(tmp_path, codes=("001001",)):
    path = tmp_path / "registry.csv"
    path.write_text("istat_code,municipality\n" + "".join(f"{c},Comune {c}\n" for c in codes), encoding="utf-8")
    return path


def sections_zip(path, codes=("001001",), pops=(100, 200, 300), field="POP21", dup=False):
    """Per municipality, three 1000 m x 1000 m squares side by side (centroids at 500, 1500, 2500 m)."""
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON) as w:
        w.field("PRO_COM", "N", 6)
        w.field("SEZ21_ID", "N", 14)
        w.field(field, "N", 8)
        for k, code in enumerate(codes):
            ox = X0 + k * 10000
            for i, pop in enumerate(pops):
                a = ox + 1000 * i
                w.poly([[(a, Y0), (a, Y0 + 1000), (a + 1000, Y0 + 1000), (a + 1000, Y0), (a, Y0)]])  # clockwise
                w.record(int(code), int(code) * 10000 + (0 if dup else i), pop)
        w.null()
        w.record(999999, 99999990000, 0)  # other municipality, no geometry
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("R01_21/R01_21.shp", shp.getvalue())
        z.writestr("R01_21/R01_21.shx", shx.getvalue())
        z.writestr("R01_21/R01_21.dbf", dbf.getvalue())
        z.writestr("R01_21/R01_21.prj", UTM32N_PRJ)
    return path


def gml(points, srs="urn:ogc:def:crs:EPSG::32632"):
    members = "".join(
        f'<wfs:member><ms:FermateGomma gml:id="f.{i}"><ms:msGeometry><gml:Point srsName="{srs}">'
        f'<gml:pos>{x} {y}</gml:pos></gml:Point></ms:msGeometry><ms:codice_fermata>S{i}</ms:codice_fermata>'
        f'<ms:codice_istat_comune>{code}</ms:codice_istat_comune></ms:FermateGomma></wfs:member>'
        for i, (x, y, code) in enumerate(points))
    return (f'<?xml version="1.0"?><wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" '
            f'xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:ms="http://mapserver.gis.umn.edu/mapserver">'
            f'{members}</wfs:FeatureCollection>').encode()


def run(tmp_path, stops, **kw):
    page = tmp_path / "p0.gml"
    page.write_bytes(gml(stops, kw.pop("srs", "urn:ogc:def:crs:EPSG::32632")))
    archive = kw.pop("archive", None) or sections_zip(tmp_path / "s.zip")
    return near.build(tmp_path / "out", pages=[page], archive=archive,
                      registry=kw.pop("registry", registry_file(tmp_path)), **kw)


def rows(tmp_path, name=near.TABLE):
    return list(csv.DictReader((tmp_path / "out" / name).open(encoding="utf-8")))


def test_three_sections_one_stop(tmp_path):
    # Stop at x=1400: section 1 at 900 m (in), 2 at 100 m (in), 3 at 1100 m (out).
    manifest = run(tmp_path, [(X0 + 1400, Y0 + 500, "001001"), (X0 + 40000, Y0 + 500, "001099")])
    row = rows(tmp_path)[0]
    assert (row["sezioni"], row["sezioni_entro_1km"]) == ("3", "2")
    assert (row["popolazione"], row["popolazione_entro_1km"]) == ("600", "300")
    assert row["quota_popolazione_entro_1km_pct"] == "50.0" and row["quota_sezioni_entro_1km_pct"] == "66.7"
    detail = {r["sezione"]: r for r in rows(tmp_path, near.SECTION_TABLE)}
    assert [detail[k]["distanza_fermata_m"] for k in sorted(detail)] == ["900", "100", "1100"]
    assert manifest["publication_allowed"] is False and manifest["coverage"] == "1/1"
    assert manifest["fermate_usate"] == 2 and manifest["sezioni_senza_geometria"] == 0
    assert "povertà energetica" in manifest["label"]


def test_stop_in_a_neighbouring_municipality_counts(tmp_path):
    # The second stop belongs to a municipality outside the registry but is 900 m from section 3.
    run(tmp_path, [(X0 + 1400, Y0 + 500, "001001"), (X0 + 3400, Y0 + 500, "001099")])
    row = rows(tmp_path)[0]
    assert row["popolazione_entro_1km"] == "600" and row["quota_popolazione_entro_1km_pct"] == "100.0"


def test_threshold_is_inclusive(tmp_path):
    run(tmp_path, [(X0 + 1500, Y0 + 500, "001001")])  # exactly 1000 m from sections 1 and 3
    assert rows(tmp_path)[0]["sezioni_entro_1km"] == "3"


def test_stops_in_another_crs_are_reprojected(tmp_path):
    from pyproj import Transformer
    lon, lat = Transformer.from_crs(32632, 4326, always_xy=True).transform(X0 + 1400, Y0 + 500)
    # The EPSG:4326 URN axis order is latitude, longitude.
    run(tmp_path, [(lat, lon, "x")], srs="urn:ogc:def:crs:EPSG::4326")
    detail = {r["sezione"]: r for r in rows(tmp_path, near.SECTION_TABLE)}
    assert abs(int(detail["10010001"]["distanza_fermata_m"]) - 100) <= 1


def test_missing_srs_stops_unless_declared(tmp_path):
    page = tmp_path / "p0.gml"
    page.write_bytes(gml([(X0, Y0, "1")]).replace(b' srsName="urn:ogc:def:crs:EPSG::32632"', b""))
    with pytest.raises(ValueError, match="srsName"):
        near.build(tmp_path / "a", pages=[page], archive=sections_zip(tmp_path / "s.zip"),
                   registry=registry_file(tmp_path))
    near.build(tmp_path / "b", pages=[page], archive=sections_zip(tmp_path / "s.zip"),
               registry=registry_file(tmp_path), assume_srs="EPSG:32632")


def test_u_shaped_section_gets_an_interior_point():
    ring = [(0, 0), (30, 0), (30, 30), (20, 30), (20, 10), (10, 10), (10, 30), (0, 30)]
    _, cx, cy = near.area_centroid([ring])
    assert not near.point_in_rings(cx, cy, [ring])
    x, y, was_inside = near.interior_point([ring], cx, cy)
    assert was_inside is False and near.point_in_rings(x, y, [ring])


def test_hole_is_subtracted_from_the_centroid():
    outer = [(0, 0), (0, 40), (40, 40), (40, 0)]           # clockwise
    hole = [(0, 0), (20, 0), (20, 20), (0, 20)]             # counter-clockwise, lower-left quarter
    area, cx, cy = near.area_centroid([outer, hole])
    assert area == pytest.approx(1200) and cx == pytest.approx(23.333, abs=1e-2)


def test_nearest_beyond_search_radius_is_none():
    index = near.StopIndex([(0.0, 0.0)])
    assert index.nearest(3000, 4000) == pytest.approx(5000)
    assert index.nearest(0, 200_000, max_rings=5) is None


def test_bad_inputs_block_and_leave_nothing(tmp_path):
    stops = [(X0, Y0, "001001")]
    with pytest.raises(ValueError, match="POP21"):
        run(tmp_path, stops, archive=sections_zip(tmp_path / "s.zip", field="XX"))
    with pytest.raises(ValueError, match="ripetuta"):
        near.build(tmp_path / "d", pages=[tmp_path / "p0.gml"], archive=sections_zip(tmp_path / "t.zip", dup=True),
                   registry=registry_file(tmp_path))
    with pytest.raises(ValueError, match="senza sezioni"):
        near.build(tmp_path / "e", pages=[tmp_path / "p0.gml"], archive=sections_zip(tmp_path / "u.zip"),
                   registry=registry_file(tmp_path, ("001001", "001002")))
    assert not (tmp_path / "out").exists() and not (tmp_path / "d").exists() and not (tmp_path / "e").exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".parziale") or "parziale" in p.name] == []


def test_fermate_run_is_reused_and_checked(tmp_path):
    from epah_diagnosis import bus_stops_v0_5 as stops
    fonti = tmp_path / "fonti"
    page = tmp_path / "p0.gml"
    page.write_bytes(gml([(X0 + 1400, Y0 + 500, "001001")]))
    first = fonti / "fermate-20261203-120000"
    stops.build(first, pages=[page], registry=registry_file(tmp_path))
    assert near.latest_stops_run(fonti) == first
    manifest = near.build(fonti / "distanza-fermate-20261203-130000", stops_run=first,
                          archive=sections_zip(tmp_path / "s.zip"), registry=registry_file(tmp_path))
    assert manifest["origine_fermate"] == first.name
    (first / "raw" / "0000.gml").write_bytes(b"<x/>")
    with pytest.raises(ValueError, match="manifest"):
        near.build(fonti / "distanza-fermate-20261203-140000", stops_run=first,
                   archive=sections_zip(tmp_path / "s.zip"), registry=registry_file(tmp_path))


def test_cli_and_dashboard_preview_for_27_municipalities(tmp_path, capsys):
    from epah_diagnosis.online_previews_v0_5 import load_previews
    codes = sorted(near._registry(ROOT / "data/municipalities.csv"))
    page = tmp_path / "p0.gml"
    page.write_bytes(gml([(X0 + 1400 + 10000 * k, Y0 + 500, c) for k, c in enumerate(codes)]))
    archive = sections_zip(tmp_path / "s.zip", codes=codes)
    out = tmp_path / "fonti" / "distanza-fermate-20261203-120000"
    assert cli.main(["fonti", "fermate-1km", "--out-dir", str(out), "--pagine", str(page),
                     "--zip", str(archive)]) == 0
    text = capsys.readouterr().out
    assert "NON PUBBLICARE" in text and "non misura la povertà energetica" in text
    item = load_previews(tmp_path / "fonti")["by_code"][codes[0]][0]
    # Residents BEYOND 1 km (maintainer decision 2026-12-14), read through the "preview" block.
    assert item["id"] == "H27" and item["value"] == "50,0 %" and item["flag"] is False
    assert item["detail"] == "300 su 600 residenti oltre 1 km; 1 su 3 sezioni"
    assert "non misura la povertà energetica" in item["note"] and "linea retta" in item["note"]
    assert json.loads((out / "manifest.json").read_text())["coverage"] == "27/27"


def test_cli_without_a_stops_run_is_blocked(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(near, "ROOT", tmp_path)
    with pytest.raises(SystemExit):
        near.main(["--out-dir", str(tmp_path / "o")])
    assert "epah fonti fermate" in capsys.readouterr().err
