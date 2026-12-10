"""Prepare the GitHub Pages site from the latest successful local run.

`epah sito prepara` copies the run's integrated outputs (hub: atlas of the 27
municipalities, sheets, review, PDF) and a fresh "Dashboard per Comune" into
`site/`. The maintainer decided on 2026-12-03 to publish the technical drafts:
every page keeps a visible "bozza tecnica" bar, local paths are stripped, and
nothing from the reserved folder (`riservato/`) can enter the site.
The `.github/workflows/pages.yml` workflow deploys `site/` after a push to main.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .directory_publication import _rename_with_retry, publish_directory

MARKER = ".epah-site.json"
BACKUP_SUFFIX = ".precedente"
TEXT_SUFFIXES = {".html", ".json", ".txt", ".csv", ".md", ".svg", ".geojson", ".js", ".css", ".xml"}
# Files that cannot be rewritten safely: a leftover local path blocks the site.
BINARY_SCAN_SUFFIXES = {".pdf"}
# Absolute paths that would reveal the maintainer's PC (raw or JSON-escaped).
LOCAL_PATH = re.compile(r"[A-Za-z]:(?:\\\\|\\|/)(?:Users|Documents and Settings)\b|/(?:home|Users)/[^/\s\"']+/")
BANNER_ID = "epah-bozza"


def _banner(prefix: str, integrativi: bool = False, decisioni: bool = False, segnali: bool = False) -> str:
    extra = (f'<a style="color:#0D47A1;font-weight:600" href="{prefix}atlas/integrativi.html">Indicatori da fonti aperte</a>'
             if integrativi else "")
    extra += (f'<a style="color:#0D47A1;font-weight:600" href="{prefix}atlas/decisioni.html">Decisioni</a>'
              if decisioni else "")
    extra += (f'<a style="color:#0D47A1;font-weight:600" href="{prefix}atlas/segnali.html">Segnali per il questionario</a>'
              if segnali else "")
    return (
        f'<div id="{BANNER_ID}" style="position:sticky;top:0;z-index:9999;background:#FFBE5C;color:#152737;border-bottom:2px solid #1D3557;'
        'font:14px/1.4 system-ui,sans-serif;padding:8px 14px;display:flex;gap:16px;flex-wrap:wrap">'
        "<strong>BOZZA TECNICA · dati non validati scientificamente, non usare per decisioni</strong>"
        f'<a style="color:#0D47A1;font-weight:600" href="{prefix}index.html">Home</a>'
        f'<a style="color:#0D47A1;font-weight:600" href="{prefix}atlas/index.html">27 Comuni</a>'
        f'<a style="color:#0D47A1;font-weight:600" href="{prefix}comuni.html">Singolo Comune</a>{extra}</div>'
    )


def _add_banner(path: Path, site: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if BANNER_ID in text:
        return
    depth = len(path.relative_to(site).parts) - 1
    banner = _banner("../" * depth, (site / "atlas" / "integrativi.html").is_file(),
                     (site / "atlas" / "decisioni.html").is_file(), (site / "atlas" / "segnali.html").is_file())
    match = re.search(r"<body[^>]*>", text, re.IGNORECASE)
    text = text[:match.end()] + banner + text[match.end():] if match else banner + text
    path.write_text(text, encoding="utf-8", newline="\n")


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
        if any(part.lower() == "riservato" for part in path.relative_to(site).parts):
            raise ValueError(f"File della cartella riservata nel sito: {path.relative_to(site)}")
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            if LOCAL_PATH.search(path.read_text(encoding="utf-8", errors="replace")):
                raise ValueError(f"Percorso locale rimasto in {path.relative_to(site)}; sito non preparato")
        if path.is_file() and path.suffix.lower() in BINARY_SCAN_SUFFIXES and _binary_has_local_path(path):
            raise ValueError(
                f"Percorso locale nel file {path.relative_to(site)} (per esempio nei metadati del PDF); "
                "rigenerare il file senza il percorso del PC prima di preparare il sito")


def _binary_has_local_path(path: Path) -> bool:
    """Look for a PC path in a file that is not rewritten (PDF metadata, plain text streams).

    Compressed PDF streams are not inflated; NUL bytes are dropped so UTF-16
    metadata strings are read as well.
    """
    raw = path.read_bytes()
    return any(LOCAL_PATH.search(form.decode("latin-1")) for form in (raw, raw.replace(b"\x00", b"")))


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
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    roots = sorted({str(repo_root.resolve()), str(repo_root), str(run_dir.resolve().parents[2])},
                   key=len, reverse=True)

    site_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".epah-site-", dir=site_dir.parent) as temp:
        stage = Path(temp) / "site"
        shutil.copytree(hub, stage)
        build(stage / "atlas", stage / "comuni.html", stage / "sheets", fonti_dir, run_dir=run_dir)
        for path in stage.rglob("*"):
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
                _strip_local_paths(path, roots)
                if path.suffix.lower() == ".html":
                    _add_banner(path, stage)
        (stage / ".nojekyll").write_text("", encoding="utf-8")
        (stage / MARKER).write_text(json.dumps({
            "run": run_dir.name,
            "run_status": run.get("status"),
            "status": "technical_draft_published_by_maintainer_decision",
            "scientific_approval": False,
            "prepared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }, indent=2) + "\n", encoding="utf-8")
        _check(stage)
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
          "nessun file di riservato/.")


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
    # One command per line: Windows PowerShell 5.1 does not accept `&&`.
    print("Per pubblicarlo, un comando alla volta:")
    print("  git add site")
    print("  git commit -m \"sito: aggiorna\"")
    print("  git push")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
