"""Synthetic regressions for `atlas/integrativi.html`, now a pointer to the single atlas (v0.6).

The value helpers moved to fonti_atlante_v0_6 and are still importable from
the old module; the end-to-end flow of the open-source indicators into the
atlas is in test_atlante_unico_v0_6.py.
"""
from __future__ import annotations

import json
import re

import pytest

from epah_diagnosis import atlante_integrativi_v0_5 as integ
from epah_diagnosis import fonti_atlante_v0_6 as fonti_atlante

LOCAL = re.compile(r"/home/|/Users/|[A-Za-z]:\\\\?Users")


def _atlas(tmp_path, *, open_ids=("CIT01",), missing=("APE_A",)):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    payload = {
        "status": "technical_draft_do_not_publish",
        "indicators": [{"id": "population_65_plus", "name": "Residenti con 65 anni e più"}]
        + [{"id": i, "name": f"Nome {i}", "origin": "fonte_aperta", "command": "epah fonti prova", "count": 25}
           for i in open_ids],
        "open_indicators_not_acquired": [{"id": i, "nome": f"Nome {i}", "comando": "epah fonti altro",
                                          "motivo": "nessuna decisione del manutentore nel registro"}
                                         for i in missing],
        "municipalities": [],
    }
    (atlas / "atlas_data.json").write_text(json.dumps(payload), encoding="utf-8")
    return atlas


def test_pointer_page_links_atlas_and_lists_indicators(tmp_path):
    atlas = _atlas(tmp_path)
    fonti = tmp_path / "fonti"
    fonti.mkdir()
    page_path = integ.build(atlas, fonti, comuni_href="../comuni.html", decisioni_href="decisioni.html")
    assert page_path == atlas / "integrativi.html"
    page = page_path.read_text(encoding="utf-8")
    assert 'href="index.html"' in page and 'href="../comuni.html"' in page
    assert 'href="decisioni.html">Decisioni sugli indicatori</a>' in page
    assert "Nome CIT01" in page and "25 Comuni con valore" in page
    assert "Non acquisiti" in page and "nessuna decisione del manutentore" in page
    assert "BOZZA TECNICA" in page and "<img" not in page and "16 indicatori" not in page
    manifest = json.loads((atlas / "integrativi.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == integ.SCHEMA_VERSION and manifest["rimando"] == "index.html"
    assert manifest["indicatori_nell_atlante"] == ["CIT01"] and manifest["non_acquisiti"][0]["id"] == "APE_A"
    assert manifest["status"] == "technical_draft_do_not_publish" and manifest["scientific_approval"] is False
    for text in (page, json.dumps(manifest)):
        assert str(tmp_path) not in text and not LOCAL.search(text)


def test_old_section_is_replaced_and_foreign_files_are_kept(tmp_path):
    atlas = _atlas(tmp_path, open_ids=(), missing=())
    fonti = tmp_path / "fonti"
    fonti.mkdir()
    # A page of the former form (v0.5), with its maps folder.
    (atlas / "integrativi.html").write_text("vecchia", encoding="utf-8")
    (atlas / "integrativi.json").write_text(json.dumps({"schema_version": "0.5-atlante-integrativi-1"}))
    (atlas / "integrativi").mkdir()
    (atlas / "integrativi" / "x.png").write_bytes(b"png")
    page = integ.build(atlas, fonti).read_text(encoding="utf-8")
    assert "Nessun indicatore da fonti aperte in questa run" in page
    assert not (atlas / "integrativi").exists()
    # Without previews (synthetic example) nothing is written and the own page is removed.
    assert integ.build(atlas, None) is None
    assert not (atlas / "integrativi.html").exists() and not (atlas / "integrativi.json").exists()
    (atlas / "integrativi.html").write_text("altro", encoding="utf-8")
    with pytest.raises(FileExistsError):
        integ.build(atlas, fonti)
    assert (atlas / "integrativi.html").read_text(encoding="utf-8") == "altro"


def test_value_helpers_are_shared_with_the_atlas():
    assert integ.item_values is fonti_atlante.item_values and integ.NUMERIC is fonti_atlante.NUMERIC
    assert integ.parse_number("12,5 %") == (12.5, "%")
    assert integ.parse_number("almeno 30,0 %") == (30.0, "%")
    assert integ.parse_number("1.234 giorni/anno") == (1234.0, "giorni/anno")
    assert integ.parse_number("2021-03-01") is None and integ.parse_number("Sì") is None
    rows = [{"codice_istat": "001001", "X_valore": "Sì"}, {"codice_istat": "001002", "X_valore": ""}]
    assert integ.item_values("X", rows) == {"kind": "categorical", "unit": "", "from": "valore mostrato",
                                            "values": {"001001": "Sì"}}
    rows = [{"codice_istat": "001001", "CIT01_valore": "25,0 %", "comb_gasolio": "9", "comb_gpl": "1",
             "comb_gruppi_totali": "40"},
            {"codice_istat": "001002", "CIT01_valore": "", "comb_gasolio": "", "comb_gpl": "",
             "comb_gruppi_totali": ""}]
    data = integ.item_values("CIT01", rows)
    assert data["kind"] == "numeric" and data["values"] == {"001001": 25.0}  # missing is not zero
