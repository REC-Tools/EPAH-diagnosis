"""Synthetic end-to-end regressions for the single atlas (v0.6 PR 3, "atlante unico").

Fictional `epah fonti` previews (one numeric, one categorical) and fictional
maintainer decisions: the approved and coherent open-source indicators enter
the atlas after the v0.4 core, in the order of config/atlas_indicators.json,
and flow into maps, charts, evidence ledger, review pack, portal, municipal
PDF sheets, Dashboard per Comune and Signals page. An indicator without a
decision, outside the approved items or whose table differs from the one
examined at approval does not enter and is listed as not acquired.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shlex

from pypdf import PdfReader
import pytest

from epah_diagnosis import atlas_registry_v0_6 as atlas_registry
from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import online_previews_v0_5 as online
from epah_diagnosis import pochi_casi_v0_6
from epah_diagnosis import synthetic_example_v0_4 as example
from epah_diagnosis.editorial_catalog_v0_4 import CATALOG
from epah_diagnosis.fonti_atlante_v0_6 import atlas_series, fingerprint_reminder
from epah_diagnosis.municipal_dashboard_v0_5 import build as build_dashboard
from epah_diagnosis.output_bundle_quality_v0_4 import audit_bundle
from epah_diagnosis.output_hub_v0_4 import build as build_hub, brief_pages
from epah_diagnosis.output_quality_v0_4 import audit, _sha
from epah_diagnosis.review_pack_v0_4 import build as build_review
from epah_diagnosis.visual_atlas_v0_4 import STATUS, _render_atlas, append_open_indicators

CODES = [f"001{i:03d}" for i in range(1, 28)]
CIT_MISSING = ("001005", "001020")
DEG_MISSING = ("001007",)
FLAGGED = "001003"
LOCAL = re.compile(r"/home/|/Users/|[A-Za-z]:\\\\?Users")


def _names():
    return {code: ("Synthetic Vallè 01" if i == 1 else f"Synthetic Comune {i:02d}")
            for i, code in enumerate(CODES, 1)}


def _numeric(fonti):
    values, extra = {}, {}
    for index, code in enumerate(CODES, 1):
        if code in CIT_MISSING:
            continue  # not covered: missing, never zero
        caution = ("Pochi gruppi termici: quota instabile.", True) if code == FLAGGED else ()
        values[code] = {"CIT01": out.item(f"{index / 40 * 100:.1f} %".replace(".", ","), f"{index} su 40", "2025",
                                          *caution),
                        "CIT02": out.item("5,0 %", "2 su 40", "2025")}
        extra[code] = {"comb_gruppi_totali": "40", "comb_gasolio": str(index), "comb_gpl": "0", "comb_solidi": "2"}
    out.write_preview(fonti / "impianti-termici-20261207-100000", prefix="impianti-termici",
                      table="impianti_termici_per_comune.csv", source="Catasto sintetico", year="2025",
                      items=[{"id": "CIT01", "label": "Gasolio o GPL", "note": "Nota CIT01."},
                             {"id": "CIT02", "label": "Solidi", "note": ""}],
                      values=values, municipalities=_names(), extra_columns=extra)


def _categorical(fonti):
    labels = {"1": "Città", "2": "Piccole città e sobborghi", "3": "Aree rurali"}
    values, extra = {}, {}
    for index, code in enumerate(CODES):
        if code in DEG_MISSING:
            continue
        cls = "3" if index % 3 else "2"
        values[code] = {"degurba": out.item(f"{labels[cls]} ({cls})", "LAU 2024", "2024")}
        extra[code] = {"degurba_classe": cls}
    out.write_preview(fonti / "urbanizzazione-20261207-100000", prefix="urbanizzazione",
                      table="urbanizzazione_per_comune.csv", source="Eurostat sintetico", year="2024",
                      items=[{"id": "degurba", "label": "DEGURBA", "note": "Nota degurba."}],
                      values=values, municipalities=_names(), extra_columns=extra)
    return fonti / "urbanizzazione-20261207-100000" / "urbanizzazione_per_comune.csv"


def _ata(fonti):
    values = {code: {"ATA": out.item("Sì (nell'elenco ATA)" if i % 2 else "No", "", "2003")}
              for i, code in enumerate(CODES)}
    extra = {code: {"ata_in_elenco": "1" if i % 2 else "0"} for i, code in enumerate(CODES)}
    out.write_preview(fonti / "tensione-abitativa-20261207-100000", prefix="tensione-abitativa",
                      table="tensione_abitativa_per_comune.csv", source="CIPE sintetico", year="2003",
                      items=[{"id": "ATA", "label": "ATA", "note": ""}],
                      values=values, municipalities=_names(), extra_columns=extra)


def _entry(indicatore, decisione="approvato", **changes):
    entry = {"indicatore": indicatore, "decisione": decisione, "scelta": "", "voci_approvate": [],
             "atlante": decisione == "approvato", "approvato_da": "Persona di prova", "ruolo": "manutentore",
             "data": "2026-12-10", "origine": "chat", "dati_verificati": None, "note": "",
             "limiti_aperti": []}
    entry.update(changes)
    return entry


def _setup(tmp_path):
    fonti = tmp_path / "fonti"
    _numeric(fonti)
    table = _categorical(fonti)
    _ata(fonti)
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [
        _entry("impianti-termici", voci_approvate=["CIT01"]),
        _entry("urbanizzazione", dati_verificati={
            "cartella": "urbanizzazione-20261207-100000",
            "tabella_sha256": hashlib.sha256(table.read_bytes()).hexdigest()}),
        # Table changed after approval: different fingerprint, stays out.
        _entry("tensione-abitativa", dati_verificati={
            "cartella": "tensione-abitativa-20261201-100000", "tabella_sha256": "0" * 64}),
        _entry("ondate-calore-freddo", "sospeso"),
    ]}, ensure_ascii=False), encoding="utf-8")
    return fonti, register


EXPECTED_OPEN = ["CIT01", "degurba"]
PUBLIC_WARNING = ("Attenzione: non è ancora stato verificato che i dati mostrati siano gli stessi "
                  "esaminati al momento dell'approvazione.")


def test_series_admit_only_approved_coherent_indicators_in_registry_order(tmp_path):
    fonti, register = _setup(tmp_path)
    indicators, values, evidence, missing = atlas_series(fonti, register, _names())
    assert [i["id"] for i in indicators] == EXPECTED_OPEN
    reasons = {m["id"]: m["motivo"] for m in missing}
    assert [m["id"] for m in missing] == [i for i in atlas_registry.open_ids() if i not in EXPECTED_OPEN]
    assert "nessuna decisione" in reasons["APE_A"]
    assert "voce non compresa" in reasons["CIT02"]
    assert "impronta SHA-256 diversa" in reasons["ATA"]
    assert "sospeso" in reasons["ondate_calore"]
    cit = values["CIT01"]
    assert set(cit) == set(CODES) - set(CIT_MISSING)  # missing stays absent, never zero
    assert cit["001010"] == {"value": 25.0, "year": "2025", "detail": "10 su 40"}
    assert indicators[0]["unit"] == "% dei gruppi termici" and indicators[0]["count"] == 25
    # Public text: plain warning, no operator instruction; none when the fingerprint matches.
    assert PUBLIC_WARNING in indicators[0]["description"]
    for item in indicators:
        assert "epah decisioni" not in item["description"] and "Impronta" not in item["description"]
    assert PUBLIC_WARNING not in indicators[1]["description"]
    assert evidence["CIT01"]["decision_fingerprint"] == "non_registrata"
    deg = indicators[1]
    assert deg["unit"] == "categoria" and deg["categories"] == ["Piccole città e sobborghi (2)", "Aree rurali (3)"]
    assert set(values["degurba"]) == set(CODES) - set(DEG_MISSING)
    assert evidence["degurba"]["decision_fingerprint"] == "coincide"
    assert evidence["CIT01"]["input_location"].startswith("work/fonti/impianti-termici-")
    for item in indicators:
        assert "epah fonti" in item["source"] and item["evidence"].startswith("technical_")
    # No previews at all: every open-source indicator is listed as not acquired.
    none, _, _, all_missing = atlas_series(None, register, _names())
    assert none == [] and [m["id"] for m in all_missing] == atlas_registry.open_ids()


def test_an_incomplete_indicator_stays_out_and_says_what_is_missing(tmp_path, monkeypatch):
    fonti, register = _setup(tmp_path)

    def reason():
        _, _, _, missing = atlas_series(fonti, register, _names())
        return next((m["motivo"] for m in missing if m["id"] == "CIT01"), None)

    assert reason() is None
    counts = pochi_casi_v0_6.OPEN_COUNTS
    monkeypatch.setattr(pochi_casi_v0_6, "OPEN_COUNTS", {**counts, "CIT01": ("colonna_assente", "gruppi termici", 20)})
    assert "manca la colonna 'colonna_assente'" in reason()
    monkeypatch.setattr(pochi_casi_v0_6, "OPEN_COUNTS", {k: v for k, v in counts.items() if k != "CIT01"})
    assert "OPEN_COUNTS o a NO_CASES" in reason()
    monkeypatch.undo()
    manifest = fonti / "impianti-termici-20261207-100000" / "manifest.json"
    receipt = json.loads(manifest.read_text(encoding="utf-8"))
    receipt["preview"]["items"][0]["note"] = " "
    manifest.write_text(json.dumps(receipt), encoding="utf-8")
    assert "senza avvertenze" in reason()


def test_per_municipality_caution_note_and_counts_reach_atlas_and_dashboard(tmp_path, monkeypatch):
    fonti, register = _setup(tmp_path)
    atlas, _, hub = _chain(tmp_path, fonti, register, monkeypatch)
    payload = json.loads((atlas / "atlas_data.json").read_text(encoding="utf-8"))
    town = next(t for t in payload["municipalities"] if t["code"] == FLAGGED)
    assert town["values"]["CIT01"] == {"value": 7.5, "year": "2025", "detail": "3 su 40",
                                       "note": "Pochi gruppi termici: quota instabile.", "flag": True}
    page = (atlas / "index.html").read_text(encoding="utf-8")
    assert "Pochi gruppi termici: quota instabile." in page and "caution(tr.lastChild,v)" in page
    assert audit_bundle(hub)["status"]
    build_dashboard(atlas, tmp_path / "comuni.html", decisions_page=False)
    dashboard = (tmp_path / "comuni.html").read_text(encoding="utf-8")
    for expected in ("Pochi gruppi termici: quota instabile.", "3 su 40", "caution(c,v)", "'dettaglio','nota','segnala'"):
        assert expected in dashboard


def test_few_cases_are_marked_even_when_the_source_does_not_say_so(tmp_path):
    fonti, register = _setup(tmp_path)
    table = fonti / "impianti-termici-20261207-100000" / "impianti_termici_per_comune.csv"
    with table.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    row = next(r for r in rows if r["codice_istat"] == "001010")
    row.update(comb_gruppi_totali="19", CIT01_dettaglio="10 su 19")
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest = table.parent / "manifest.json"
    receipt = json.loads(manifest.read_text(encoding="utf-8"))
    receipt["impianti_termici_per_comune_sha256"] = hashlib.sha256(table.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(receipt), encoding="utf-8")
    cells = atlas_series(fonti, register, _names())[1]["CIT01"]
    assert cells["001010"]["note"] == "Meno di 20 gruppi termici (19): valore poco stabile."
    assert cells["001010"]["flag"] is True and "flag" not in cells["001011"]


def _chain(tmp_path, fonti, register, monkeypatch):
    registry_csv, geometry, metrics, payload = example._inputs(tmp_path / "inputs")
    manifest = {"status": STATUS, "publication_allowed": False, "scientific_approval": False,
                "synthetic_fixture": True, "registry_sha256": _sha(registry_csv), "input_evidence": {}}
    extra, evidence = append_open_indicators(payload, manifest, _names(), fonti, register)
    atlas = tmp_path / "atlas"
    (atlas / "charts").mkdir(parents=True)
    _render_atlas(atlas, payload, manifest, registry_csv, geometry, metrics=(*metrics, *extra), evidence=evidence)
    review = build_review(atlas, registry_csv, tmp_path / "review")
    hub = build_hub(atlas, review, tmp_path / "hub")
    return atlas, review, hub


def test_open_indicators_flow_through_atlas_sheets_portal_dashboard_and_signals(tmp_path, monkeypatch):
    fonti, register = _setup(tmp_path)
    atlas, review, hub = _chain(tmp_path, fonti, register, monkeypatch)
    ids = list(CATALOG) + EXPECTED_OPEN

    payload = json.loads((atlas / "atlas_data.json").read_text(encoding="utf-8"))
    manifest = json.loads((atlas / "atlas_manifest.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in payload["indicators"]] == ids
    assert manifest["indicator_slots"] == 18
    assert manifest["indicators_available"][-2:] == EXPECTED_OPEN
    assert {m["id"] for m in manifest["open_indicators_not_acquired"]} == {"APE_A", "CIT02", "CIT03", "ondate_calore",
                                                                            "ATA", "ADA", "H28", "H12", "H27", "H32_1",
                                                                            "reddito_medio", "quota_reddito_pensione", "quota_80_piu", "quota_affitto",
                                                                            "pensione_media", "fuori_centro", "pm10_legna_famiglia",
                                                                            "auto_sotto_euro4", "famiglie_monogenitore", "abitazioni_edificio_singolo",
                                                                            "occupati_20_64", "stress_caldo", "stress_freddo", "lavoro_fuori_comune",
                                                                            "ape_senza_riscaldamento", "ape_solare", "reddito_lavoro_dipendente",
                                                                            "famiglie_soli_stranieri", "copertura_fibra"}
    assert payload["no_composite_score"] is True and payload["status"] == STATUS
    for code in CIT_MISSING:
        town = next(t for t in payload["municipalities"] if t["code"] == code)
        assert "CIT01" not in town["values"]
    for iid in EXPECTED_OPEN:
        for kind in ("map", "distribution"):
            for suffix in ("png", "svg"):
                assert (atlas / "charts" / f"{iid}_{kind}.{suffix}").stat().st_size > 1000
    profile = payload["distribution_policy"]["chart_profiles"]["degurba"]
    assert profile["category_counts"] == {"Piccole città e sobborghi (2)": 8, "Aree rurali (3)": 18}
    assert profile["missing_municipalities"] == list(DEG_MISSING)
    svg = (atlas / "charts" / "degurba_map.svg").read_text(encoding="utf-8")
    assert "Aree rurali (3)" in svg and "non priorità" in svg and "Dato mancante (1)" in svg
    assert "18</strong>" in (atlas / "index.html").read_text(encoding="utf-8")

    ledger = json.loads((review / "evidence_ledger.json").read_text(encoding="utf-8"))
    assert [i["indicator_id"] for i in ledger["indicators"]] == ids
    deg = ledger["indicators"][-1]
    assert deg["missing_reasons"] == {"no_source_record": 1}
    assert deg["declared_input_evidence"]["decision_fingerprint"] == "coincide"

    report = audit_bundle(hub)
    assert report["indicator_slots"] == 18 and report["summary_pages"] == brief_pages(18) == 2
    assert audit(review, atlas=atlas)["status"] == "technical_output_consistency_passed"
    pages = [p.extract_text() or "" for p in PdfReader(str(hub / "sheets" / "pdf" / "001010.pdf")).pages]
    flat = [" ".join(page.split()) for page in pages]
    open_names = [m["name"] for m in payload["indicators"] if m["id"] in EXPECTED_OPEN]
    assert len(pages) == 3 and all(name in flat[2] for name in open_names)
    sheet = " ".join(flat)
    assert not any(code in sheet for code in EXPECTED_OPEN)  # internal codes stay out
    assert "Dato mancante" not in sheet.split(open_names[0])[1].split("Tra i Comuni")[0][:60]
    portal = (hub / "index.html").read_text(encoding="utf-8")
    assert "CIT01 · Gruppi termici a gasolio o GPL" in portal and "Tre pagine A4 per Comune" in portal
    assert "16 indicatori" not in portal and "2 pagine)" in portal
    assert "Aree rurali (3)" in sheet or "Piccole città" in sheet

    monkeypatch.setattr(online, "DECISIONS_PATH", register)
    page = build_dashboard(hub / "atlas", tmp_path / "comuni" / "index.html", hub / "sheets", fonti)
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',
                                page.read_text(encoding="utf-8"), re.S).group(1)
                      .replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&"))
    assert [i["id"] for i in data["indicators"]] == ids
    town = next(t for t in data["municipalities"] if t["code"] == "001010")
    assert town["values"]["degurba"]["value"] == "Piccole città e sobborghi (2)"
    shown = {item["id"] for items in (data["previews"] or {"by_code": {}})["by_code"].values() for item in items}
    assert not shown & set(ids)  # one value, one place: atlas items are not repeated as previews
    assert "CIT02" in shown  # an item not in the atlas stays a preview
    text = page.read_text(encoding="utf-8")
    assert "nucleo dei 16" not in text and "16 dell'atlante" not in text

    pointer = (hub / "atlas" / "integrativi.html").read_text(encoding="utf-8")
    assert 'href="index.html"' in pointer and "CIT01" in pointer and "impronta SHA-256 diversa" in pointer
    assert "<img" not in pointer and not (hub / "atlas" / "integrativi").exists()
    signals = json.loads((hub / "atlas" / "segnali.json").read_text(encoding="utf-8"))
    used = {i["id"]: i for i in signals["usati"]}
    assert used["CIT01"]["origine"] == "fonte aperta: impianti-termici" and used["CIT01"]["verso"] == "higher"
    assert "degurba" in {i["id"] for i in signals["esclusi"]}
    for path in (page, hub / "atlas" / "integrativi.html", hub / "atlas" / "atlas_data.json"):
        body = path.read_text(encoding="utf-8")
        assert str(tmp_path) not in body and not LOCAL.search(body)


def test_without_previews_the_atlas_keeps_the_core_and_lists_open_indicators(tmp_path, monkeypatch):
    _, register = _setup(tmp_path)
    atlas, _, hub = _chain(tmp_path, None, register, monkeypatch)
    payload = json.loads((atlas / "atlas_data.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in payload["indicators"]] == list(CATALOG)
    assert [m["id"] for m in payload["open_indicators_not_acquired"]] == atlas_registry.open_ids()
    assert audit_bundle(hub)["indicator_slots"] == 16
    assert len(PdfReader(str(hub / "sintesi.pdf")).pages) == 2


def _receipt(command, fingerprint="non_registrata", **decision):
    return {"command": command, "decision_fingerprint": fingerprint,
            "decision": {"scelta": "", "voci_approvate": [], "ruolo": "manutentore", **decision}}


def test_reminder_gives_the_maintainer_one_powershell_command_per_unverified_source():
    ape = _receipt("epah fonti ape-ab", scelta="solo l'A4–A1 (classe B esclusa)",
                   voci_approvate=["APE_A"], ruolo="referente tecnico")
    cit = _receipt("epah fonti impianti-termici")
    lines = fingerprint_reminder({"APE_A": ape, "CIT01": cit, "CIT02": cit,
                                  "degurba": _receipt("epah fonti urbanizzazione", "coincide"),
                                  "H05": {"evidence_level": "other"}})
    text = "\n".join(lines)
    commands = [line.strip() for line in lines if "decisioni approva" in line]
    # Re-approving must not widen the approval: choice, items and role are repeated.
    assert commands == [
        "uv run --locked epah decisioni approva ape-ab --da 'Nome Cognome' --ruolo 'referente tecnico' "
        "--scelta 'solo l''A4–A1 (classe B esclusa)' --voci APE_A",
        "uv run --locked epah decisioni approva impianti-termici --da 'Nome Cognome'",
    ]
    assert "uv run --locked epah decisioni mostra ape-ab" in text
    assert "CIT01, CIT02" in text and "urbanizzazione" not in text
    assert fingerprint_reminder({"degurba": _receipt("epah fonti urbanizzazione", "coincide")}) == []
    custom = fingerprint_reminder({"CIT01": cit}, fonti_dir="C:\\dati EPAH\\fonti", registro="r.json")
    assert any(line.endswith("--fonti-dir 'C:\\dati EPAH\\fonti' --registro 'r.json'") for line in custom)


def test_reminder_command_is_accepted_by_epah_decisioni_and_keeps_the_approval(tmp_path):
    fonti, register = _setup(tmp_path)
    _, _, evidence, _ = atlas_series(fonti, register, _names())
    command = next(line for line in fingerprint_reminder(evidence) if "decisioni approva" in line)
    argv = shlex.split(command)[5:]  # after "uv run --locked epah decisioni"
    assert dec.main([*argv, "--si", "--registro", str(register), "--fonti-dir", str(fonti)]) == 0
    assert dec.latest(dec.load(register))["impianti-termici"]["voci_approvate"] == ["CIT01"]
    indicators, _, evidence, _ = atlas_series(fonti, register, _names())
    assert [i["id"] for i in indicators] == EXPECTED_OPEN
    assert PUBLIC_WARNING not in indicators[0]["description"] and fingerprint_reminder(evidence) == []


@pytest.mark.parametrize("count, pages", [(1, 2), (16, 2), (20, 2), (21, 3), (40, 3), (41, 4)])
def test_portal_brief_grows_by_one_page_every_twenty_indicators(count, pages):
    assert brief_pages(count) == pages


def test_portal_brief_with_many_indicators_is_paginated(tmp_path):
    from epah_diagnosis.output_hub_v0_4 import _brief
    metrics = [{"id": f"X{i:02d}", "name": f"Indicatore sintetico {i}", "available": i % 3 > 0,
                "years": ["2024"] if i % 3 else []} for i in range(45)]
    _brief(tmp_path / "sintesi.pdf", metrics, synthetic_fixture=True)
    pages = [p.extract_text() or "" for p in PdfReader(str(tmp_path / "sintesi.pdf")).pages]
    assert len(pages) == 4 and "4 / 4" in pages[-1] and "(segue)" in pages[2]
    assert all(f"X{i:02d}" in " ".join(pages[1:]) for i in range(45))
