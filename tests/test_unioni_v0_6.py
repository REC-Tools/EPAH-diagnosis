"""Comune -> Unione register and the dashboard filter (synthetic data only)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from epah_diagnosis import municipal_dashboard_v0_5 as dashboard
from epah_diagnosis import unioni_v0_6 as unioni

ROOT = Path(__file__).resolve().parents[1]
ENTI_DEI_COMUNI = {
    "Unione Montana Valli Orco e Soana", "Unione Montana Alto Canavese",
    "Unione Montana Gran Paradiso", "Unione Montana Val Gallenca",
    "Unione Montana Valle Sacra", "Comune di Cuorgnè",
}


def test_register_covers_the_27_municipalities_with_their_names():
    with (ROOT / "data" / "municipalities.csv").open(encoding="utf-8") as handle:
        registry = {row["istat_code"]: row["municipality"] for row in csv.DictReader(handle)}
    payload = json.loads(unioni.REGISTER_PATH.read_text(encoding="utf-8"))
    rows = {row["codice_istat"]: row for row in payload["comuni"]}
    assert set(rows) == set(registry)
    assert all(rows[code]["comune"] == name for code, name in registry.items())
    assert set(unioni.load().values()) == ENTI_DEI_COMUNI


def test_register_rejects_duplicates_and_bad_codes(tmp_path):
    bad = {"schema_version": unioni.SCHEMA_VERSION,
           "comuni": [{"codice_istat": "001098", "ente": "A"}, {"codice_istat": "001098", "ente": "B"}]}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicato"):
        unioni.load(path)
    bad["comuni"] = [{"codice_istat": "98", "ente": "A"}]
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="codice ISTAT"):
        unioni.load(path)


def test_synthetic_codes_get_no_filter():
    assert unioni.for_codes(["999001", "999002"]) is None


def _snapshot():
    return {
        "status": dashboard.STATUS, "publication_allowed": False, "no_composite_score": True,
        "municipality_count": 3,
        "indicators": [{"id": "x", "name": "Indicatore", "unit": "%", "available": True}],
        "municipalities": [
            {"code": "001098", "name": "Cuorgnè", "values": {"x": {"value": 1.0, "year": 2024}}},
            {"code": "001199", "name": "Pont Canavese", "values": {"x": {"value": 2.0, "year": 2024}}},
            {"code": "001267", "name": "Sparone", "values": {}},
        ],
    }


def _data(page: str) -> dict:
    start = page.index('<script id="data" type="application/json">') + len('<script id="data" type="application/json">')
    return json.loads(page[start:page.index("</script>", start)])


def test_dashboard_embeds_ente_without_touching_values():
    payload = _snapshot()
    mapping = unioni.for_codes([t["code"] for t in payload["municipalities"]])
    page = dashboard.render(payload, unioni=mapping)
    assert "Ente della candidatura" not in page and "Fuori dalle Unioni Montane" in page
    towns = {t["code"]: t for t in _data(page)["municipalities"]}
    assert towns["001199"]["ente"] == "Unione Montana Valli Orco e Soana"
    assert towns["001267"]["ente"] == "Unione Montana Valli Orco e Soana"
    assert towns["001098"]["ente"] == "Comune di Cuorgnè"
    assert towns["001199"]["values"] == {"x": {"value": 2.0, "year": 2024}}
    assert 'id="ente"' in page and "restringe solo l'elenco dei Comuni" in page


def test_dashboard_without_register_has_no_ente():
    towns = _data(dashboard.render(_snapshot()))["municipalities"]
    assert all(t["ente"] is None for t in towns)
