"""Synthetic regressions for the page "Decisioni sugli indicatori" (atlas/decisioni.html)."""
from __future__ import annotations

import html
import json
import re
import shlex
from urllib.parse import parse_qs, urlsplit

import pytest

from epah_diagnosis import atlante_integrativi_v0_5 as integ
from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import pages_site_v0_5 as site
from epah_diagnosis import pannello_decisioni_v0_5 as pan

TOWNS = {f"001{i:03d}": f"Comune sintetico {i:02d}" for i in range(1, 28)}
LOCAL = re.compile(r"/home/|/Users/|/tmp/|[A-Za-z]:\\\\?Users")


def _previews(fonti):
    ape = out.write_preview(
        fonti / "ape-ab-20261207-100000", prefix="ape-ab", table="ape_ab_per_comune.csv",
        source="APE sintetici", year="2026",
        items=[{"id": "APE_A", "label": "Classe A4–A1", "note": ""}, {"id": "APE_AB", "label": "A4–B", "note": ""}],
        values={c: {"APE_A": out.item("10,0 %", "1 su 10", "2026"), "APE_AB": out.item("20,0 %", "2 su 10", "2026")}
                for c in TOWNS}, municipalities=TOWNS)
    cit = fonti / "impianti-termici-20261207-110000"
    out.write_preview(cit, prefix="impianti-termici", table="impianti_termici_per_comune.csv",
                      source="Catasto sintetico", year="2025",
                      items=[{"id": "CIT01", "label": "Gasolio o GPL", "note": ""}],
                      values={c: {"CIT01": out.item("5,0 %", "2 su 40", "2025")} for c in list(TOWNS)[:25]},
                      municipalities=TOWNS)
    return ape, dec.latest_preview(fonti, "impianti-termici").sha256


def _entry(indicatore, decisione, **changes):
    entry = {"indicatore": indicatore, "decisione": decisione, "scelta": "", "voci_approvate": [],
             "atlante": decisione == "approvato", "approvato_da": "Persona di prova", "ruolo": "manutentore",
             "data": "2026-12-07", "origine": "chat", "dati_verificati": None, "note": "",
             "limiti_aperti": []}
    entry.update(changes)
    return entry


def _atlas_data(atlas):
    indicators = [{"id": f"S{i:02d}", "name": f"Indicatore sintetico {i:02d}", "available": i % 4 != 0,
                   "count": 0 if i % 4 == 0 else 27, "evidence": "technical_v0_4_candidate_unreviewed"
                   if i % 4 else "not_available"} for i in range(1, 17)]
    (atlas / "atlas_data.json").write_text(json.dumps({
        "status": "technical_draft_do_not_publish", "publication_allowed": False, "no_composite_score": True,
        "synthetic_fixture": True, "municipality_count": 27, "indicators": indicators,
        "municipalities": []}), encoding="utf-8")


def _setup(tmp_path):
    fonti = tmp_path / "fonti"
    _, cit_sha = _previews(fonti)
    registry = tmp_path / "registro.json"
    registry.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [
        _entry("ape-ab", "approvato", scelta="solo A4–A1 (classe B esclusa)", voci_approvate=["APE_A"],
               limiti_aperti=["Primo limite sintetico.", "Secondo limite & prova"],
               dati_verificati={"cartella": "ape-ab-20261201-090000", "tabella_sha256": "0" * 64}),
        _entry("impianti-termici", "approvato"),  # superseded: the last entry counts
        _entry("impianti-termici", "sospeso", atlante=False,
               dati_verificati={"cartella": "impianti-termici-20261207-110000", "tabella_sha256": cit_sha}),
        _entry("urbanizzazione", "respinto", atlante=False),
    ]}, ensure_ascii=False), encoding="utf-8")
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    _atlas_data(atlas)
    return fonti, registry, atlas


def _cards(page):
    return {m.group(1): m.group(0) for m in re.finditer(r'<article class="card" id="dec-([a-z0-9-]+)">.*?</article>',
                                                         page, re.S)}


def _links(card):
    return {m.group(2): html.unescape(m.group(1))
            for m in re.finditer(r'<a class="btn act-\w+" href="([^"]+)"[^>]*>(\w+)</a>', card)}


def test_cards_show_every_command_with_state_preview_and_fingerprint(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    path = pan.build(atlas, fonti, decisions_path=registry, comuni_href="../comuni.html")
    page = path.read_text(encoding="utf-8")
    cards = _cards(page)
    assert set(cards) == {n for n in dec.indicators()}
    ape, cit, urb = cards["ape-ab"], cards["impianti-termici"], cards["urbanizzazione"]
    assert "Ultima decisione: approvato" in ape and "Persona di prova (manutentore)" in ape
    assert "solo A4–A1 (classe B esclusa)" in ape and "<dd>APE_A</dd>" in ape and "<dd>sì</dd>" in ape
    assert "Secondo limite &amp; prova" in ape and "Limiti aperti (2)" in ape
    assert "ape-ab-20261207-100000" in ape and "copertura 27/27 Comuni" in ape
    assert "APE residenziali in classe migliore di B" in ape  # HELP of the command
    assert 'class="fp diff"' in ape and "DIVERSA" in ape
    assert "Ultima decisione: sospeso" in cit and 'class="fp same"' in cit and "copertura 25/27" in cit
    assert "Ultima decisione: respinto" in urb and "non registrata" in urb and "nessuna anteprima completa" in urb
    assert "Ultima decisione: nessuna" in cards["patto-sindaci"]
    assert 'class="banner">Impronta dei dati diversa per: ape-ab.' in page
    assert "Decisioni tecniche del manutentore, non approvazione scientifica" in page
    assert 'href="../comuni.html"' in page
    manifest = json.loads((atlas / "decisioni.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "technical_draft_do_not_publish" and manifest["scientific_approval"] is False
    assert manifest["registro_sha256"] == dec.hashlib.sha256(registry.read_bytes()).hexdigest()
    by_name = {i["indicatore"]: i for i in manifest["indicatori"]}
    assert by_name["ape-ab"]["impronta"] == "diversa" and by_name["impianti-termici"]["impronta"] == "uguale"
    assert by_name["urbanizzazione"]["impronta"] == "non registrata" and by_name["patto-sindaci"]["decisione"] is None


def test_each_indicator_is_one_row_with_a_readable_name(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    page = pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8")
    rows = {name: re.search(r"<summary>(.*?)</summary>", card, re.S)[1] for name, card in _cards(page).items()}
    assert page.count('<details class="riga">') == len(rows)
    for name, row in rows.items():
        assert "epah " not in row and "online" not in row and "--file" not in row, name
    assert "approvato" in rows["ape-ab"] and "cambiati" in rows["ape-ab"]
    assert "nessuna" in rows["patto-sindaci"] and "gli stessi" in rows["impianti-termici"]
    record = {"name": "x", "help": "V05-19: quota di famiglie (ISTAT 2021) (online)", "entry": None}
    assert pan.readable_name(record, {}) == "Quota di famiglie"
    record["entry"] = {"voci_approvate": ["A", "B"]}
    assert pan.readable_name(record, {"A": "Uno", "B": "Due"}) == "Uno; Due"
    assert pan.readable_name(record, {"A": "Uno"}) == "Quota di famiglie"


def test_prefill_links_use_form_ids_and_dropdown_options(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    page = pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8")
    form = pan.issue_form()
    assert form["ids"] == ["indicator", "decision", "choice", "items", "atlas", "limits", "who"]
    links = _links(_cards(page)["ape-ab"])
    assert set(links) == {"Approva", "Sospendi", "Respingi"}
    approve = links["Approva"]
    parts = urlsplit(approve)
    assert f"{parts.scheme}://{parts.netloc}" == "https://github.com"
    assert parts.path == "/REC-Tools/EPAH-diagnosis/issues/new"
    assert "+" not in parts.query and "%20" in parts.query and "s%C3%AC" in parts.query
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert query == {"template": "decisione_indicatore.yml", "title": "[Decisione] ape-ab: approvato",
                     "indicator": "ape-ab", "decision": "approvato", "atlas": "sì",
                     "choice": "solo A4–A1 (classe B esclusa)", "items": "APE_A",
                     "limits": "Primo limite sintetico.\nSecondo limite & prova"}
    for key in ("indicator", "decision", "atlas"):
        assert query[key] in form["options"][key]
    suspend = {k: v[0] for k, v in parse_qs(urlsplit(links["Sospendi"]).query).items()}
    assert suspend["decision"] == "sospeso" and suspend["atlas"] == "no"
    assert "choice" not in suspend and "items" not in suspend and "who" not in suspend
    nothing = {k: v[0] for k, v in parse_qs(urlsplit(_links(_cards(page)["patto-sindaci"])["Respingi"]).query).items()}
    assert nothing == {"template": "decisione_indicatore.yml", "title": "[Decisione] patto-sindaci: respinto",
                       "indicator": "patto-sindaci", "decision": "respinto", "atlas": "no"}
    # A command missing from the form's list becomes "altro"; the name stays in the title.
    other = parse_qs(urlsplit(pan.prefill_url("nuova-fonte", "approvato", None, form)).query)
    assert other["indicator"] == ["altro"] and other["title"] == ["[Decisione] nuova-fonte: approvato"]
    assert other["atlas"] == ["sì"]
    # No control pretends to write the register.
    assert "<form" not in page and "method=" not in page and "fetch(" not in page


@pytest.mark.parametrize("name", ["decessi-stagionali", "consumi-elettrici"])
def test_approval_link_preserves_latest_atlas_exclusion(tmp_path, name):
    fonti, registry, atlas = _setup(tmp_path)
    payload = json.loads(registry.read_text(encoding="utf-8"))
    payload["decisioni"] += [_entry(name, "approvato", atlante=True),
                             _entry(name, "approvato", atlante=False)]
    registry.write_text(json.dumps(payload), encoding="utf-8")
    before = registry.read_bytes()
    card = _cards(pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8"))[name]
    assert "Ultima decisione: approvato" in card
    assert "<dt>In atlante</dt><dd>no</dd>" in card
    links = _links(card)
    manifest = json.loads((atlas / "decisioni.json").read_text(encoding="utf-8"))
    item = next(i for i in manifest["indicatori"] if i["indicatore"] == name)
    assert item["decisione"]["atlante"] is False
    for action, decision, label in pan.ACTIONS:
        query = parse_qs(urlsplit(links[label]).query)
        assert query["decision"] == [decision]
        assert query["atlas"] == ["no"]
        assert item["modulo_github"][action] == links[label]
    assert registry.read_bytes() == before


def test_pc_commands_and_copy_button(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    card = _cards(pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8"))["ape-ab"]
    assert "Oppure dal PC" in card
    codes = [html.unescape(c) for c in re.findall(r"<code id=\"cmd-[^\"]+\">([^<]+)</code>", card)]
    assert codes == ["uv run --locked epah decisioni mostra ape-ab",
                     'uv run --locked epah decisioni approva ape-ab --da "Nome Cognome"'
                     " --scelta 'solo A4–A1 (classe B esclusa)' --voci APE_A",
                     'uv run --locked epah decisioni sospendi ape-ab --da "Nome Cognome"',
                     'uv run --locked epah decisioni respingi ape-ab --da "Nome Cognome"']
    assert card.count('class="copy"') == 4
    # The command is accepted by the real parser of `epah decisioni`.
    args = dec._parser().parse_args(["approva", "ape-ab", "--da", "Nome Cognome"])
    assert args.indicatore == "ape-ab" and args.da == "Nome Cognome"


@pytest.mark.parametrize("atlas_allowed", [True, False])
def test_copied_approval_preserves_latest_ape_restrictions(tmp_path, atlas_allowed):
    fonti, registry, atlas = _setup(tmp_path)
    payload = json.loads(registry.read_text(encoding="utf-8"))
    # An older unrestricted approval must not override the latest restricted one.
    payload["decisioni"].insert(0, _entry("ape-ab", "approvato"))
    expected = next(e for e in payload["decisioni"][1:] if e["indicatore"] == "ape-ab")
    expected["atlante"] = atlas_allowed
    registry.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    before = registry.read_bytes()
    card = _cards(pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8"))["ape-ab"]
    copied = html.unescape(re.search(r'<code id="cmd-ape-ab-approva">([^<]+)</code>', card).group(1))
    tokens = shlex.split(copied)
    assert tokens[:5] == ["uv", "run", "--locked", "epah", "decisioni"]
    args = dec._parser().parse_args(tokens[5:])
    assert args.azione == "approva" and args.indicatore == "ape-ab"
    assert args.voci == ["APE_A"] == expected["voci_approvate"]
    assert args.scelta == expected["scelta"]
    assert args.senza_atlante is (not atlas_allowed)
    manifest = json.loads((atlas / "decisioni.json").read_text(encoding="utf-8"))
    ape = next(i for i in manifest["indicatori"] if i["indicatore"] == "ape-ab")
    assert ape["comandi"]["approva"] == copied
    assert registry.read_bytes() == before


def test_core_section_is_read_only(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    page = pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8")
    core = page[page.index('id="nucleo"'):]
    assert pan.CORE_NOTE in core and "Sola lettura" in core
    assert core.count("<tr><td") == 16 and "Indicatore sintetico 04" in core
    assert "27 su 27 Comuni" in core and "0 su 27 Comuni" in core and "not_available" in core
    assert "issues/new" not in core and "<button" not in core
    manifest = json.loads((atlas / "decisioni.json").read_text(encoding="utf-8"))
    assert manifest["nucleo"]["sola_lettura"] is True and len(manifest["nucleo"]["indicatori"]) == 16
    assert manifest["core_indicator_slots"] == 16 and manifest["core_changed"] is False
    (atlas / "atlas_data.json").unlink()
    page = pan.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8")
    assert "non disponibili per questa run" in page


def test_no_local_paths_and_missing_or_invalid_register(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    pan.build(atlas, fonti, decisions_path=registry)
    for name in ("decisioni.html", "decisioni.json"):
        text = (atlas / name).read_text(encoding="utf-8")
        assert not LOCAL.search(text) and str(tmp_path) not in text
    page = pan.build(atlas, None, decisions_path=tmp_path / "assente.json").read_text(encoding="utf-8")
    assert "Nessuna decisione registrata" in page and "Ultima decisione: approvato" not in page
    assert "anteprime non disponibili" in page
    assert json.loads((atlas / "decisioni.json").read_text(encoding="utf-8"))["registro_presente"] is False
    registry.write_text(json.dumps({"schema_version": "x", "decisioni": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="non valido"):
        pan.build(atlas, fonti, decisions_path=registry)


def test_foreign_page_is_not_overwritten(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    (atlas / "decisioni.html").write_text("altro", encoding="utf-8")
    with pytest.raises(FileExistsError):
        pan.build(atlas, fonti, decisions_path=registry)
    assert (atlas / "decisioni.html").read_text(encoding="utf-8") == "altro"


def test_site_banner_links_decisions_only_when_page_exists(tmp_path):
    stage = tmp_path / "site"
    (stage / "atlas").mkdir(parents=True)
    page = stage / "atlas" / "index.html"
    page.write_text("<html><body><p>x</p></body></html>", encoding="utf-8")
    site._add_banner(page, stage)
    assert "Decisioni</a>" not in page.read_text(encoding="utf-8")
    (stage / "atlas" / "decisioni.html").write_text("<html><body></body></html>", encoding="utf-8")
    page.write_text("<html><body><p>x</p></body></html>", encoding="utf-8")
    site._add_banner(page, stage)
    assert 'href="../atlas/decisioni.html">Decisioni</a>' in page.read_text(encoding="utf-8")


def test_dashboard_chain_writes_page_and_links_it(tmp_path):
    from test_pages_site_v0_5 import _hub
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert (out / "atlas" / "decisioni.html").is_file()
    assert 'href="atlas/decisioni.html">Decisioni</a>' in (out / "index.html").read_text(encoding="utf-8")
    assert 'href="atlas/decisioni.html">Decisioni sugli indicatori</a>' in (out / "comuni.html").read_text(
        encoding="utf-8")
    decisions = (out / "atlas" / "decisioni.html").read_text(encoding="utf-8")
    assert site._banner_count(decisions) == 1 and 'href="../comuni.html"' in decisions


def test_integrativi_page_links_decisions(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    page = integ.build(atlas, fonti, decisions_path=registry, decisioni_href="decisioni.html",
                       draw=lambda *a: None)
    assert 'href="decisioni.html">Decisioni sugli indicatori</a>' in page.read_text(encoding="utf-8")
