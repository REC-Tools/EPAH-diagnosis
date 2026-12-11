"""Former atlas page "Indicatori da fonti aperte" (`atlas/integrativi.html`), now a pointer.

Reader: whoever follows an old link to `atlas/integrativi.html`. Since the
maintainer's decision of 2026-12-10 ("atlante unico") the open-source
indicators approved for the atlas are inside the atlas itself, after the v0.4
core and in the order of `config/atlas_indicators.json`, with maps, charts,
municipal sheets and the Dashboard per Comune (`fonti_atlante_v0_6`). This
module keeps the old file as a short page that points to the atlas and lists
which open-source indicators are there and which were not acquired (with the
reason), read from the atlas `atlas_data.json`. No values, no score, no
ranking; outputs stay `technical_draft_do_not_publish`.

The value helpers (`item_values`, `parse_number`, `collect`) moved to
`fonti_atlante_v0_6` and are re-exported here for compatibility.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
import shutil
import tempfile

from . import brand_v0_5 as brand
from .brand_v0_5 import branded
from .fonti_atlante_v0_6 import (  # noqa: F401  (compatibility re-exports)
    CATEGORICAL, CATEGORY_COLORS, NUMERIC, collect, item_values, parse_number,
)

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.6-atlante-integrativi-rimando-1"
OLD_SCHEMA_VERSIONS = ("0.5-atlante-integrativi-1",)
PAGE = "integrativi.html"
MANIFEST = "integrativi.json"
MAPS_DIR = "integrativi"  # maps of the former page, removed on rebuild
SECTION_NOTE = ("Gli indicatori da fonti aperte approvati dal manutentore sono ora nell'atlante, insieme a "
                "tutti gli altri indicatori: mappe, grafici, schede dei Comuni e Dashboard per Comune. "
                "Non sommare, non confrontare come punteggio.")


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _atlas_lists(atlas_dir: Path) -> tuple[list[dict], list[dict]]:
    """Open-source indicators present in the atlas and those not acquired (from atlas_data.json)."""
    try:
        payload = json.loads((atlas_dir / "atlas_data.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], []
    present = [{"id": m.get("id"), "nome": m.get("name"), "comando": m.get("command"),
                "comuni_con_valore": m.get("count")}
               for m in payload.get("indicators", []) if isinstance(m, dict) and m.get("origin") == "fonte_aperta"]
    missing = [m for m in payload.get("open_indicators_not_acquired") or [] if isinstance(m, dict)]
    return present, missing


@branded
def render_page(present: list[dict], missing: list[dict], *, links: dict[str, str]) -> str:
    if present:
        listed = "".join(f"<li>{_e(m['nome'])} <span class=\"meta\">({_e(m['id'])}, <code>{_e(m['comando'])}"
                         f"</code>, {_e(m['comuni_con_valore'])} Comuni con valore)</span></li>" for m in present)
        inside = f"<h2>Nell'atlante</h2><ul>{listed}</ul>"
    else:
        inside = ("<h2>Nell'atlante</h2><p>Nessun indicatore da fonti aperte in questa run: servono la "
                  "decisione del manutentore (atlante sì) e un'anteprima <code>epah fonti</code> coerente.</p>")
    if missing:
        listed = "".join(f"<li>{_e(m.get('nome') or m.get('id'))} <span class=\"meta\">"
                         f"(<code>{_e(m.get('comando', ''))}</code>): {_e(m.get('motivo', ''))}</span></li>"
                         for m in missing)
        inside += f"<h2>Non acquisiti</h2><ul>{listed}</ul>"
    back = " · ".join(f'<a href="{_e(href)}">{_e(text)}</a>' for text, href in links.items())
    return (_TEMPLATE.replace("__NOTE__", _e(SECTION_NOTE)).replace("__LISTS__", inside)
            .replace("__BACK__", back).replace("__AMBER__", brand.AMBER))


def _remove_previous(atlas_dir: Path) -> None:
    """Remove a page written earlier by this module, old or new form (recognised by its manifest)."""
    try:
        old = json.loads((atlas_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(old, dict) or old.get("schema_version") not in (SCHEMA_VERSION, *OLD_SCHEMA_VERSIONS):
        return
    for name in (PAGE, MANIFEST):
        (atlas_dir / name).unlink(missing_ok=True)
    shutil.rmtree(atlas_dir / MAPS_DIR, ignore_errors=True)


def build(atlas_dir: Path, fonti_dir: Path | None, *, decisions_path: Path | None = None,
          boundaries: dict | None = None, boundaries_label: str = "",
          comuni_href: str | None = None, decisioni_href: str | None = None, draw=None) -> Path | None:
    """Write the pointer page `atlas/integrativi.html` (+ `integrativi.json`); None without `fonti_dir`.

    The page exists only where the old one could exist (a run with `epah fonti`
    previews), so old links keep working; the synthetic example gets none.
    ``decisions_path``, ``boundaries``, ``boundaries_label`` and ``draw`` are
    accepted for compatibility and no longer used.
    """
    if fonti_dir is None or not Path(fonti_dir).is_dir():
        _remove_previous(atlas_dir)
        return None
    present, missing = _atlas_lists(atlas_dir)
    links = {"Atlante dei 27 Comuni (tutti gli indicatori approvati)": "index.html"}
    if comuni_href:
        links["Dashboard per Comune"] = comuni_href
    if decisioni_href:
        links["Decisioni sugli indicatori"] = decisioni_href
    page = render_page(present, missing, links=links)
    manifest = {
        "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
        "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
        "page": PAGE, "rimando": "index.html", "nota": SECTION_NOTE,
        "indicatori_nell_atlante": [m["id"] for m in present],
        "non_acquisiti": missing,
    }
    with tempfile.TemporaryDirectory(prefix=".integrativi-", dir=atlas_dir) as temp:
        stage = Path(temp)
        (stage / PAGE).write_text(page, encoding="utf-8", newline="\n")
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")
        _remove_previous(atlas_dir)
        for name in (PAGE, MANIFEST):
            if (atlas_dir / name).exists():
                raise FileExistsError(f"{atlas_dir.name}/{name} esiste e non è stato scritto da questa sezione")
        os.replace(stage / MANIFEST, atlas_dir / MANIFEST)
        os.replace(stage / PAGE, atlas_dir / PAGE)
    return atlas_dir / PAGE


_TEMPLATE = r"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Indicatori da fonti aperte</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:24px 16px}header h1{margin:0;font-size:1.7rem}header p{margin:4px 0 0;opacity:.9}
main{max-width:860px;margin:0 auto;padding:16px}h2{font-size:1.2rem;margin:24px 0 6px}
.banner{padding:12px 16px;margin:16px 0}.meta{font-size:.9rem;color:var(--muted)}
.panel{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;margin:12px 0}
.go{font-size:1.1rem;font-weight:600;border-left:4px solid __AMBER__;padding-left:10px}
</style></head><body>
<header><h1>Indicatori da fonti aperte</h1><p>Assistenza tecnica EPAH 26-IT-Unione-TA26 · Sinergie in Canavese</p></header>
<main>
<p class="banner"><strong>BOZZA TECNICA · dati non validati, non usare per decisioni.</strong> __NOTE__ Nessuna classifica, nessun punteggio, nessuna prevalenza di povertà energetica. Un dato mancante non vale zero.</p>
<section class="panel"><p class="go"><a href="index.html">Apri l'atlante dei 27 Comuni</a>: gli indicatori da fonti aperte sono lì, dopo gli altri, nell'ordine del registro <code>config/atlas_indicators.json</code>.</p>
__LISTS__
<p class="meta">__BACK__</p></section>
</main></body></html>
"""
