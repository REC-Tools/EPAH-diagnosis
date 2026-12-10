"""Synthetic regressions for the atlas section "Indicatori da fonti aperte"."""
from __future__ import annotations

import hashlib
import json
import re

from epah_diagnosis import atlante_integrativi_v0_5 as integ
from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import online_previews_v0_5 as previews

# 27 synthetic Comuni, deliberately listed out of code order.
TOWNS = {f"001{i:03d}": f"Comune sintetico {i:02d}" for i in range(27, 0, -1)}
CIT_ITEMS = [{"id": "CIT01", "label": "Gruppi termici a gasolio o GPL", "note": "Nota sintetica CIT01."},
             {"id": "CIT02", "label": "Gruppi termici a combustibili solidi", "note": "Nota sintetica CIT02."}]
DEG_ITEMS = [{"id": "degurba", "label": "Grado di urbanizzazione (DEGURBA)", "note": "Nota DEGURBA."}]
APE_ITEMS = [{"id": "APE_A", "label": "Classe A4–A1", "note": "Prova."}]
MISSING_CODES = ("001005", "001020")
LOCAL = re.compile(r"/home/|/Users/|[A-Za-z]:\\\\?Users")


def _numeric(fonti_dir):
    values, extra = {}, {}
    for index, code in enumerate(sorted(TOWNS), 1):
        if code in MISSING_CODES:
            continue  # not covered by the source: written as missing, never zero
        total, oil = 40, index  # value grows with the code: the table must still follow the code
        values[code] = {"CIT01": out.item(f"{oil / total * 100:.1f} %".replace(".", ","), f"{oil} su {total}", "2025"),
                        "CIT02": out.item("5,0 %", f"2 su {total}", "2025")}
        extra[code] = {"comb_gruppi_totali": str(total), "comb_gasolio": str(oil), "comb_gpl": "0",
                       "comb_solidi": "2"}
    folder = fonti_dir / "impianti-termici-20261207-100000"
    out.write_preview(folder, prefix="impianti-termici", table="impianti_termici_per_comune.csv",
                      source="Catasto sintetico", year="2025", items=CIT_ITEMS, values=values,
                      municipalities=TOWNS, extra_columns=extra)
    return folder


def _categorical(fonti_dir):
    labels = {"1": "Città", "2": "Piccole città e sobborghi", "3": "Aree rurali"}
    values, extra = {}, {}
    for index, code in enumerate(sorted(TOWNS)):
        cls = "3" if index % 3 else "2"
        values[code] = {"degurba": out.item(f"{labels[cls]} ({cls})", "LAU 2024", "2024")}
        extra[code] = {"degurba_classe": cls}
    folder = fonti_dir / "urbanizzazione-20261207-100000"
    out.write_preview(folder, prefix="urbanizzazione", table="urbanizzazione_per_comune.csv",
                      source="Eurostat sintetico", year="2024", items=DEG_ITEMS, values=values,
                      municipalities=TOWNS, extra_columns=extra)
    return folder


def _ape(fonti_dir):
    values = {code: {"APE_A": out.item("10,0 %", "1 su 10", "2026")} for code in TOWNS}
    out.write_preview(fonti_dir / "ape-ab-20261207-100000", prefix="ape-ab", table="ape_ab_per_comune.csv",
                      source="APE sintetici", year="2026", items=APE_ITEMS, values=values, municipalities=TOWNS)


def _entry(indicatore, decisione="approvato", **changes):
    entry = {"indicatore": indicatore, "decisione": decisione, "scelta": "", "voci_approvate": [],
             "atlante": decisione == "approvato", "approvato_da": "Persona di prova", "ruolo": "manutentore",
             "data": "2026-12-07", "origine": "chat", "dati_verificati": None, "note": "",
             "limiti_aperti": []}
    entry.update(changes)
    return entry


def _register(path, entries):
    path.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                "decisioni": entries}, ensure_ascii=False), encoding="utf-8")
    return path


def _geometry():
    features = []
    for i, (code, name) in enumerate(sorted(TOWNS.items())):
        x, y = 7 + (i % 9) * .04, 45 + (i // 9) * .04
        features.append({"type": "Feature", "properties": {"municipality_code": code, "municipality": name},
                         "geometry": {"type": "Polygon", "coordinates": [[[x, y], [x + .035, y], [x + .035, y + .035],
                                                                          [x, y + .035], [x, y]]]}})
    return {"type": "FeatureCollection", "features": features}


def _fake_draw(calls):
    def draw(geojson, title, data, source, output):
        calls.append({"title": title, "data": data, "output": output})
        output.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
    return draw


def _setup(tmp_path, **numeric_changes):
    fonti = tmp_path / "fonti"
    _numeric(fonti)
    _categorical(fonti)
    _ape(fonti)
    registry = _register(tmp_path / "registro.json", [
        _entry("impianti-termici", voci_approvate=["CIT01"], limiti_aperti=["Limite aperto sintetico."],
               **numeric_changes),
        _entry("urbanizzazione", atlante=False),
        _entry("ape-ab"),  # superseded below: the last entry counts
        _entry("ape-ab", "respinto", atlante=False),
    ])
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    return fonti, registry, atlas


def test_section_shows_only_approved_atlas_items_in_code_order(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    calls = []
    page_path = integ.build(atlas, fonti, decisions_path=registry, boundaries=_geometry(),
                            boundaries_label="confini sintetici di prova", comuni_href="../comuni.html",
                            draw=_fake_draw(calls))
    assert page_path == atlas / "integrativi.html"
    page = page_path.read_text(encoding="utf-8")
    # Only impianti-termici, only the admitted item CIT01.
    assert "Gruppi termici a gasolio o GPL" in page and "Gruppi termici a combustibili solidi" not in page
    assert "DEGURBA" not in page and "Classe A4–A1" not in page
    assert [c["title"] for c in calls] == ["Gruppi termici a gasolio o GPL"]
    # Table ordered by ISTAT code (values grow with the code, but the order must not depend on them).
    codes = re.findall(r'<td class="n">(\d{6})</td>', page)
    assert codes == sorted(TOWNS) and len(codes) == 27
    assert page.count('<span class="missing">dato mancante</span>') == 2
    for code in MISSING_CODES:
        row = re.search(rf'<td class="n">{code}</td>.*?</tr>', page).group(0)
        assert "dato mancante" in row and "0,0" not in row
    # Map values from the machine columns, missing Comuni left out (never zero).
    data = calls[0]["data"]
    assert data["kind"] == "numeric" and set(data["values"]) == set(TOWNS) - set(MISSING_CODES)
    assert data["values"]["001010"] == 25.0
    assert "Approvato da manutentore il 2026-12-07 · indicatore tecnico, non approvazione scientifica" in page
    assert integ.SECTION_NOTE in page and "BOZZA TECNICA" in page
    assert "Limite aperto sintetico." in page and "Nota sintetica CIT01." in page
    assert "Catasto sintetico" in page and "confini sintetici di prova" in page
    assert 'href="../comuni.html"' in page and 'src="integrativi/impianti-termici-CIT01.png"' in page
    assert "Impronta dei dati non ancora registrata" in page
    assert not re.search(r"\b(rank|ranking|classifica|punteggio)\b\s*[:=]", page)

    manifest = json.loads((atlas / "integrativi.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "technical_draft_do_not_publish" and manifest["scientific_approval"] is False
    assert manifest["publication_allowed"] is False and manifest["core_indicator_slots"] == 16
    [entry] = manifest["indicatori"]
    table = fonti / "impianti-termici-20261207-100000" / "impianti_termici_per_comune.csv"
    assert entry["indicatore"] == "impianti-termici" and entry["voci"] == ["CIT01"]
    assert entry["cartella"] == "impianti-termici-20261207-100000"
    assert entry["tabella_sha256"] == hashlib.sha256(table.read_bytes()).hexdigest()
    png = atlas / "integrativi" / "impianti-termici-CIT01.png"
    assert entry["mappe"]["CIT01"]["sha256"] == hashlib.sha256(png.read_bytes()).hexdigest()
    assert [d["indicatore"] for d in manifest["decisioni_applicate"]] == ["impianti-termici"]
    assert manifest["registro_sha256"] == hashlib.sha256(registry.read_bytes()).hexdigest()
    for text in (page, (atlas / "integrativi.json").read_text(encoding="utf-8")):
        assert str(tmp_path) not in text and not LOCAL.search(text)


def test_categorical_item_and_all_items_when_list_is_empty(tmp_path):
    fonti = tmp_path / "fonti"
    _categorical(fonti)
    _numeric(fonti)
    registry = _register(tmp_path / "r.json", [_entry("urbanizzazione"), _entry("impianti-termici")])
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    calls = []
    page = integ.build(atlas, fonti, decisions_path=registry, boundaries=_geometry(),
                       boundaries_label="confini", draw=_fake_draw(calls)).read_text(encoding="utf-8")
    assert "Gruppi termici a combustibili solidi" in page  # empty voci_approvate = all items
    by_title = {c["title"]: c["data"] for c in calls}
    degurba = by_title["Grado di urbanizzazione (DEGURBA)"]
    assert degurba["kind"] == "categorical"
    assert set(degurba["values"].values()) == {"Aree rurali (3)", "Piccole città e sobborghi (2)"}


def test_no_applicable_decision_writes_nothing_and_removes_old_section(tmp_path):
    fonti, _, atlas = _setup(tmp_path)
    registry = _register(tmp_path / "solo-respinti.json", [
        _entry("impianti-termici", "sospeso", atlante=False), _entry("urbanizzazione", atlante=False),
        _entry("ape-ab", "respinto", atlante=False)])
    assert integ.build(atlas, fonti, decisions_path=registry, boundaries=_geometry()) is None
    assert list(atlas.iterdir()) == []
    # An approved indicator without preview: nothing either.
    other = _register(tmp_path / "senza.json", [_entry("ondate-calore-freddo")])
    assert integ.build(atlas, fonti, decisions_path=other) is None
    assert integ.build(atlas, None, decisions_path=other) is None
    # A section written earlier is removed once nothing applies any more.
    _, good, _ = _setup(tmp_path / "b")
    assert integ.build(atlas, fonti, decisions_path=good, draw=_fake_draw([])) is not None
    assert integ.build(atlas, fonti, decisions_path=registry) is None
    assert list(atlas.iterdir()) == []


def test_without_geometries_the_page_has_tables_and_a_note(tmp_path):
    fonti, registry, atlas = _setup(tmp_path)
    page = integ.build(atlas, fonti, decisions_path=registry, boundaries=None).read_text(encoding="utf-8")
    assert "<img" not in page and "solo le tabelle" in page and "geometrie comunali assenti" in page
    assert not (atlas / "integrativi").exists()
    manifest = json.loads((atlas / "integrativi.json").read_text(encoding="utf-8"))
    assert manifest["confini"] is None and manifest["indicatori"][0]["mappe"] == {}


def test_changed_table_after_approval_is_flagged(tmp_path):
    fonti, registry, atlas = _setup(tmp_path, dati_verificati={
        "cartella": "impianti-termici-20261201-100000", "tabella_sha256": "0" * 64})
    page = integ.build(atlas, fonti, decisions_path=registry).read_text(encoding="utf-8")
    assert "diversa da quella esaminata" in page
    assert json.loads((atlas / "integrativi.json").read_text())["indicatori"][0]["dati_verificati_coincidono"] is False


def test_value_parsing_reads_display_values():
    assert integ.parse_number("12,5 %") == (12.5, "%")
    assert integ.parse_number("almeno 30,0 %") == (30.0, "%")
    assert integ.parse_number("1.234 giorni/anno") == (1234.0, "giorni/anno")
    assert integ.parse_number("2021-03-01") is None and integ.parse_number("Sì") is None
    rows = [{"codice_istat": "001001", "X_valore": "Sì"}, {"codice_istat": "001002", "X_valore": ""}]
    assert integ.item_values("X", rows) == {"kind": "categorical", "unit": "", "from": "valore mostrato",
                                            "values": {"001001": "Sì"}}


def test_real_renderers_draw_numeric_and_categorical_maps(tmp_path):
    fonti = tmp_path / "fonti"
    _numeric(fonti)
    _categorical(fonti)
    registry = _register(tmp_path / "r.json", [_entry("impianti-termici", voci_approvate=["CIT01"]),
                                               _entry("urbanizzazione")])
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    integ.build(atlas, fonti, decisions_path=registry, boundaries=_geometry(), boundaries_label="confini")
    for name in ("impianti-termici-CIT01.png", "urbanizzazione-degurba.png"):
        assert (atlas / "integrativi" / name).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_site_includes_section_with_banner_link(tmp_path, monkeypatch):
    from epah_diagnosis import pages_site_v0_5 as site
    from test_pages_site_v0_5 import _hub
    run = _hub(tmp_path)
    (run / "inputs").mkdir()
    (run / "inputs" / "municipality_profile.geojson").write_text(json.dumps(_geometry()), encoding="utf-8")
    fonti, registry, _ = _setup(tmp_path / "dati")
    monkeypatch.setattr(previews, "DECISIONS_PATH", registry)
    monkeypatch.setattr(integ, "render_map", _fake_draw([]))
    out_dir = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=fonti)
    page = (out_dir / "atlas" / "integrativi.html").read_text(encoding="utf-8")
    assert site.BANNER_ID in page and 'href="../atlas/integrativi.html">Indicatori da fonti aperte' in page
    assert "inputs/municipality_profile.geojson" in page and 'href="../comuni.html"' in page
    assert 'href="atlas/integrativi.html">Indicatori da fonti aperte' in (out_dir / "index.html").read_text()
    comuni = (out_dir / "comuni.html").read_text(encoding="utf-8")
    assert 'href="atlas/integrativi.html">Indicatori da fonti aperte' in comuni
    assert (out_dir / "atlas" / "integrativi" / "impianti-termici-CIT01.png").is_file()
    # Without approved previews the banner has no link to the section.
    other = site.prepare(run, tmp_path / "site2", repo_root=tmp_path, fonti_dir=None)
    assert not (other / "atlas" / "integrativi.html").exists()
    assert "Indicatori da fonti aperte" not in (other / "index.html").read_text()
