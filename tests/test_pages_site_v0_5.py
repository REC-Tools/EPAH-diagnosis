from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from epah_diagnosis import pages_site_v0_5 as site
from test_municipal_dashboard_v0_5 import _run, _snapshot


def _pdf(path, *lines):
    from reportlab.pdfgen.canvas import Canvas
    canvas = Canvas(str(path), pageCompression=1)
    for i, line in enumerate(lines):
        canvas.drawString(50, 700 - 20 * i, line)
    canvas.save()


def _hub(tmp_path):
    run = _run(tmp_path, "20261203-100000", "technical_review_incomplete")
    hub = run / "hub"
    root = str(tmp_path)
    (hub / "index.html").write_text("<html><body class=x><a href='atlas/index.html'>atlas</a></body></html>")
    (hub / "atlas" / "index.html").write_text("<html><body><p>atlante</p></body></html>")
    (hub / "atlas" / "atlas_manifest.json").write_text(json.dumps(
        {"input_location": root + "\\work\\dati-reali\\pilota", "posix": root + "/work/x.csv"}))
    return run


def test_prepare_copies_hub_adds_dashboard_banner_and_strips_paths(tmp_path):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert (out / "comuni.html").is_file() and (out / ".nojekyll").is_file()
    marker = json.loads((out / site.MARKER).read_text())
    assert marker["run"] == run.name and marker["scientific_approval"] is False
    home = (out / "index.html").read_text()
    assert home.index(site.BANNER_ID) > home.index("<body class=x>")
    assert 'href="atlas/index.html">27 Comuni' in home
    assert 'href="../comuni.html"' in (out / "atlas" / "index.html").read_text()
    manifest = (out / "atlas" / "atlas_manifest.json").read_text()
    assert str(tmp_path) not in manifest and "work" in manifest
    # A second run replaces the previous site without asking.
    site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert site._banner_count((out / "index.html").read_text()) == 1


def test_prepare_publishes_the_signals_csv_linked_from_the_page(tmp_path):
    run = _hub(tmp_path)
    snapshot = {**_snapshot(6), "synthetic_fixture": False}  # APE_A has a reading direction in the register, so the table exists
    snapshot["indicators"][0]["id"] = "APE_A"
    for town in snapshot["municipalities"]:
        town["values"] = {"APE_A": v for v in town["values"].values()}
    (run / "hub" / "atlas" / "atlas_data.json").write_text(json.dumps(snapshot), encoding="utf-8")
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    page = (out / "atlas" / "segnali.html").read_text(encoding="utf-8")
    assert 'href="segnali.csv"' in page
    # The print CSS names #epah-bozza: only the element itself counts as the bar.
    assert site._banner_count(page) == 1
    for html_page in out.rglob("*.html"):
        assert site._banner_count(html_page.read_text(encoding="utf-8")) == 1, html_page
    raw = (out / "atlas" / "segnali.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbfcodice_istat;")  # BOM kept by the path rewriting
    assert str(tmp_path) not in raw.decode("utf-8-sig")


def test_site_manifest_hashes_the_final_files_and_preserves_run_provenance(tmp_path):
    run = _hub(tmp_path)
    hub = run / "hub"
    home = hub / "index.html"
    home.write_text('<html><body><a href="manifest.json">Manifest SHA-256 del pacchetto</a>'
                    '</body></html>', encoding="utf-8")
    original_digest = hashlib.sha256(home.read_bytes()).hexdigest()
    original_receipt = json.dumps({"outputs_sha256": {"index.html": original_digest}})
    (hub / "manifest.json").write_text(original_receipt, encoding="utf-8")

    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)

    path = out / "site-manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["run"] == run.name
    expected = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in out.rglob("*") if p.is_file() and p != path}
    assert manifest["outputs_sha256"] == expected
    assert expected["index.html"] != original_digest
    assert "comuni.html" in expected
    assert 'href="site-manifest.json"' in (out / "index.html").read_text(encoding="utf-8")

    published_receipt = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert published_receipt["output_hash_scope"] == "local_run_before_site_preparation"
    assert published_receipt["outputs_sha256"]["index.html"] == original_digest
    assert (hub / "manifest.json").read_text(encoding="utf-8") == original_receipt


def test_hash_mismatch_leaves_prepared_site_intact(tmp_path, monkeypatch):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = (out / "index.html").read_bytes()
    check = site._check

    def alter_after_check(stage):
        check(stage)
        (stage / "index.html").write_text("modified after hashing", encoding="utf-8")

    monkeypatch.setattr(site, "_check", alter_after_check)
    with pytest.raises(ValueError, match="Hash dei file preparati"):
        site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert (out / "index.html").read_bytes() == before


@pytest.mark.parametrize("mention", [
    "<style>#epah-bozza { display: none }</style>",
    "<style>/* <div id='epah-bozza'> */</style>",
    "<script>const bar = '<div id=\"epah-bozza\"></div>';</script>",
    '<!-- <div id="epah-bozza"></div> -->',
])
def test_bar_is_added_when_the_id_is_only_mentioned(tmp_path, mention):
    page = tmp_path / "pagina.html"
    page.write_text(f"<html><head>{mention}</head><BODY class=x><p>x</p></BODY></html>", encoding="utf-8")
    assert site._banner_count(page.read_text(encoding="utf-8")) == 0
    site._add_banner(page, tmp_path)
    text = page.read_text(encoding="utf-8")
    assert site._banner_count(text) == 1
    assert '<BODY class=x><style>' in text
    assert f'</style><div id="{site.BANNER_ID}"' in text


@pytest.mark.parametrize("content", [
    '<html><body><div id="epah-bozza">barra</div></body></html>',
    "<html><body><DIV ID='epah-bozza'>barra</DIV></body></html>",
])
def test_existing_bar_is_not_duplicated(tmp_path, content):
    page = tmp_path / "pagina.html"
    page.write_text(content, encoding="utf-8")
    site._add_banner(page, tmp_path)
    assert page.read_text(encoding="utf-8") == content


def test_bar_is_prepended_to_a_page_without_body(tmp_path):
    page = tmp_path / "pagina.html"
    page.write_text("<p>solo testo</p>", encoding="utf-8")
    site._add_banner(page, tmp_path)
    text = page.read_text(encoding="utf-8")
    assert text.startswith("<style>") and f'</style><div id="{site.BANNER_ID}"' in text
    assert site._banner_count(text) == 1


@pytest.mark.parametrize("content", [
    "<html><head><style>#epah-bozza{}</style></head><body></body></html>",
    '<html><body><div id="epah-bozza"></div><div id="epah-bozza"></div></body></html>',
])
def test_check_requires_exactly_one_bar_on_every_page(tmp_path, content):
    (tmp_path / "atlas").mkdir()
    (tmp_path / "index.html").write_text(site.ROBOTS + '<div id="epah-bozza">BOZZA TECNICA</div>', encoding="utf-8")
    (tmp_path / "atlas" / "pagina.html").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="barra BOZZA TECNICA") as error:
        site._check(tmp_path)
    assert "atlas/pagina.html" in str(error.value)


@pytest.mark.parametrize("preview", [False, True])
def test_missing_bar_blocks_and_leaves_prepared_site_intact(tmp_path, monkeypatch, preview):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    monkeypatch.setattr(site, "_add_banner", lambda path, stage: None)
    with pytest.raises(ValueError, match="barra BOZZA TECNICA"):
        site.prepare(run, out, repo_root=tmp_path, fonti_dir=None, preview=preview)
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def _site_pages(tmp_path, *names):
    """Pages with every menu target present, each with the bar added."""
    (tmp_path / "atlas").mkdir(exist_ok=True)
    (tmp_path / "review").mkdir(exist_ok=True)
    for name in ("index.html", "atlas/index.html", "comuni.html", "atlas/decisioni.html",
                 "atlas/segnali.html", *names):
        (tmp_path / name).write_text("<html><body><p>x</p></body></html>", encoding="utf-8")
    for page in tmp_path.rglob("*.html"):
        site._add_banner(page, tmp_path)


def _bar(text: str) -> str:
    start = text.index(f'<div id="{site.BANNER_ID}"')
    return text[start:text.index("</div>", start) + len("</div>")]


def test_bar_links_are_in_a_labelled_nav_without_nested_divs(tmp_path):
    _site_pages(tmp_path)
    text = (tmp_path / "index.html").read_text(encoding="utf-8")
    bar = _bar(text)
    assert bar.count("<div") == 1  # _add_welcome looks for the first </div>
    assert site._banner_count(text) == 1
    nav = re.search(r'<nav aria-label="Pagine del sito">(.*?)</nav>', bar)
    assert nav and nav[1].count("<a ") == bar.count("<a ") == 5
    assert "style=" not in bar


@pytest.mark.parametrize("page, href", [
    ("index.html", "index.html"),
    ("atlas/index.html", "../atlas/index.html"),
    ("comuni.html", "comuni.html"),
    ("atlas/decisioni.html", "../atlas/decisioni.html"),
    ("atlas/segnali.html", "../atlas/segnali.html"),
    ("review/review.html", None),
])
def test_only_the_link_to_the_current_page_is_marked(tmp_path, page, href):
    _site_pages(tmp_path, "review/review.html")
    bar = _bar((tmp_path / page).read_text(encoding="utf-8"))
    marked = re.findall(r'<a href="([^"]+)" aria-current="page">', bar)
    assert marked == ([href] if href else [])
    assert bar.count("aria-current") == len(marked)


def test_bar_style_keeps_anchors_visible_and_every_page_in_the_phone_menu(tmp_path):
    _site_pages(tmp_path)
    text = (tmp_path / "index.html").read_text(encoding="utf-8")
    css = site.shell._BAR_CSS
    assert css in text
    wide, phone = css.split("@media (max-width:600px)")
    # One rule for every width, not lower than the bar measured at 390 px (88 px).
    assert int(re.search(r"html\{scroll-padding-top:(\d+)px\}", wide)[1]) >= 89
    assert "scroll-padding-top" not in phone
    # !important: the atlas has `:focus-visible{outline:...!important}`.
    assert "#epah-bozza a:focus-visible{outline:3px solid #F9AD32!important;" in wide
    menu = re.search(r"#epah-bozza nav\{([^}]*)\}", phone)[1]
    assert "nowrap" not in menu and "overflow" not in menu and "flex-wrap:wrap" in wide  # nothing cut off
    assert "#epah-bozza span{display:none}" in phone and "Segnali<span> per il questionario</span>" in text
    assert "position:sticky;top:0;z-index:9999" in wide
    # Segnali prints without links: no rule on the links may set `display`.
    assert not re.search(r"#epah-bozza a[^{]*\{[^}]*display", css)


_HIDDEN_FAKES = [
    '<template><div id="epah-bozza">BOZZA TECNICA</div></template>',
    '<div id="epah-bozza" hidden>BOZZA TECNICA</div>',
]
_EMPTY_FAKES = [
    '<div id="epah-bozza"></div>',
    '<div id="epah-bozza"><script>"BOZZA TECNICA"</script></div>',
    '<br id="epah-bozza"><p>BOZZA TECNICA</p>',
]


@pytest.mark.parametrize("fake", _HIDDEN_FAKES + _EMPTY_FAKES)
def test_check_rejects_a_fake_bar(tmp_path, fake):
    (tmp_path / "pagina.html").write_text(f"<html><body>{fake}</body></html>", encoding="utf-8")
    with pytest.raises(ValueError, match="barra BOZZA TECNICA"):
        site._check(tmp_path)


@pytest.mark.parametrize("fake", _HIDDEN_FAKES)
def test_prepare_adds_a_visible_bar_beside_a_hidden_one(tmp_path, fake):
    run = _hub(tmp_path)
    (run / "hub" / "nota.html").write_text(f"<html><body>{fake}</body></html>", encoding="utf-8")
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    page = (out / "nota.html").read_text(encoding="utf-8")
    assert '<body><style>' in page and page.count("<nav aria-label") == 1
    assert site._banner_count(page) == 1


@pytest.mark.parametrize("fake", _EMPTY_FAKES)
def test_prepare_blocks_on_a_bar_without_the_notice(tmp_path, fake):
    run = _hub(tmp_path)
    (run / "hub" / "nota.html").write_text(f"<html><body>{fake}</body></html>", encoding="utf-8")
    with pytest.raises(ValueError, match="barra BOZZA TECNICA"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert not (tmp_path / "site").exists()


def _welcome_block(home: str) -> str:
    start = home.index(f'id="{site.WELCOME_ID}"')
    return home[start:home.index("</section>", start)]


def test_home_welcome_is_bilingual_and_links_only_existing_pages(tmp_path):
    run = _hub(tmp_path)
    (run / "hub" / "index.html").write_text(
        "<html><body><a class=skip href='#c'>salta</a><header><h1>EPAH</h1></header>"
        "<main id=c><p>contenuti</p></main></body></html>")
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    home = (out / "index.html").read_text()
    # Bar still first, block at the top of <main>, before the existing content.
    assert home.index(site.BANNER_ID) < home.index("<main id=c>") < home.index(site.WELCOME_ID) \
        < home.index("<p>contenuti</p>")
    block = _welcome_block(home)
    assert block.index('lang="en"') < block.index('lang="it"')
    for text in ("Technical draft, not validated scientifically, do not use for decisions.",
                 "Bozza tecnica", "do not measure the energy poverty of households",
                 "non misurano la povertà energetica delle famiglie",
                 "EPAH Technical Assistance 26-IT-Unione-TA26, 27 municipalities of the Green Community Sinergie in Canavese",
                 "no composite score", "Unione Montana"):
        assert text in block
    assert "'" not in block.replace("&#x27;", "")  # apostrophes are escaped
    links = set(re.findall(r'href="([^"]+)"', block))
    assert links == {p for p in ("atlas/index.html", "comuni.html", "atlas/segnali.html",
                                 "atlas/decisioni.html") if (out / p).is_file()}
    assert {"atlas/index.html", "comuni.html"} <= links
    assert "atlas/integrativi.html" not in links  # open-data indicators are inside the atlas (v0.6)
    assert str(tmp_path) not in home and not site.LOCAL_PATH.search(home)
    assert "http" not in block and "<script" not in block and "<img" not in block
    # Idempotent: a second preparation keeps one bar and one block.
    site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    home = (out / "index.html").read_text()
    assert site._banner_count(home) == 1 and home.count(site.WELCOME_ID) == 1


def test_home_welcome_without_main_follows_bar_and_skips_missing_pages(tmp_path):
    run = _hub(tmp_path)
    pages = tmp_path / "pagine"
    (pages / "atlas").mkdir(parents=True)
    (pages / "atlas" / "decisioni.html").write_text("<html></html>")
    block = site._welcome(pages)
    assert re.findall(r'href="([^"]+)"', block) == ["atlas/decisioni.html"] * 2
    assert "Signals" not in block and "Atlas of the 27" not in block and "Open-data" not in block
    # The open-source indicators are in the atlas (v0.6): the old page is never a welcome point.
    (pages / "atlas" / "integrativi.html").write_text("<html></html>")
    block = site._welcome(pages)
    assert re.findall(r'href="([^"]+)"', block) == ["atlas/decisioni.html"] * 2
    assert block.count("<li") == 2  # one point per language

    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    home = (out / "index.html").read_text()
    bar_end = home.index("</div>", home.index(site.BANNER_ID)) + len("</div>")
    assert home[bar_end:].startswith(f'<section id="{site.WELCOME_ID}"')


def test_prepare_refuses_foreign_folder_reserved_data_and_leftover_paths(tmp_path):
    run = _hub(tmp_path)
    foreign = tmp_path / "altro"
    foreign.mkdir()
    with pytest.raises(FileExistsError):
        site.prepare(run, foreign, repo_root=tmp_path, fonti_dir=None)

    (run / "hub" / "riservato").mkdir()
    (run / "hub" / "riservato" / "q.csv").write_text("x")
    with pytest.raises(ValueError, match="riservata"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    (run / "hub" / "riservato" / "q.csv").unlink()
    (run / "hub" / "riservato").rmdir()

    (run / "hub" / "note.txt").write_text("C:\\Users\\qualcuno\\Desktop\\dati.csv")
    with pytest.raises(ValueError, match="Percorso locale"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize("title", [
    b"/Title (C:\\\\Users\\\\qualcuno\\\\Desktop\\\\sintesi.pdf)",
    b"/Author (/home/qualcuno/epah/)",
    b"/Title (\xfe\xff" + "C:\\Users\\qualcuno\\x".encode("utf-16-be") + b")",
])
def test_prepare_blocks_local_path_in_pdf(tmp_path, title):
    run = _hub(tmp_path)
    (run / "hub" / "sintesi.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << " + title + b" >> endobj\n%%EOF\n")
    with pytest.raises(ValueError, match="sintesi.pdf"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert not (tmp_path / "site").exists()


def test_prepare_accepts_pdf_without_paths_and_strips_js_css(tmp_path):
    run = _hub(tmp_path)
    _pdf(run / "hub" / "sintesi.pdf", "EPAH v0.4")
    (run / "hub" / "atlas" / "app.js").write_text(f"const fonte = {json.dumps(str(tmp_path) + '/work/x.csv')};")
    (run / "hub" / "stile.css").write_text(f"/* {tmp_path}/work/stile.css */ body {{}}")
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert (out / "sintesi.pdf").is_file()
    for name in ("atlas/app.js", "stile.css"):
        assert str(tmp_path) not in (out / name).read_text()


def test_failed_publication_keeps_previous_site(tmp_path, monkeypatch):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = (out / site.MARKER).read_text()

    def locked(stage, destination):  # e.g. antivirus holding a file on Windows
        raise PermissionError("[WinError 5] Accesso negato")

    monkeypatch.setattr(site, "publish_directory", locked)
    with pytest.raises(PermissionError):
        site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert (out / site.MARKER).read_text() == before
    assert (out / "comuni.html").is_file()
    assert not site._backup_path(out).exists()


def test_successful_publication_removes_backup(tmp_path):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    (out / "vecchio.html").write_text("<html><body>vecchio</body></html>")
    site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert not (out / "vecchio.html").exists()
    assert not site._backup_path(out).exists()
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith(".")) == []


def test_leftover_backup_blocks_without_touching_site(tmp_path):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = (out / site.MARKER).read_text()
    site._backup_path(out).mkdir()
    with pytest.raises(FileExistsError, match="preparazione interrotta"):
        site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert (out / site.MARKER).read_text() == before


def test_cli_prints_git_commands_one_per_line(tmp_path, monkeypatch, capsys):
    import epah_diagnosis.review_workflow_v0_4 as review
    run = _hub(tmp_path)
    monkeypatch.setattr(review, "ROOT", tmp_path)
    assert site.main(["prepara", "--run-dir", str(run), "--senza-anteprime"]) == 0
    printed = capsys.readouterr().out
    assert "&&" not in printed
    lines = [line.strip() for line in printed.splitlines()]
    assert {"git add site", 'git commit -m "sito: aggiorna"', "git push"} <= set(lines)


def test_cli_other_out_dir_does_not_suggest_publishing_site(tmp_path, monkeypatch, capsys):
    # Regressione: con --out-dir diverso da site/ il comando suggeriva comunque
    # "git add site", che pubblicherebbe la vecchia site/ e non la cartella appena preparata.
    import epah_diagnosis.review_workflow_v0_4 as review
    run = _hub(tmp_path)
    monkeypatch.setattr(review, "ROOT", tmp_path)
    other = tmp_path / "work" / "prova-sito"
    assert site.main(["prepara", "--run-dir", str(run), "--senza-anteprime",
                      "--out-dir", str(other)]) == 0
    printed = capsys.readouterr().out
    assert f"Sito pronto in {other}" in printed
    assert "git add" not in printed and "git push" not in printed
    assert "non è site/" in printed
    assert not (tmp_path / "site").exists()


def test_preview_checks_without_touching_site(tmp_path):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    (run / "hub" / "sheets").mkdir()
    _pdf(run / "hub" / "sheets" / "001003.pdf")
    summary = site.prepare(run, out, repo_root=tmp_path, fonti_dir=None, preview=True)
    assert summary["run"] == run.name and summary["run_status"] == "technical_review_incomplete"
    assert summary["pdf"] == 1 and summary["html"] >= 3
    assert summary["folders"]["sheets/"] >= 1 and "atlas/" in summary["folders"]
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_preview_still_blocks_and_ignores_missing_site(tmp_path):
    run = _hub(tmp_path)
    (run / "hub" / "note.txt").write_text("C:\\Users\\qualcuno\\Desktop\\dati.csv")
    with pytest.raises(ValueError, match="Percorso locale"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None, preview=True)
    assert not (tmp_path / "site").exists()


def test_cli_solo_controllo_prints_summary(tmp_path, monkeypatch, capsys):
    import epah_diagnosis.review_workflow_v0_4 as review
    run = _hub(tmp_path)
    monkeypatch.setattr(review, "ROOT", tmp_path)
    args = ["prepara", "--run-dir", str(run), "--senza-anteprime", "--solo-controllo"]
    assert site.main(args) == 0
    printed = capsys.readouterr().out
    assert "SOLO CONTROLLO" in printed and run.name in printed and "git add" not in printed
    assert not (tmp_path / "site").exists()


def test_cli_reports_blocked_without_runs(tmp_path, monkeypatch, capsys):
    from epah_diagnosis import workflow_cli as cli
    import epah_diagnosis.review_workflow_v0_4 as review
    monkeypatch.setattr(review, "ROOT", tmp_path)
    assert cli.main(["sito", "prepara"]) == 2
    assert "BLOCKED" in capsys.readouterr().err


@pytest.mark.parametrize("content", ['{"status": "failed"}', '{"status": "running"}', "[]"])
@pytest.mark.parametrize("preview", [False, True])
def test_a_run_that_did_not_succeed_never_reaches_the_site(tmp_path, content, preview):
    run = _hub(tmp_path)
    (run / "run.json").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="non è riuscita"):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None, preview=preview)
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize("name", ["atlas_data.json", "atlas_manifest.json"])
def test_test_data_never_reach_the_site(tmp_path, monkeypatch, capsys, name):
    import epah_diagnosis.review_workflow_v0_4 as review
    run = _hub(tmp_path)
    monkeypatch.setattr(review, "ROOT", tmp_path)
    path = run / "hub" / "atlas" / name
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "synthetic_fixture": True}),
                    encoding="utf-8")
    assert site.main(["prepara", "--run-dir", str(run), "--senza-anteprime"]) == 2
    assert "dati di prova" in capsys.readouterr().err
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize("name, content, kind", [
    ("nota.html", "<html><body>RSSMRA80A01H501U</body></html>", "codice fiscale"),
    ("nota.txt", "scrivere a mario.rossi@posta.it", "e-mail"),
    ("dati.csv", "response_id;municipality_istat\na1;001003\n", "questionario"),
    ("conteggi.json", '{"nature": "descriptive_counts_not_prevalence_estimates"}', "questionario"),
    ("export.xlsx", "PK", "Tipo di file non previsto"),
])
def test_prepare_refuses_private_content_and_keeps_the_old_site(tmp_path, name, content, kind):
    run = _hub(tmp_path)
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    before = (out / site.SITE_MANIFEST).read_bytes()
    (run / "hub" / name).write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=kind) as error:
        site.prepare(run, out, repo_root=tmp_path, fonti_dir=None)
    assert name in str(error.value)
    assert "RSSMRA" not in str(error.value) and "mario" not in str(error.value)
    assert (out / site.SITE_MANIFEST).read_bytes() == before


@pytest.mark.parametrize("line, kind", [("CF RSSMRA80A01H501U", "codice fiscale"),
                                         ("/home/qualcuno/dati.csv", "percorso locale")])
def test_prepare_reads_compressed_pdf_text(tmp_path, line, kind):
    run = _hub(tmp_path)
    _pdf(run / "hub" / "sintesi.pdf", line)
    assert line.encode() not in (run / "hub" / "sintesi.pdf").read_bytes()
    with pytest.raises(ValueError, match=kind):
        site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)


def test_every_page_has_one_policy_before_any_script(tmp_path):
    run = _hub(tmp_path)
    (run / "hub" / "con_head.html").write_text(
        "<!doctype html><html lang=it><head><script>1</script></head><body><header>x</header></body></html>")
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert text.count('http-equiv="Content-Security-Policy"') == 1, page
        assert "<script" not in text[:text.index("Content-Security-Policy")]


def test_every_page_is_hidden_from_search_and_has_icon_and_description(tmp_path):
    run = _hub(tmp_path)
    (run / "hub" / "senza_titolo.html").write_text("<p>x</p>")
    (run / "hub" / "titolo.html").write_text('<html><head><meta charset="utf-8"><title>A "B" &amp; C</title></head><body>x</body></html>')
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    pages = list(out.rglob("*.html"))
    assert len(pages) > 3
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert len(re.findall(r'<meta name="robots" content="noindex,nofollow"', text)) == 1, page
        assert text.count('<meta name="description"') == 1 and text.count('<link rel="icon"') == 1, page
        assert text.index('rel="icon"') < text.index(f'id="{site.BANNER_ID}"'), page
    assert 'content="A &quot;B&quot; &amp; C. Bozza' in (out / "titolo.html").read_text(encoding="utf-8")


def test_a_page_open_to_search_engines_blocks_the_site(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "ROBOTS", "")
    with pytest.raises(ValueError, match="motori di ricerca"):
        site.prepare(_hub(tmp_path), tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    assert not (tmp_path / "site").exists()


def test_bar_and_policy_follow_the_doctype_in_a_page_without_body(tmp_path):
    run = _hub(tmp_path)
    (run / "hub" / "registro.html").write_text(
        '<!doctype html><html lang="it"><meta charset="utf-8"><title>R</title><style>p{color:red}</style><h1>R</h1>')
    out = site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)
    text = (out / "registro.html").read_text(encoding="utf-8")
    assert text.startswith('<!doctype html><html lang="it"><meta http-equiv="Content-Security-Policy"')
    assert text.index("</title>") < text.index(f'id="{site.BANNER_ID}"') < text.index("<h1>")


def test_bar_prints_the_notice_without_the_menu():
    from epah_diagnosis import pages_site_v0_5 as pages
    printed = pages.shell._BAR_CSS[pages.shell._BAR_CSS.index("@media print"):]
    assert "position:static" in printed and f"#{pages.BANNER_ID} nav{{display:none}}" in printed
    assert f"#{pages.BANNER_ID}{{display:none" not in printed


def test_every_page_has_the_same_bar_typefaces_and_footer(tmp_path):
    _site_pages(tmp_path, "review/review.html")
    for page in tmp_path.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert text.count(f'<footer id="{site.shell.FOOT_ID}">') == 1 and text.endswith("</footer></body></html>")
        assert text.count("@font-face") == 2 and "body>header{background:#083B4C" in text
    # The shell is for the screen: paper keeps the notice and the page's own look.
    assert site.shell._PAGE_CSS.startswith("@media screen{") and site.shell._PAGE_CSS.endswith("}}}")
    assert f"@media print{{#{site.shell.FOOT_ID}{{display:none}}}}" in site.shell._FOOT_CSS


def test_pages_with_their_own_policy_let_the_embedded_typefaces_load():
    from epah_diagnosis import municipal_dashboard_v0_5, pannello_decisioni_v0_5, segnali_questionario_v0_5
    for module in (municipal_dashboard_v0_5, pannello_decisioni_v0_5, segnali_questionario_v0_5):
        policy = re.search(r'Content-Security-Policy" content="([^"]+)"', Path(module.__file__).read_text("utf-8"))[1]
        assert "font-src data:" in policy and "http" not in policy
