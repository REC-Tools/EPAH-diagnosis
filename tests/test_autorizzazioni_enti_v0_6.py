"""Synthetic regressions for the notice on the authorizations still awaited."""
from __future__ import annotations

import json

from epah_diagnosis import autorizzazioni_enti_v0_6 as autorizzazioni
from epah_diagnosis import pannello_decisioni_v0_5 as decisioni
from epah_diagnosis import segnali_questionario_v0_5 as segnali


def test_pages_say_which_authorizations_are_awaited(tmp_path):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    (atlas / "atlas_data.json").write_text(json.dumps({
        "status": "technical_draft_do_not_publish", "indicators": [], "municipalities": []}), encoding="utf-8")
    pages = [(segnali.build(atlas, catalog_path=tmp_path / "manca.json"), segnali.MANIFEST),
             (decisioni.build(atlas, None, decisions_path=tmp_path / "manca.json"), decisioni.MANIFEST)]
    for page, manifest_name in pages:
        text = page.read_text(encoding="utf-8")
        assert autorizzazioni.html_block() in text and "Convalide degli enti" not in text
        assert "__AUTORIZZAZIONI__" not in text
        for ente in ("tutte le Unioni Montane", "Valli Orco e Soana", "CERS FERVORES", "Enercade",
                     "procedimenti ufficiali", "bozze tecniche"):
            assert ente in autorizzazioni.html_block()
        manifest = json.loads((atlas / manifest_name).read_text(encoding="utf-8"))
        assert manifest["autorizzazioni"] == autorizzazioni.manifest_entry()
        assert "convalide" not in manifest and manifest["scientific_approval"] is False
