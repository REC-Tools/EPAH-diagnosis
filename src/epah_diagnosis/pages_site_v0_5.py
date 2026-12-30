"""Prepare the GitHub Pages site from the latest successful local run.

`epah sito prepara` copies the run's integrated outputs (hub: atlas of the 27
municipalities, sheets, review, PDF) and a fresh "Dashboard per Comune" into
`site/`. The maintainer decided on 2026-12-03 to publish the technical drafts:
every page keeps a visible "bozza tecnica" bar, local paths are stripped, and
nothing from the reserved folder (`riservato/`) can enter the site. For the same
reason every page asks search engines not to list it (maintainer, 2026-12-29).
The home page is the map of the 27 Comuni (site_home_v0_7); the home of the run
becomes `documenti.html` and opens with a short bilingual block (English, then
Italian) for the EPAH reviewers, linking only to the pages that exist in the site.
The `.github/workflows/pages.yml` workflow deploys `site/` after a push to main.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

from .directory_publication import _rename_with_retry, publish_directory
from .local_runs_v0_5 import SUCCESS, is_synthetic, read_receipt
from .provenance import sha256_file
from .public_content import in_reserved_folder, pdf_text, questionnaire_problems, text_problems

MARKER = ".epah-site.json"
SITE_MANIFEST = "site-manifest.json"
RUN_MANIFESTS = ("manifest.json", "atlas/atlas_manifest.json", "review/manifest.json",
                 "review/observations_manifest.json", "sheets/manifest.json")
BACKUP_SUFFIX = ".precedente"
# One command per line: Windows PowerShell 5.1 does not accept `&&`, and with `;` the
# next command runs even when the previous one fails. Shared with `epah aggiorna`.
PUBLISH_HINT = """Per pubblicare il sito, un comando alla volta:
  git add site
  git commit -m "sito: aggiorna"
  git push"""
TEXT_SUFFIXES = {".html", ".json", ".txt", ".csv", ".md", ".svg", ".geojson", ".js", ".css", ".xml"}
# Files that cannot be rewritten safely: a leftover local path blocks the site.
BINARY_SCAN_SUFFIXES = {".pdf"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".ico"}
# Without a suffix or unknown to `Path.suffix`: written by this module.
SERVICE_FILES = {".nojekyll"}
# Pages without a policy of their own: only files of the site and inline code run,
# and nothing can be loaded from or sent to another address.
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
# Absolute paths that would reveal the maintainer's PC (raw or JSON-escaped).
LOCAL_PATH = re.compile(r"[A-Za-z]:(?:\\\\|\\|/)(?:Users|Documents and Settings)\b|/(?:home|Users)/[^/\s\"']+/")
BANNER_ID = "epah-bozza"


# A <style> instead of style="" attributes, so that phones can get their own rules.
# The id selectors beat the global styles of the host pages. The links must never
# get `display` here: the print CSS of the Signals page hides them
# with `#epah-bozza a{display:none}`, which comes earlier in that page.
# scroll-padding-top keeps the target of an in-page link below the sticky bar.
_BANNER_STYLE = (
    "<style>"
    "html{scroll-padding-top:78px}"
    f"#{BANNER_ID}{{position:sticky;top:0;z-index:9999;box-sizing:border-box;margin:0;padding:8px 14px;"
    "background:#F9AD32;color:#242438;border-bottom:2px solid #083B4C;font:14px/1.4 system-ui,sans-serif;"
    "text-align:left;display:flex;flex-wrap:wrap;gap:4px 16px}"
    f"#{BANNER_ID} strong{{display:block;margin:0;padding:0;font:inherit;font-weight:700;color:inherit}}"
    f"#{BANNER_ID} nav{{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0;padding:0}}"
    f"#{BANNER_ID} a{{color:#0D47A1;font-weight:600}}"
    f'#{BANNER_ID} a[aria-current="page"]{{font-weight:800;text-decoration:underline;text-decoration-thickness:3px}}'
    # The host pages' amber or ochre focus outlines hardly show on the amber bar,
    # and the atlas sets its own with !important. Offset 0: the phone menu clips.
    f"#{BANNER_ID} a:focus-visible{{outline:2px solid #083B4C!important;outline-offset:0!important}}"
    "@media (max-width:600px){"
    f"#{BANNER_ID}{{padding:5px 10px;font-size:12px;gap:2px}}"
    # All the pages must be visible: the longest label is shortened and the menu may wrap.
    f"#{BANNER_ID} nav{{width:100%;min-width:0;gap:0 14px}}"
    f"#{BANNER_ID} a{{white-space:nowrap;padding:5px 0}}#{BANNER_ID} nav span{{display:none}}"
    "}"
    # On paper the bar stays (the notice must be visible) but the menu is useless.
    f"@media print{{#{BANNER_ID}{{position:static;margin-bottom:8px;-webkit-print-color-adjust:exact;"
    f"print-color-adjust:exact}}#{BANNER_ID} nav{{display:none}}}}"
    "</style>"
)


def _banner(prefix: str, decisioni: bool = False, segnali: bool = False, current: str = "") -> str:
    """The bar and its style; `current` is the page path relative to the site."""
    # The open-source indicators are inside the atlas (v0.6): no separate link for
    # atlas/integrativi.html, which stays only as a pointer for old links.
    pages = [("index.html", "Home"), ("atlas/index.html", "27 Comuni"), ("comuni.html", "Singolo Comune")]
    if decisioni:
        pages.append(("atlas/decisioni.html", "Decisioni"))
    if segnali:
        pages.append(("atlas/segnali.html", "Segnali<span> per il questionario</span>"))
    mark = ' aria-current="page"'  # outside the f-string: Python 3.11
    links = "".join(
        f'<a href="{prefix}{page}"{mark if page == current else ""}>{label}</a>'
        for page, label in pages)
    # No nested <div>: _add_welcome takes the first </div> as the end of the bar.
    return (
        f'{_BANNER_STYLE}<div id="{BANNER_ID}">'
        "<strong>BOZZA TECNICA · dati non validati scientificamente, non usare per decisioni</strong>"
        f'<nav aria-label="Pagine del sito">{links}</nav></div>'
    )


class _BannerCounter(HTMLParser):
    """Find the elements with the bar id that can be shown, and the text inside them.

    Comments, <style>, <script> and <template> content and elements with `hidden`
    do not count. Text is read only from a <div>, the element the bar is made of.
    """

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.text = ""
        self._depth = 0  # open <div>s of the bar, itself included
        self._skip: str | None = None  # <script> or <style> being read
        self._templates = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "template":
            self._templates += 1
        elif tag in ("script", "style"):
            self._skip = tag
        elif self._depth and tag == "div":
            self._depth += 1
        elif not self._templates and ("id", BANNER_ID) in attrs and "hidden" not in dict(attrs):
            self.count += 1
            self._depth = int(tag == "div")

    def handle_endtag(self, tag: str) -> None:
        if tag == "template":
            self._templates = max(self._templates - 1, 0)
        elif tag == self._skip:
            self._skip = None
        elif self._depth and tag == "div":
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._depth and not self._skip and not self._templates:
            self.text += data


def _find_banner(text: str) -> _BannerCounter:
    counter = _BannerCounter()
    counter.feed(text)
    counter.close()
    return counter


def _banner_count(text: str) -> int:
    return _find_banner(text).count


_HEAD_ELEMENTS = re.compile(
    r"(?:\s*(?:<!doctype[^>]*>|</?(?:html|head|meta|link)(?:\s[^>]*)?>"
    r"|<title>.*?</title>|<(style|script)\b[^>]*>.*?</\1>))*", re.IGNORECASE | re.DOTALL)


def _add_banner(path: Path, site: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if _banner_count(text) > 0:
        return
    relative = path.relative_to(site)
    banner = _banner("../" * (len(relative.parts) - 1), (site / "atlas" / "decisioni.html").is_file(),
                     (site / "atlas" / "segnali.html").is_file(), relative.as_posix())
    # Without <body> (allowed in HTML) the bar goes after the head elements: before
    # the doctype it would switch the browser to its legacy layout.
    match = re.search(r"<body[^>]*>", text, re.IGNORECASE) or _HEAD_ELEMENTS.match(text)
    text = text[:match.end()] + banner + text[match.end():]
    path.write_text(text, encoding="utf-8", newline="\n")


def _add_policy(path: Path) -> None:
    """Add the content security policy to a page that does not declare one."""
    text = path.read_text(encoding="utf-8")
    if re.search(r"<meta[^>]+Content-Security-Policy", text, re.IGNORECASE):
        return
    match = (re.search(r"<head(?:\s[^>]*)?>", text, re.IGNORECASE)
             or re.search(r"<html(?:\s[^>]*)?>", text, re.IGNORECASE))
    at = match.end() if match else 0
    meta = f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
    path.write_text(text[:at] + meta + text[at:], encoding="utf-8", newline="\n")


ROBOTS = '<meta name="robots" content="noindex,nofollow">'
# A house with a lit window, in the site colours. Inline: every policy allows `img-src data:`.
_ICON = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='6' fill='#083B4C'/>"
         "<path d='M16 5 27 15h-3v11H8V15H5z' fill='#fff'/><rect x='13' y='16' width='6' height='6' fill='#F9AD32'/></svg>")
ICON = f'<link rel="icon" href="data:image/svg+xml,{quote(_ICON, safe="/:= ")}">'
_DESCRIPTIONS = {
    "index.html": "Mappa e indicatori dei 27 Comuni di Sinergie in Canavese",
    "atlas/index.html": "Mappa, grafico e tabella di ogni indicatore per i 27 Comuni, con fonte e anno",
    "comuni.html": "Gli indicatori di un Comune alla volta, con fonte e anno",
    "atlas/decisioni.html": "Stato delle decisioni tecniche sugli indicatori",
    "atlas/segnali.html": "Gli indicatori dei 27 Comuni affiancati, senza punteggio né graduatoria",
    "sheets/index.html": "Una scheda PDF per ciascuno dei 27 Comuni",
    "documenti.html": "Documenti, dati e registri del pacchetto EPAH Diagnosis",
}


def _add_metadata(path: Path, site: Path) -> None:
    """Description, icon and the request to search engines not to list the page."""
    text = path.read_text(encoding="utf-8")
    title = re.search(r"<title>(.*?)</title>", text, re.IGNORECASE | re.DOTALL)
    # After the title: before it they could push the charset past the first 1024 bytes.
    at = title.end() if title else _HEAD_ELEMENTS.match(text).end()
    about = _DESCRIPTIONS.get(path.relative_to(site).as_posix()) or (
        html.unescape(title[1]).strip() if title else "EPAH Diagnosis")
    parts = []
    if not re.search(r"<meta[^>]+name=[\"']?description", text, re.IGNORECASE):
        parts.append(f'<meta name="description" content="{html.escape(about)}. '
                     'Bozza tecnica, dati non validati scientificamente.">')
    if not _hidden_from_search(text):
        parts.append(ROBOTS)
    if not re.search(r"<link[^>]+rel=[\"']?icon", text, re.IGNORECASE):
        parts.append(ICON)
    path.write_text(text[:at] + "".join(parts) + text[at:], encoding="utf-8", newline="\n")


def _hidden_from_search(text: str) -> bool:
    return bool(re.search(r"<meta[^>]+name=[\"']?robots[^>]+noindex", text, re.IGNORECASE))


WELCOME_ID = "epah-benvenuto"
# Welcome for the EPAH reviewers (English first, then Italian). Each point
# lists pages as (page, {"en": (label, text), "it": (label, text)}); a page is
# linked only if it exists, a point is shown only if at least one of its pages does.
_WELCOME_POINTS = (
    (("atlas/index.html", {
        "en": ("Atlas of the 27 municipalities",
               "maps, indicators and charts for the whole territory, including the approved open-data "
               "indicators, with source and period of each series."),
        "it": ("Atlante dei 27 Comuni",
               "mappe, indicatori e grafici per tutto il territorio, compresi gli indicatori da fonti aperte "
               "approvati, con fonte e periodo di ogni serie.")}),),
    (("comuni.html", {
        "en": ("Dashboard by municipality", "the indicators of one municipality at a time."),
        "it": ("Dashboard per Comune", "gli indicatori di un Comune alla volta.")}),),
    (("atlas/segnali.html", {
        "en": ("Signals for choosing the survey municipalities",
               "all the approved atlas indicators side by side, with no composite "
               "score and no ranking. The choice of municipalities rests with the Unione Montana."),
        "it": ("Segnali per scegliere i Comuni del questionario",
               "tutti gli indicatori approvati dell'atlante affiancati, senza punteggio "
               "composito né graduatoria. La scelta dei Comuni spetta all'Unione Montana.")}),),
    (("atlas/decisioni.html", {
         "en": ("Decisions", "status of the technical decisions on the indicators, not a scientific approval"),
         "it": ("Decisioni", "stato delle decisioni tecniche sugli indicatori, non un'approvazione scientifica")}),),
)


def _welcome(site: Path) -> str:
    """Short bilingual block for the package page, linking only to pages that exist."""
    esc = html.escape
    items: dict[str, list[str]] = {"en": [], "it": []}
    for point in _WELCOME_POINTS:
        present = [(page, texts) for page, texts in point if (site / page).is_file()]
        if not present:
            continue
        for lang in items:
            parts = [f'<a style="color:#0D47A1;font-weight:600" href="{esc(page)}">{esc(texts[lang][0])}</a>: '
                     f'{esc(texts[lang][1])}' for page, texts in present]
            body = "; ".join(parts)
            items[lang].append(f'<li style="margin:0 0 6px">{body}{"" if body.endswith(".") else "."}</li>')

    def column(lang: str, title: str, lead: str, draft: str, scope: str) -> str:
        return (
            f'<div lang="{lang}" style="flex:1 1 300px;min-width:0">'
            f'<h2 style="font-size:1.15rem;margin:0 0 6px;color:#083B4C">{esc(title)}</h2>'
            f'<p style="margin:0 0 8px">{esc(lead)}</p>'
            f'<p style="margin:0 0 8px;background:#FFF6E5;border-left:6px solid #F9AD32;padding:6px 10px">'
            f'<strong>{esc(draft)}</strong> {esc(scope)}</p>'
            f'<ul style="margin:0;padding-left:20px">{"".join(items[lang])}</ul></div>')

    return (
        f'<section id="{WELCOME_ID}" aria-label="About this site / Informazioni sul sito" '
        'style="background:#fff;border:1px solid #D1D9F1;border-left:6px solid #083B4C;border-radius:10px;'
        'padding:16px 18px;margin:0 0 20px;display:flex;flex-wrap:wrap;gap:12px 28px;'
        'overflow-wrap:anywhere;line-height:1.5">'
        + column("en", "About this site",
                 "EPAH Technical Assistance 26-IT-Unione-TA26, 27 municipalities of the Green Community Sinergie in Canavese.",
                 "Technical draft, not validated scientifically, do not use for decisions.",
                 "The indicators describe the territory; they do not measure the energy poverty of households.")
        + column("it", "Cosa trovate in questo sito",
                 "Assistenza tecnica EPAH 26-IT-Unione-TA26, 27 Comuni della Green Community Sinergie in Canavese.",
                 "Bozza tecnica, dati non validati scientificamente, non usare per decisioni.",
                 "Gli indicatori descrivono il territorio, non misurano la povertà energetica delle famiglie.")
        + "</section>")


def _add_welcome(home: Path, site: Path) -> None:
    """Put the welcome block at the top of the page content (start of <main>, else after the bar)."""
    text = home.read_text(encoding="utf-8")
    if WELCOME_ID in text:
        return
    block = _welcome(site)
    match = re.search(r"<main[^>]*>", text, re.IGNORECASE)
    if match:
        at = match.end()
    else:  # the bar is one <div> without nested divs, added just after <body>
        bar = text.find(f'id="{BANNER_ID}"')
        at = text.find("</div>", bar) + len("</div>") if bar >= 0 else 0
    home.write_text(text[:at] + block + text[at:], encoding="utf-8", newline="\n")


def _set_home(site: Path) -> Path:
    """Write the map home and return the page with the inventory of the run."""
    from .site_home_v0_7 import PACKAGE_PAGE, render

    home, package_page = site / "index.html", site / PACKAGE_PAGE
    page = render(site)
    if page is None:
        return home
    if package_page.exists():
        raise ValueError(f"La run contiene già {PACKAGE_PAGE}; sito non preparato")
    home.rename(package_page)
    home.write_text(page, encoding="utf-8", newline="\n")
    return package_page


def _label_run_manifests(site: Path, package_page: Path) -> None:
    for relative_path in RUN_MANIFESTS:
        path = site / relative_path
        if path.is_file():
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["output_hash_scope"] = "local_run_before_site_preparation"
            path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8", newline="\n")

    text = package_page.read_text(encoding="utf-8").replace(
        '<a href="manifest.json">Manifest SHA-256 del pacchetto</a>',
        f'<a href="{SITE_MANIFEST}">Manifest SHA-256 del sito</a> · '
        '<a href="manifest.json">Manifest della run locale</a>',
    )
    package_page.write_text(text, encoding="utf-8", newline="\n")


def _site_hashes(site: Path) -> dict[str, str]:
    return {path.relative_to(site).as_posix(): sha256_file(path)
            for path in sorted(site.rglob("*")) if path.is_file() and path != site / SITE_MANIFEST}


def _strip_local_paths(path: Path, roots: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    for root in roots:
        for form in (root, json.dumps(root)[1:-1]):
            for sep in ("\\\\", "\\", "/"):
                text = text.replace(form + sep, "")
            text = text.replace(form, ".")
    path.write_text(text, encoding="utf-8", newline="\n")


def _check(site: Path) -> None:
    for path in site.rglob("*"):
        name = path.relative_to(site).as_posix()
        if in_reserved_folder(name):
            raise ValueError(f"File della cartella riservata nel sito: {name}")
        if path.is_file():
            _check_private_content(path, name)
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            if LOCAL_PATH.search(path.read_text(encoding="utf-8", errors="replace")):
                raise ValueError(f"Percorso locale rimasto in {path.relative_to(site)}; sito non preparato")
        if path.is_file() and path.suffix.lower() == ".html":
            page = path.read_text(encoding="utf-8", errors="replace")
            bar = _find_banner(page)
            if bar.count != 1:
                raise ValueError(
                    f"La pagina {path.relative_to(site).as_posix()} deve avere una sola barra BOZZA TECNICA "
                    f"(trovate: {bar.count}); sito non preparato")
            if "BOZZA TECNICA" not in bar.text:
                raise ValueError(
                    f"La barra BOZZA TECNICA della pagina {path.relative_to(site).as_posix()} "
                    "non contiene l'avviso; sito non preparato")
            if not _hidden_from_search(page):
                raise ValueError(f"La pagina {name} non chiede ai motori di ricerca di ignorarla; sito non preparato")
        if path.is_file() and path.suffix.lower() in BINARY_SCAN_SUFFIXES and _binary_has_local_path(path):
            raise ValueError(
                f"Percorso locale nel file {path.relative_to(site)} (per esempio nei metadati del PDF); "
                "rigenerare il file senza il percorso del PC prima di preparare il sito")


def _check_private_content(path: Path, name: str) -> None:
    """Refuse unexpected file types, keys, personal data and questionnaire files."""
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES or path.name in SERVICE_FILES:
        return
    if suffix in TEXT_SUFFIXES:
        text = path.read_text(encoding="utf-8", errors="replace")
        problems = text_problems(text) + questionnaire_problems(name, text)
    elif suffix in BINARY_SCAN_SUFFIXES:
        try:
            text = pdf_text(path)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}; rigenerare il file. Sito non preparato") from exc
        problems = text_problems(text) + (["percorso locale"] if LOCAL_PATH.search(text) else [])
    else:
        raise ValueError(f"Tipo di file non previsto nel sito: {name}; sito non preparato")
    if problems:
        raise ValueError(f"Contenuto da non pubblicare in {name}: {', '.join(problems)}; sito non preparato")


def _binary_has_local_path(path: Path) -> bool:
    """Look for a PC path in a file that is not rewritten (PDF metadata, plain text streams).

    Compressed PDF text is read by `_check_private_content`; NUL bytes are dropped so UTF-16
    metadata strings are read as well.
    """
    raw = path.read_bytes()
    return any(LOCAL_PATH.search(form.decode("latin-1")) for form in (raw, raw.replace(b"\x00", b"")))


def _refuse_unusable(run_dir: Path) -> dict:
    """Receipt of the run; only successful runs on real data can reach the public site."""
    receipt = read_receipt(run_dir)
    if receipt.get("status") not in SUCCESS:
        raise ValueError(f"La run {run_dir.name} non è riuscita (stato: {receipt.get('status') or 'illeggibile'}): "
                         "il sito pubblica solo run riuscite. Vedere 'epah runs elenco'")
    if is_synthetic(run_dir):
        raise ValueError(f"La run {run_dir.name} contiene dati di prova: non può andare nel sito")
    return receipt


def prepare(run_dir: Path, site_dir: Path, *, repo_root: Path, fonti_dir: Path | None,
            preview: bool = False) -> Path | dict:
    """Build the site in a staging folder, check it and publish it as `site_dir`.

    With ``preview=True`` the same build and checks run, `site_dir` is left
    untouched and a summary of what would be published is returned instead.
    """
    from .municipal_dashboard_v0_5 import build

    hub = run_dir / "hub"
    if not (hub / "index.html").is_file():
        raise FileNotFoundError(f"La run {run_dir} non contiene hub/index.html")
    if not preview and site_dir.exists() and not (site_dir / MARKER).is_file():
        raise FileExistsError(f"{site_dir} esiste ma non è un sito EPAH; scegliere un'altra cartella")
    run = _refuse_unusable(run_dir)
    roots = sorted({str(repo_root.resolve()), str(repo_root), str(run_dir.resolve().parents[2])},
                   key=len, reverse=True)

    site_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".epah-site-", dir=site_dir.parent) as temp:
        stage = Path(temp) / "site"
        shutil.copytree(hub, stage)
        build(stage / "atlas", stage / "comuni.html", stage / "sheets", fonti_dir, run_dir=run_dir)
        package_page = _set_home(stage)
        for path in stage.rglob("*"):
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
                _strip_local_paths(path, roots)
                if path.suffix.lower() == ".html":
                    _add_banner(path, stage)
                    _add_policy(path)
                    _add_metadata(path, stage)
        _add_welcome(package_page, stage)
        _label_run_manifests(stage, package_page)
        (stage / ".nojekyll").write_text("", encoding="utf-8")
        (stage / MARKER).write_text(json.dumps({
            "run": run_dir.name,
            "run_status": run.get("status"),
            "status": "technical_draft_published_by_maintainer_decision",
            "scientific_approval": False,
            "prepared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "site_manifest": SITE_MANIFEST,
        }, indent=2) + "\n", encoding="utf-8")
        manifest_path = stage / SITE_MANIFEST
        manifest_path.write_text(json.dumps({
            "schema_version": "1.0",
            "run": run_dir.name,
            "outputs_sha256": _site_hashes(stage),
        }, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        _check(stage)
        expected_hashes = json.loads(manifest_path.read_text(encoding="utf-8"))["outputs_sha256"]
        if _site_hashes(stage) != expected_hashes:
            raise ValueError(f"Hash dei file preparati non corrispondenti a {SITE_MANIFEST}")
        if preview:
            return _summary(stage, run_dir, run)
        _replace_site(stage, site_dir)
    return site_dir


def _summary(stage: Path, run_dir: Path, run: dict) -> dict:
    files = [path for path in stage.rglob("*") if path.is_file()]
    folders: dict[str, int] = {}
    for path in files:
        parts = path.relative_to(stage).parts
        key = parts[0] + "/" if len(parts) > 1 else "(pagina iniziale)"
        folders[key] = folders.get(key, 0) + 1
    return {
        "run": run_dir.name,
        "run_status": run.get("status"),
        "files": len(files),
        "html": sum(path.suffix.lower() == ".html" for path in files),
        "pdf": sum(path.suffix.lower() == ".pdf" for path in files),
        "bytes": sum(path.stat().st_size for path in files),
        "folders": dict(sorted(folders.items())),
    }


def _print_summary(summary: dict, site_dir: Path) -> None:
    print(f"SOLO CONTROLLO: {site_dir} non è stato toccato. Con `epah sito prepara` verrebbero pubblicati:")
    print(f"  run {summary['run']} (stato {summary['run_status']})")
    print(f"  {summary['files']} file, {summary['bytes'] / 1_000_000:.1f} MB: "
          f"{summary['html']} pagine HTML, {summary['pdf']} PDF")
    for folder, count in summary["folders"].items():
        print(f"    {folder:<24} {count} file")
    print("  Controlli superati: barra BOZZA TECNICA su ogni pagina, nessun percorso del PC, "
          "nessun file di riservato/, hash SHA-256 del sito verificati.")


def _backup_path(site_dir: Path) -> Path:
    return site_dir.with_name(f".{site_dir.name}{BACKUP_SUFFIX}")


def _replace_site(stage: Path, site_dir: Path) -> None:
    """Swap the new site in, keeping the old one until the new one is in place.

    The previous `site/` is renamed to `.site.precedente` (same folder, so the
    rename is atomic) and deleted only after the new site is published. If the
    publication fails (on Windows an antivirus or OneDrive may hold a file), the
    previous site is renamed back and the error is reported.
    """
    backup = _backup_path(site_dir)
    if backup.exists() or backup.is_symlink():
        raise FileExistsError(
            f"Copia di riserva di una preparazione interrotta: {backup}. "
            f"Se {site_dir.name}/ è a posto cancellarla a mano, altrimenti rinominarla in {site_dir.name}/")
    if not site_dir.exists():
        publish_directory(stage, site_dir)
        return
    _rename_with_retry(site_dir, backup)
    try:
        publish_directory(stage, site_dir)
    except BaseException:
        if not site_dir.exists():
            _rename_with_retry(backup, site_dir)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    if backup.exists():
        print(f"Avviso: non è stato possibile cancellare {backup}; cancellarlo a mano "
              "(non va aggiunto a git).", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    from .municipal_dashboard_v0_5 import run_targets
    from .review_workflow_v0_4 import ROOT

    parser = argparse.ArgumentParser(prog="epah sito", description=__doc__.split("\n\n")[0])
    actions = parser.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepara", help="copia l'ultima run riuscita in site/ per GitHub Pages")
    prep.add_argument("--run-dir", type=Path)
    prep.add_argument("--out-dir", type=Path, default=ROOT / "site")
    prep.add_argument("--fonti-dir", type=Path, default=ROOT / "work" / "fonti")
    prep.add_argument("--senza-anteprime", action="store_true")
    prep.add_argument("--solo-controllo", action="store_true",
                      help="prepara e controlla il sito senza toccare site/: dice solo cosa verrebbe pubblicato")
    args = parser.parse_args(argv)
    try:
        atlas, _, _ = run_targets(args.run_dir, root=ROOT)
        site = prepare(atlas.parents[1], args.out_dir, repo_root=ROOT,
                       fonti_dir=None if args.senza_anteprime else args.fonti_dir,
                       preview=args.solo_controllo)
    except (OSError, ValueError) as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2
    if args.solo_controllo:
        _print_summary(site, args.out_dir)
        return 0
    print(f"Sito pronto in {site} (run {atlas.parents[1].name}).")
    if Path(args.out_dir).resolve() != (ROOT / "site").resolve():
        # GitHub Pages publishes only site/: "git add site" here would push the
        # old site/, not the folder just prepared.
        print("Questa cartella non è site/: GitHub Pages non la pubblica. "
              "Per pubblicare, rilanciare senza --out-dir.")
        return 0
    print(PUBLISH_HINT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
