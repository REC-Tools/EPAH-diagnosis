"""Synthetic tests for `epah fonti cers-fervores` (no network, invented page)."""
from __future__ import annotations

import csv
from datetime import date
import io

import pytest

from epah_diagnosis import fonte_cers_fervores_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001098": "Cuorgnè", "001238": "San Colombano Belmonte"}
TODAY = date(2026, 12, 29)


def _page(*members, title="I SOCI FONDATORI", intro="<p>insieme al Comune di Alpette, prima associazione</p>"):
    body = "".join(f"<div><a href='#'>{m}</a></div>" for m in members)
    return (f"<html><style>x{{}}</style>{intro}<h2>{title}</h2>{body}<p>Impresa di prova s.r.l.</p></html>"
            + " " * 200).encode("utf-8")


def _run(tmp_path, page):
    (tmp_path / "chi-siamo.html").write_bytes(page)
    manifest = fonte.run(tmp_path / "out", file=tmp_path / "chi-siamo.html", municipalities=TOWNS, today=TODAY)
    with (tmp_path / "out" / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_founders_are_read_only_from_their_section_even_when_the_name_is_split(tmp_path):
    manifest, rows = _run(tmp_path, _page("Comune di</span><br><span>San Colombano&nbsp;Belmonte",
                                          "COMUNE DI CUORGNE&#768;", "Unione Montana di prova"))
    assert manifest["founding_comuni"] == 2 and manifest["coverage"] == "3/3"
    assert rows["001238"]["cers_fervores_valore"] == rows["001098"]["cers_fervores_valore"] == "Socio fondatore"
    assert rows["001007"]["cers_fervores_valore"] == "Non tra i fondatori"  # named only in the introduction
    assert rows["001007"]["cers_fervores_dettaglio"].endswith("29/12/2026")
    assert "successivamente" in manifest["preview"]["items"][0]["note"]


@pytest.mark.parametrize("page, message", [
    (_page("Comune di Alpette", title="CONTATTI"), "sezione"),
    (_page("Unione Montana di prova"), "nessun Comune"),
    (_page("Comune di Alpette", "Comune di Paese Inventato"), "2 Comuni ma 1"),
])
def test_a_changed_page_stops_the_run(tmp_path, page, message):
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, page)
    assert not (tmp_path / "out").exists()


def test_download_uses_the_public_page_and_is_discovered(tmp_path):
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        # Unknown clients get an empty page that only a browser can fill.
        assert "bot" in request.get_header("User-agent")
        return io.BytesIO(_page("Comune di Alpette"))

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, today=TODAY, opener=opener)
    assert seen == [fonte.PAGE_URL] and manifest["raw_sha256"]
    assert registry.discovered()["cers-fervores"] == "fonte_cers_fervores_v0_5"


def test_missing_file_is_reported_without_traceback(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(tmp_path / "assente.html"), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
