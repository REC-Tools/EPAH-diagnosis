"""Consistency checks for the single atlas registry (config/atlas_indicators.json)."""
from __future__ import annotations

import json

import pytest

from epah_diagnosis import atlas_registry_v0_6 as reg
from epah_diagnosis import atlante_integrativi_v0_5 as integ
from epah_diagnosis import fonti_registry_v0_5 as fonti_registry
from epah_diagnosis import segnali_questionario_v0_5 as segnali
from epah_diagnosis.editorial_catalog_v0_4 import CATALOG


def test_repository_registry_is_valid_and_keeps_core_order():
    items = reg.load()
    assert reg.core_ids(items) == list(CATALOG)  # the 16 v0.4 slots, builder order
    assert len(items) == len(set(i["id"] for i in items))


def test_cold_spells_are_not_in_the_atlas():
    # The Copernicus dataset defines cold spells only for LT, LV, EE and FI: no value for Italy.
    ids = {item["id"] for item in reg.load()}
    assert "ondate_calore" in ids and "ondate_freddo" not in ids
    assert "ondate_freddo" not in segnali.load_versi()["versi"]


def test_open_source_items_come_from_existing_epah_fonti_commands():
    commands = set(fonti_registry.sources())
    for item in reg.load():
        if item["origine"] == "fonte_aperta":
            assert item["comando"].removeprefix("epah fonti ") in commands, item["id"]
    # Items with a machine column must keep the same type the open-source page uses.
    types = {i["id"]: i["tipo"] for i in reg.load()}
    assert all(types[i] == "numeric" for i in integ.NUMERIC if i in types)
    assert all(types[i] == "categorical" for i in integ.CATEGORICAL if i in types)


def test_directions_match_catalog_and_signals_register():
    catalog = segnali.directions()
    versi = segnali.load_versi()["versi"]
    for item in reg.load():
        iid, verso = item["id"], item["verso"]
        if catalog.get(iid):
            expected = catalog[iid] if catalog[iid] in ("higher", "lower") else "contesto"
        elif iid in versi:
            expected = versi[iid]["verso"]
        else:
            expected = None
        assert verso == expected, iid


def _write(tmp_path, items, **extra):
    payload = {"schema_version": reg.SCHEMA_VERSION, "scientific_approval": False, "no_composite_score": True,
               "indicatori": items, **extra}
    path = tmp_path / "atlas.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _item(iid, origine="nucleo_v0_4", comando=None, **kw):
    base = {"id": iid, "nome": iid, "unita": "%", "gruppo": "G", "tipo": "numeric", "origine": origine,
            "comando": comando, "verso": "higher", "natura": "misura", "dettaglio": "Comune"}
    return {**base, **kw}


@pytest.mark.parametrize("items", [
    [_item("A"), _item("A")],
    [_item("A", verso="alto")],
    [_item("B", origine="fonte_aperta", comando=None)],
    [_item("B", origine="fonte_aperta", comando="epah fonti x"), _item("A")],
    [_item("A", comando="epah fonti x")],
    [{"id": "A"}],
    [_item("A", natura="osservata")],
    [_item("A", dettaglio="regione")],
    [{k: v for k, v in _item("A").items() if k != "natura"}],
])
def test_invalid_registries_are_refused(tmp_path, items):
    with pytest.raises(ValueError):
        reg.load(_write(tmp_path, items))


def test_registry_must_stay_a_technical_draft(tmp_path):
    with pytest.raises(ValueError):
        reg.load(_write(tmp_path, [_item("A")], scientific_approval=True))
