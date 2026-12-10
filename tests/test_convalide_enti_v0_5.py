"""Synthetic regressions for the public register of the working group's validations."""
from __future__ import annotations

import json

import pytest

from epah_diagnosis import convalide_enti_v0_5 as convalide
from epah_diagnosis import segnali_questionario_v0_5 as segnali


def _register(tmp_path, entries, schema=convalide.SCHEMA_VERSION):
    path = tmp_path / "convalide.json"
    path.write_text(json.dumps({"schema_version": schema, "convalide": entries}), encoding="utf-8")
    return path


def test_repository_register_is_valid_and_keeps_draft_status():
    entries = convalide.load()
    assert entries and all(e["oggetto"] for e in entries)
    text = convalide.REGISTER_PATH.read_text(encoding="utf-8")
    assert "technical_draft_do_not_publish" in text


def test_missing_register_gives_no_block(tmp_path):
    assert convalide.load(tmp_path / "manca.json") == []
    assert convalide.html_block([]) == ""


def test_block_escapes_and_orders_newest_first(tmp_path):
    path = _register(tmp_path, [
        {"ente": "Ente A", "data": "2026-11-01", "oggetto": ["primo"]},
        {"ente": "Ente <B>", "data": "2026-12-09", "oggetto": ["indicatori", "protocollo"]},
    ])
    entries = convalide.load(path)
    assert [e["data"] for e in entries] == ["2026-12-09", "2026-11-01"]
    block = convalide.html_block(entries)
    assert "Ente &lt;B&gt;" in block and "9 dicembre 2026" in block and "indicatori; protocollo" in block
    assert block.index("Ente &lt;B&gt;") < block.index("Ente A")
    assert "bozze tecniche" in block


@pytest.mark.parametrize("entry", [
    {"ente": "", "data": "2026-12-09", "oggetto": ["x"]},
    {"ente": "Ente", "data": "9/12/2026", "oggetto": ["x"]},
    {"ente": "Ente", "data": "2026-12-09", "oggetto": []},
])
def test_invalid_entries_are_refused(tmp_path, entry):
    with pytest.raises(ValueError):
        convalide.load(_register(tmp_path, [entry]))


def test_wrong_schema_is_refused(tmp_path):
    with pytest.raises(ValueError):
        convalide.load(_register(tmp_path, [], schema="altro"))


def test_segnali_page_shows_validations(tmp_path):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps({
        "status": "technical_draft_do_not_publish", "indicators": [], "municipalities": []}), encoding="utf-8")
    path = _register(tmp_path, [{"ente": "Unione di prova", "data": "2026-12-09", "oggetto": ["metodo"]}])
    page = segnali.build(atlas, catalog_path=tmp_path / "manca.json", validations_path=path)
    assert "Unione di prova" in page.read_text(encoding="utf-8")
    manifest = json.loads((atlas / segnali.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["convalide"][0]["ente"] == "Unione di prova" and manifest["status"] == segnali.STATUS
