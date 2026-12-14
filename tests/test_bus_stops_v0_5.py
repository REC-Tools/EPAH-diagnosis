"""Synthetic GML regressions for the regional bus-stop intake (no network)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from epah_diagnosis import bus_stops_v0_5 as stops
from epah_diagnosis import workflow_cli as cli

ROOT = Path(__file__).resolve().parents[1]
CODES = sorted(stops._registry(ROOT / "data/municipalities.csv"))


def gml(features: list[tuple[str, str, str]]) -> bytes:
    members = "".join(
        f'<wfs:member><ms:FermateGomma gml:id="f.{i}">'
        f'<gml:boundedBy><gml:Envelope><gml:lowerCorner>1 2</gml:lowerCorner></gml:Envelope></gml:boundedBy>'
        f'<ms:msGeometry><gml:Point><gml:pos>400000 5030000</gml:pos></gml:Point></ms:msGeometry>'
        f'<ms:codice_fermata>{stop}</ms:codice_fermata><ms:codice_nodo>{node}</ms:codice_nodo>'
        f'<ms:nome_azienda>GTT</ms:nome_azienda><ms:codice_istat_comune>{code}</ms:codice_istat_comune>'
        f'</ms:FermateGomma></wfs:member>' for i, (code, stop, node) in enumerate(features))
    return (f'<?xml version="1.0"?><wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" '
            f'xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:ms="http://mapserver.gis.umn.edu/mapserver">'
            f'{members}</wfs:FeatureCollection>').encode()


def sample():
    features = [(CODES[0], "S1", "N1"), (CODES[0].lstrip("0"), "S2", "N1"), (CODES[0], "S2", "N1"),
                (CODES[1], "S3", "N2"), ("001272", "S9", "N9"), ("", "S10", "N10")]
    return features


def test_offline_pages_counted_per_municipality(tmp_path):
    page = tmp_path / "p0.gml"
    page.write_bytes(gml(sample()))
    manifest = stops.build(tmp_path / "out", pages=[page])
    rows = {r["codice_istat"]: r for r in csv.DictReader((tmp_path / "out/fermate_per_comune.csv").open())}
    assert rows[CODES[0]]["fermate_gomma"] == "2" and rows[CODES[0]]["righe_fonte"] == "3"
    assert rows[CODES[0]]["nodi_fermata"] == "1" and rows[CODES[0]]["aziende"] == "GTT"
    assert rows[CODES[1]]["fermate_gomma"] == "1"
    assert rows[CODES[2]]["fermate_gomma"] == "0" and rows[CODES[2]]["zero_nel_registro_regionale"] == "True"
    assert manifest["features_downloaded"] == 6 and manifest["features_without_valid_code"] == 1
    assert manifest["code_field"] == "codice_istat_comune" and manifest["publication_allowed"] is False


def test_online_paging_stops_on_a_short_page(tmp_path, monkeypatch):
    monkeypatch.setattr(stops, "PAGE", 3)
    pages = [gml(sample()[:3]), gml(sample()[3:5])]
    calls = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        calls.append(request.full_url)
        return Response(pages[len(calls) - 1])

    manifest = stops.build(tmp_path / "out", opener=opener)
    assert len(calls) == 2 and "startIndex=3" in calls[1] and "typeNames=ms%3AFermateGomma" in calls[0]
    assert manifest["features_downloaded"] == 5 and len(list((tmp_path / "out/raw").iterdir())) == 2


def test_unfinished_paging_and_wfs_errors_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(stops, "PAGE", 1)
    monkeypatch.setattr(stops, "MAX_PAGES", 2)

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    with pytest.raises(RuntimeError, match="Paginazione"):
        stops.build(tmp_path / "a", opener=lambda r, timeout: Response(gml(sample()[:1])))
    error = (b'<ows:ExceptionReport xmlns:ows="http://www.opengis.net/ows/1.1"><ows:Exception>'
             b'<ows:ExceptionText>layer non trovato</ows:ExceptionText></ows:Exception></ows:ExceptionReport>')
    with pytest.raises(RuntimeError, match="layer non trovato"):
        stops.build(tmp_path / "b", opener=lambda r, timeout: Response(error))
    # Pages already downloaded are discarded with the stage: no half-filled folder remains.
    assert list(tmp_path.iterdir()) == []


def test_preview_and_cli(tmp_path, capsys):
    from epah_diagnosis.online_previews_v0_5 import load_previews
    page = tmp_path / "p0.gml"
    page.write_bytes(gml(sample()))
    out = tmp_path / "fonti" / "fermate-20261203-120000"
    assert cli.main(["fonti", "fermate", "--out-dir", str(out), "--pagine", str(page)]) == 0
    assert "NON PUBBLICARE" in capsys.readouterr().out
    previews = load_previews(tmp_path / "fonti")
    item = previews["by_code"][CODES[2]][0]
    assert item["id"] == "H27_fermate" and item["value"] == "0" and item["flag"] is True


def test_page_size_is_accepted_by_the_regional_wfs():
    """The WFS refuses pages of 5000 features with HTTP 400 (2026-12-14); 1000 works."""
    from urllib.parse import parse_qs, urlparse
    query = parse_qs(urlparse(stops.page_url(2 * stops.PAGE)).query)
    assert query["count"] == ["1000"] and query["startIndex"] == ["2000"]
    assert stops.PAGE * stops.MAX_PAGES >= 200_000
