"""Synthetic tests for the register of decisions on `epah fonti` indicators (`epah decisioni`)."""
from __future__ import annotations

import hashlib
import json

import pytest

from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis.online_previews_v0_5 import load_previews

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
APE_ITEMS = [{"id": "APE_A", "label": "Classe A4–A1", "note": "Prova."},
             {"id": "APE_AB", "label": "Classe A4–B", "note": "Prova."}]
NEW_SOURCES = {"ape-ab", "impianti-termici", "ondate-calore-freddo", "urbanizzazione", "tensione-abitativa",
               "consumi-elettrici", "patto-sindaci", "decessi-stagionali"}


def _preview(fonti_dir, name="ape-ab-20261207-100000", prefix="ape-ab", items=APE_ITEMS, complete=True):
    values = {"001007": {i["id"]: out.item("12,5 %", "1 su 8", "2026") for i in items},
              "001029": {i["id"]: out.item("0,0 %", "0 su 3", "2026", note="Pochi APE.", flag=True) for i in items}}
    out.write_preview(fonti_dir / name, prefix=prefix, table=f"{prefix.replace('-', '_')}_per_comune.csv",
                      source="Fonte sintetica", year="2026", items=items, values=values, municipalities=TOWNS,
                      complete=complete)
    return fonti_dir / name


def _register(path, entries):
    path.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                "decisioni": entries}, ensure_ascii=False), encoding="utf-8")
    return path


def _entry(indicatore, decisione="approvato", **changes):
    entry = {"indicatore": indicatore, "decisione": decisione, "scelta": "", "voci_approvate": [],
             "atlante": decisione == "approvato", "approvato_da": "Persona di prova", "ruolo": "manutentore",
             "data": "2026-12-07", "origine": "chat", "dati_verificati": None, "note": "", "limiti_aperti": []}
    entry.update(changes)
    return entry


def test_repository_register_holds_the_eight_decisions_of_2026_12_07():
    # The register is append-only: the chat decisions of 2026-12-07 stay in its history
    # even after the maintainer records newer ones (e.g. with `epah decisioni approva`).
    payload = dec.load(dec.REGISTRY_PATH)
    assert payload["scientific_approval"] is False and payload["status"] == "technical_draft"
    chat = {e["indicatore"]: e for e in payload["decisioni"]
            if e["origine"] == "chat" and e["data"] == "2026-12-07"}
    assert set(chat) == NEW_SOURCES
    # Sources added after 2026-12-07 are previews without a decision until the maintainer records one.
    assert set(dec.indicators()) - NEW_SOURCES <= {"localita", "anziani-80", "frequenza-bus", "gas", "fermate-1km", "istat-famiglie",
                                                 "redditi-mef", "affitto", "pm10-legna", "cers-fervores", "auto-euro4",
                                                 "monogenitori", "case-singole", "occupati",
                                                 "stress-termico", "pendolari", "ape-impianti", "reddito-lavoro",
                                                 "famiglie-straniere", "fibra"}
    assert NEW_SOURCES <= set(dec.indicators())
    for name, entry in chat.items():
        assert entry["decisione"] == "approvato"
        assert entry["approvato_da"] == "Tommaso Ferrucci" and entry["ruolo"] == "manutentore"
        assert entry["dati_verificati"] is None and "epah decisioni approva" in entry["note"]
    assert chat["ape-ab"]["voci_approvate"] == ["APE_A"] and "B esclusa" in chat["ape-ab"]["scelta"]
    assert {n for n, e in chat.items() if not e["atlante"]} == {"consumi-elettrici", "decessi-stagionali"}
    assert len(chat["impianti-termici"]["limiti_aperti"]) == 3
    assert len(chat["ondate-calore-freddo"]["limiti_aperti"]) == 3
    assert "ARERA 2024" in chat["consumi-elettrici"]["limiti_aperti"][0]
    assert "eccesso" in chat["decessi-stagionali"]["limiti_aperti"][0]
    # Every indicator still has a latest decision; decisions recorded later by command
    # carry the fingerprint of the data they approve.
    latest = dec.latest(payload)
    assert set(latest) == NEW_SOURCES | {"frequenza-bus", "gas", "fermate-1km", "istat-famiglie", "redditi-mef", "anziani-80",
                                        "affitto",  # chat 2026-12-14
                                        "localita",
                                        "pm10-legna",  # maintainer 2026-12-29
                                        "auto-euro4", "monogenitori", "case-singole", "occupati",  # chat 2026-12-29
                                        "stress-termico", "pendolari", "ape-impianti", "reddito-lavoro",
                                                 "famiglie-straniere", "fibra"}
    assert latest["frequenza-bus"]["voci_approvate"] == ["H28"] and latest["frequenza-bus"]["atlante"] is True
    for entry in payload["decisioni"]:
        if entry["origine"] == "comando" and entry["decisione"] == "approvato":
            assert entry["dati_verificati"] and len(entry["dati_verificati"]["tabella_sha256"]) == 64
    text = dec.REGISTRY_PATH.read_text(encoding="utf-8")
    assert text.endswith("}\n") and not text.endswith("\n\n")


def test_approved_item_ids_exist_in_the_source_modules():
    # The ids of the approved items are the ones the fonte module writes.
    from epah_diagnosis import fonte_ape_ab_v0_5 as ape_ab
    assert {i["id"] for i in ape_ab.ITEMS} >= set(dec.latest(dec.load())["ape-ab"]["voci_approvate"])
    # The folder prefix of every new source is its command name; BUILTIN commands declare theirs.
    from epah_diagnosis import fonti_registry_v0_5 as fonti_registry
    known = dec.indicators()
    assert all(prefix == name for name, prefix in known.items() if name not in fonti_registry.DECIDABLE_BUILTIN)
    assert known["fermate-1km"] == "distanza-fermate" and known["gas"] == "gas"


def test_validate_rejects_bad_entries():
    good = {"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False, "decisioni": [_entry("x")]}
    assert dec.validate(good) == []
    for change in ({"decisione": "forse"}, {"data": "07/12/2026"}, {"origine": "email"},
                   {"atlante": True, "decisione": "respinto"}, {"approvato_da": " "},
                   {"dati_verificati": {"cartella": "x", "tabella_sha256": "abc"}}):
        assert dec.validate({**good, "decisioni": [_entry("x", **change)]}), change
    assert dec.validate({**good, "scientific_approval": True})
    assert dec.validate({**good, "decisioni": [{"indicatore": "x"}]})


def test_elenco_without_previews_says_so(tmp_path, capsys):
    registry = _register(tmp_path / "registro.json", [_entry("ape-ab"), _entry("ape-ab", "sospeso")])
    assert dec.main(["elenco", "--registro", str(registry), "--fonti-dir", str(tmp_path / "assente")]) == 0
    printed = capsys.readouterr().out
    line = next(l for l in printed.splitlines() if l.startswith("ape-ab"))
    assert line.split()[:2] == ["ape-ab", "sospeso"]  # the last entry counts
    assert next(l for l in printed.splitlines() if l.startswith("urbanizzazione")).split()[1] == "nessuna"
    assert "Nessuna anteprima" in printed and "BOZZA TECNICA" in printed


def test_elenco_and_mostra_show_newest_complete_preview(tmp_path, capsys):
    fonti = tmp_path / "fonti"
    _preview(fonti, "ape-ab-20261201-100000")
    newest = _preview(fonti, "ape-ab-20261205-100000")
    _preview(fonti, "ape-ab-20261206-100000", complete=False)  # partial source: ignored
    (fonti / "ape-ab-20261207-100000").mkdir()  # no manifest: ignored
    registry = _register(tmp_path / "registro.json",
                         [_entry("ape-ab", scelta="solo A4–A1", voci_approvate=["APE_A"],
                                 limiti_aperti=["Limite di prova"])])
    assert dec.main(["elenco", "--registro", str(registry), "--fonti-dir", str(fonti)]) == 0
    line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("ape-ab"))
    assert line.split()[-1] == newest.name
    assert dec.main(["mostra", "ape-ab", "--registro", str(registry), "--fonti-dir", str(fonti)]) == 0
    printed = capsys.readouterr().out
    assert newest.name in printed and "Copertura: 2/3" in printed and "APE_A: Classe A4–A1" in printed
    assert "Alpette 001007: APE_A = 12,5 % (1 su 8)" in printed
    assert "Levone 001133: APE_A = dato mancante" in printed
    assert "Scelta: solo A4–A1" in printed and "- Limite di prova" in printed
    assert dec.main(["mostra", "inesistente", "--registro", str(registry), "--fonti-dir", str(fonti)]) == 2


def test_mostra_reads_a_folder_without_preview_block(tmp_path, capsys):
    folder = tmp_path / "fonti" / "decessi-stagionali-20261207-100000"
    folder.mkdir(parents=True)
    (folder / "decessi_stagionali_area.csv").write_text("anno,estate_decessi_totale\n2025,10\n", encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps({
        "status": out.STATUS, "publication_allowed": False, "comuni_presenti": "27/27",
        "decessi_stagionali_area_sha256": "0" * 64}), encoding="utf-8")
    preview = dec.latest_preview(tmp_path / "fonti", "decessi-stagionali")
    assert preview.table == "decessi_stagionali_area.csv"
    registry = _register(tmp_path / "registro.json", [])
    assert dec.main(["mostra", "decessi-stagionali", "--registro", str(registry),
                     "--fonti-dir", str(tmp_path / "fonti")]) == 0
    printed = capsys.readouterr().out
    assert "anno = 2025; estate_decessi_totale = 10" in printed and "Decisione registrata: nessuna" in printed


def test_approva_records_sha_of_newest_preview_after_confirmation(tmp_path, capsys):
    fonti = tmp_path / "fonti"
    folder = _preview(fonti)
    registry = _register(tmp_path / "registro.json", [_entry("ape-ab", limiti_aperti=["Limite precedente"])])
    asked = []
    code = dec.main(["approva", "ape-ab", "--da", "Persona Sintetica", "--scelta", "solo A4–A1",
                     "--voci", "APE_A", "--registro", str(registry), "--fonti-dir", str(fonti)],
                    ask=lambda prompt: asked.append(prompt) or "s", today="2026-12-08")
    assert code == 0 and len(asked) == 1
    printed = capsys.readouterr().out
    assert "Riepilogo" in printed and "ripresi dalla decisione precedente" in printed
    assert f"git add {registry}" in printed and "git commit -m" in printed and "git push" in printed
    assert "&&" not in printed  # one command per line: Windows PowerShell 5.1
    text = registry.read_text(encoding="utf-8")
    assert text.endswith("\n") and "A4–A1" in text  # UTF-8, not escaped
    entry = dec.latest(dec.load(registry))["ape-ab"]
    expected = hashlib.sha256((folder / "ape_ab_per_comune.csv").read_bytes()).hexdigest()
    assert entry == {
        "indicatore": "ape-ab", "decisione": "approvato", "scelta": "solo A4–A1", "voci_approvate": ["APE_A"],
        "atlante": True, "approvato_da": "Persona Sintetica", "ruolo": "manutentore", "data": "2026-12-08",
        "origine": "comando", "dati_verificati": {"cartella": folder.name, "tabella_sha256": expected},
        "note": "", "limiti_aperti": ["Limite precedente"]}
    assert list(entry) == list(dec.FIELDS)
    assert len(dec.load(registry)["decisioni"]) == 2  # appended, history kept


def test_approva_cancelled_or_blocked_leaves_register_unchanged(tmp_path, capsys):
    fonti = tmp_path / "fonti"
    registry = _register(tmp_path / "registro.json", [])
    before = registry.read_bytes()
    args = ["approva", "ape-ab", "--da", "Persona", "--registro", str(registry), "--fonti-dir", str(fonti)]
    assert dec.main(args, ask=lambda _: "s") == 2  # no preview yet
    assert "BLOCKED" in capsys.readouterr().err and registry.read_bytes() == before
    _preview(fonti)
    assert dec.main(args, ask=lambda _: "n") == 1
    assert "Annullato" in capsys.readouterr().out and registry.read_bytes() == before

    def eof(_):
        raise EOFError
    assert dec.main(args, ask=eof) == 1 and registry.read_bytes() == before
    assert dec.main([*args, "--voci", "APE_X", "--si"]) == 2
    assert "APE_X" in capsys.readouterr().err and registry.read_bytes() == before
    assert dec.main(["approva", "ignoto", "--da", "Persona", "--si", "--registro", str(registry)]) == 2
    assert registry.read_bytes() == before


def test_respingi_without_data_and_sospendi(tmp_path, capsys):
    registry = tmp_path / "nuovo" / "registro.json"  # created on first decision
    common = ["--registro", str(registry), "--fonti-dir", str(tmp_path / "assente"), "--si"]
    assert dec.main(["respingi", "patto-sindaci", "--da", "Persona", "--senza-dati",
                     "--limite", "Primo", "--limite", "Secondo", *common], today="2026-12-09") == 0
    entry = dec.latest(dec.load(registry))["patto-sindaci"]
    assert entry["decisione"] == "respinto" and entry["atlante"] is False and entry["dati_verificati"] is None
    assert entry["limiti_aperti"] == ["Primo", "Secondo"] and entry["origine"] == "comando"
    assert dec.main(["sospendi", "patto-sindaci", "--da", "Persona", "--senza-dati", *common]) == 0
    assert dec.latest(dec.load(registry))["patto-sindaci"]["decisione"] == "sospeso"
    capsys.readouterr()


def test_invalid_register_blocks(tmp_path, capsys):
    registry = tmp_path / "registro.json"
    registry.write_text('{"schema_version": "x"}', encoding="utf-8")
    assert dec.main(["elenco", "--registro", str(registry)]) == 2
    assert "non valido" in capsys.readouterr().err


def test_dashboard_previews_apply_decisions(tmp_path):
    fonti = tmp_path / "fonti"
    items = [{"id": "X01", "label": "Prima", "note": ""}, {"id": "X02", "label": "Seconda", "note": ""}]
    _preview(fonti, "prova-20261207-100000", prefix="prova", items=items)
    _preview(fonti, "respinta-20261207-100000", prefix="respinta", items=items)
    _preview(fonti, "sospesa-20261207-100000", prefix="sospesa", items=items)
    registry = _register(tmp_path / "registro.json", [
        _entry("prova", voci_approvate=["X02"], scelta="solo la seconda"),
        _entry("respinta"), _entry("respinta", "respinto"),  # the last entry counts
        _entry("sospesa", "sospeso")])
    previews = load_previews(fonti, decisions_path=registry)
    shown = previews["by_code"]["001007"]
    assert [(i["id"], i["source"]) for i in shown] == [("X02", "Fonte sintetica"), ("X01", "Fonte sintetica"),
                                                       ("X02", "Fonte sintetica")]
    approved, suspended = shown[0], shown[1:]
    assert approved["approval"] == ("Approvato da manutentore il 2026-12-07 · scelta: solo la seconda"
                                    " · indicatore tecnico, non approvazione scientifica")
    assert all("approval" not in item for item in suspended)
    assert [s["folder"] for s in previews["sources"]] == ["prova-20261207-100000", "sospesa-20261207-100000"]
    # Without a register every item is shown, as before.
    assert len(load_previews(fonti, decisions_path=None)["by_code"]["001007"]) == 6
    # A missing register file means no decision.
    assert len(load_previews(fonti, decisions_path=tmp_path / "assente.json")["by_code"]["001007"]) == 6


def test_dashboard_page_renders_approval_line():
    from epah_diagnosis import municipal_dashboard_v0_5 as page
    assert "if(it.approval)c.append(el('p','meta approval',it.approval))" in page._TEMPLATE
    assert "non sono approvati" not in page._TEMPLATE and "nucleo dei 16" not in page._TEMPLATE
    assert "non sono (ancora) indicatori dell'atlante" in page._TEMPLATE


def test_cli_dispatch(capsys, tmp_path):
    from epah_diagnosis import workflow_cli as cli
    assert "decisioni" in cli._DAILY
    registry = _register(tmp_path / "registro.json", [])
    assert cli.main(["decisioni", "elenco", "--registro", str(registry),
                     "--fonti-dir", str(tmp_path / "assente")]) == 0
    assert "Nessuna anteprima" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["decisioni"])
