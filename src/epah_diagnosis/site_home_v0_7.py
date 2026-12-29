"""Home page of the published site: map of the 27 Comuni, search, indicators, documents.

It only opens pages that already exist: no indicator value is shown or drawn, so
the map says where a Comune is and never how it compares. Used by
`pages_site_v0_5.prepare`, which keeps the package page of the run as
`documenti.html`. `render` returns None when the run is not about the 27 mapped
Comuni (test fixtures): the site then keeps the package page as its home.
"""
from __future__ import annotations

from base64 import b64encode
import html
import json
import math
from pathlib import Path

from . import brand_v0_5 as brand, unioni_v0_6 as unioni
from .sheet_graphics_v0_7 import boundaries
from .sheet_text_v0_6 import THEME_ORDER, THEMES

PACKAGE_PAGE = "documenti.html"  # the former home, with the full inventory of the run
_ASSETS = Path(__file__).parent / "assets"
_WIDTH = 900
_UNION = "Unione Montana "
# (heading, [(page, label, note)]); a page is linked only if the site has it.
_DOCUMENTS = (
    ("Da stampare", (
        ("sheets/index.html", "Schede dei 27 Comuni", "Un PDF per Comune"),
        ("sintesi.pdf", "Sintesi in PDF", ""))),
    ("Per l'Unione Montana", (
        ("atlas/segnali.html", "Segnali per il questionario", "Per scegliere i Comuni da cui partire"),
        ("atlas/decisioni.html", "Decisioni sugli indicatori", "Stato delle decisioni tecniche"))),
    ("Per chi verifica i dati", (
        ("review/evidence_ledger.html", "Registro delle evidenze", "Fonti, periodi e dati assenti"),
        ("review/observations.csv", "Tutti i valori in CSV", ""),
        ("review/review.html", "Fascicolo tecnico", ""),
        (PACKAGE_PAGE, "Tutti i file e le impronte SHA-256", ""))),
)


def _paths(shapes: dict[str, list], names: dict[str, str], group: dict[str, int]) -> tuple[str, str]:
    """SVG links of the Comuni and the viewBox."""
    points = [point for rings in shapes.values() for ring in rings for point in ring]
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    south, north = min(p[1] for p in points), max(p[1] for p in points)
    shrink = math.cos(math.radians((south + north) / 2))  # degrees of longitude are shorter here
    scale = _WIDTH / ((east - west) * shrink)
    links = []
    for code, rings in sorted(shapes.items()):
        line = "".join("M" + "L".join(f"{(p[0] - west) * shrink * scale:.1f},{(north - p[1]) * scale:.1f}"
                                      for p in ring) + "Z" for ring in rings)
        links.append(f'<a href="comuni.html#{code}" data-c="{code}" data-g="{group[code]}" tabindex="-1">'
                     f'<title>{html.escape(names[code])}</title><path d="{line}"/></a>')
    return "".join(links), f"-4 -4 {_WIDTH + 8} {(north - south) * scale + 8:.0f}"


def _groups(names: dict[str, str], bodies: dict[str, str], group: dict[str, int]) -> str:
    """List of the Comuni by Unione Montana, alphabetical; the others at the end."""
    items = []
    for body, number in group.items():
        title = body.removeprefix(_UNION) if body.startswith(_UNION) else "Fuori dalle Unioni"
        links = " ".join(f'<a href="comuni.html#{code}" data-c="{code}">{html.escape(names[code])}</a>'
                         for code in sorted(names, key=names.get) if bodies[code] == body)
        items.append(f'<li data-g="{number}"><h2>{html.escape(title)}</h2><p>{links}</p></li>')
    return "".join(items)


def _themes(indicators: list[dict]) -> str:
    themes = [THEMES.get(item["family"], item["family"]) for item in indicators]
    parts = []
    for theme in dict.fromkeys([*THEME_ORDER, *themes]):
        links = "".join(
            f'<li><a href="atlas/index.html#{html.escape(item["id"])}">'
            f'{html.escape(item["name"]).replace(" €", "&nbsp;€")}</a></li>'
            for item, own in zip(indicators, themes) if own == theme)
        if links:
            parts.append(f"<section><h3>{html.escape(theme)}</h3><ul>{links}</ul></section>")
    return "".join(parts)


def _documents(site: Path) -> str:
    parts = []
    for heading, pages in _DOCUMENTS:
        links = "".join(
            f'<li><a href="{page}">{html.escape(label)}</a>{f"<small>{html.escape(note)}</small>" if note else ""}</li>'
            for page, label, note in pages if page == PACKAGE_PAGE or (site / page).is_file())
        if links:
            parts.append(f"<section><h3>{html.escape(heading)}</h3><ul>{links}</ul></section>")
    return "".join(parts)


def _font(name: str) -> str:
    return b64encode((_ASSETS / name).read_bytes()).decode("ascii")


def render(site: Path) -> str | None:
    """The page for a site folder that already has `atlas/` and `comuni.html`."""
    payload = json.loads((site / "atlas" / "atlas_data.json").read_text(encoding="utf-8"))
    names = {town["code"]: town["name"] for town in payload["municipalities"]}
    shapes, bodies = boundaries(set(names)), unioni.for_codes(list(names))
    if shapes is None or bodies is None or set(bodies) != set(names):
        return None
    ordered = sorted(set(bodies.values()), key=lambda body: (not body.startswith(_UNION), body))
    group = {body: number for number, body in enumerate(ordered)}
    paths, view = _paths(shapes, names, {code: group[body] for code, body in bodies.items()})
    indicators = [item for item in payload["indicators"] if item["available"]]
    page = _TEMPLATE
    for token, value in {
        "__MONTSERRAT__": _font("montserrat-latin-wght-normal.woff2"),
        "__OPEN_SANS__": _font("open-sans-latin-wght-normal.woff2"),
        "__LOGO__": b64encode(brand.LOGO.read_bytes()).decode("ascii"),
        "__VB__": view, "__N__": str(len(indicators)), "__PATHS__": paths,
        "__GROUPS__": _groups(names, bodies, group), "__THEMES__": _themes(indicators),
        "__DOCS__": _documents(site),
    }.items():
        page = page.replace(token, value)
    return page


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPAH Diagnosis: i 27 Comuni di Sinergie in Canavese</title>
<style>
/* Montserrat, Copyright 2024 The Montserrat.Git Project Authors; Open Sans, Copyright 2020 The Open Sans
   Project Authors. SIL Open Font License 1.1, https://openfontlicense.org */
@font-face{font-family:Montserrat;font-weight:100 900;src:url(data:font/woff2;base64,__MONTSERRAT__) format("woff2")}
@font-face{font-family:"Open Sans";font-weight:300 800;src:url(data:font/woff2;base64,__OPEN_SANS__) format("woff2")}
:root{color-scheme:light;--petrol:#083B4C;--land:#3F7587;--ink:#242438;--blue:#0D47A1;--amber:#F9AD32;--line:#D1D9F1}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#fff;color:var(--ink);font:16px/1.55 "Open Sans","Segoe UI",sans-serif}
h1,h2,h3{font-family:Montserrat,"Segoe UI",sans-serif;line-height:1.15;margin:0}
.in{max-width:1240px;margin:auto;padding:0 24px}
#epah-bozza{background:var(--amber);font-size:14px;font-weight:700;padding:7px 0;position:sticky;top:0;z-index:9;border-bottom:2px solid var(--petrol)}
html{scroll-padding-top:52px}
.top{background:var(--petrol);color:#fff}
.top a{color:#fff}
nav{display:flex;flex-wrap:wrap;gap:4px 24px;align-items:center;padding-block:14px;font-size:15px}
nav strong{font:700 17px Montserrat,sans-serif;margin-right:auto}
nav a{text-decoration:none;padding:6px 0}nav a:hover{text-decoration:underline}
.hero{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:8px 48px;align-items:start;padding-block:20px 44px}
h1{font-size:clamp(30px,3.6vw,44px);font-weight:700;text-wrap:balance}
.lead{margin:12px 0 20px;color:#DCE8EC;max-width:46ch}
label{display:block;font-weight:600;margin-bottom:6px}
input{font:inherit;width:100%;height:48px;padding:0 14px;border:0;border-radius:4px;background:#fff;color:var(--ink)}
#esito{min-height:24px;margin:6px 0 8px;font-size:14px;color:#DCE8EC}
.enti{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.enti li{display:grid;grid-template-columns:132px minmax(0,1fr);gap:12px;font-size:15px}
.enti h2{font-size:13px;font-weight:600;color:#B9D0D8;padding-top:5px;line-height:1.3}
.enti p{margin:0;display:flex;flex-wrap:wrap;gap:0 14px}
.enti a{padding:2px 0;text-underline-offset:3px;text-decoration-color:#7FA6B3}
.enti a.on{background:#fff;color:var(--petrol);box-shadow:0 0 0 4px #fff;text-decoration:none}
.enti a.off{opacity:.45}
.map{position:relative}
svg{display:block;width:100%;height:auto;overflow:visible}
svg path{fill:var(--land);stroke:var(--petrol);stroke-width:1.6;stroke-linejoin:round;transition:fill .12s}
svg a.g path{fill:#6C9DAD}svg a.off path{fill:#1E5163}svg a.on path{fill:#fff}
#nome{height:58px;margin:0 0 4px;font:700 26px/1.1 Montserrat,sans-serif}
#nome small{display:block;font:15px/1.5 "Open Sans",sans-serif;color:#DCE8EC}
.credit{font-size:13px;color:#B9D0D8;margin:8px 0 0;text-align:right}
svg a:focus{outline:none}/* browsers frame the bounding box of a clicked shape; the keyboard uses the list */
:focus-visible{outline:3px solid var(--amber);outline-offset:3px}
.band{padding-block:48px}
h2{font-size:28px;font-weight:700;color:var(--petrol)}
.band>p{margin:8px 0 24px;max-width:66ch}
.temi{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:32px}
.temi h3{font-size:17px;color:var(--petrol);padding-bottom:8px;border-bottom:3px solid var(--petrol)}
.temi ul,.doc ul{list-style:none;margin:8px 0 0;padding:0}.temi li{padding:4px 0;font-size:15px;line-height:1.4}
main a{color:var(--blue);text-underline-offset:3px;text-decoration-thickness:1px}
.temi a{text-decoration-color:var(--line)}.temi a:hover{text-decoration-color:currentColor}
.docs{background:#F2F6FF}
.doc{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:32px;margin-top:20px}
.doc h3{font-size:17px;color:var(--petrol)}.doc li{padding:5px 0}.doc small{display:block;font-size:14px;color:#4A5B70}
footer{background:var(--petrol);color:#DCE8EC;font-size:14px}
footer .in{display:flex;flex-wrap:wrap;gap:16px 32px;align-items:center;padding-block:24px}
footer img{width:auto;height:48px;background:#fff;border-radius:4px;padding:2px 6px}footer p{margin:0;flex:1 1 320px}footer a{color:#fff}
@media(max-width:900px){.hero{grid-template-columns:minmax(0,1fr);padding-block:8px 32px}.map{grid-row:2}.pick{display:contents}.intro{grid-row:1}.find{grid-row:3}
.temi{grid-template-columns:repeat(2,minmax(0,1fr))}.doc{grid-template-columns:minmax(0,1fr);gap:20px}}
@media(max-width:560px){.in{padding:0 16px}nav strong{flex:1 0 100%}nav{gap:0 18px}nav a{padding:10px 0}.temi{grid-template-columns:minmax(0,1fr)}
.enti li{grid-template-columns:minmax(0,1fr);gap:0}.enti a{padding:9px 0}#nome{font-size:21px;height:50px}.band{padding-block:32px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
@media print{@page{margin:12mm}#epah-bozza{position:static;-webkit-print-color-adjust:exact;print-color-adjust:exact}.top,footer{background:#fff;color:var(--ink)}.top a,.lead,.credit,.enti h2,footer,footer a{color:var(--ink)}.find label,.find input,nav a,#nome{display:none}svg path{fill:#D1D9F1;stroke:#fff}.map{max-width:420px}.band{padding-block:20px}#indicatori{break-before:page}.docs{break-inside:avoid;background:#fff}.doc{grid-template-columns:repeat(3,minmax(0,1fr))}}
</style></head><body>
<div id="epah-bozza"><div class="in">BOZZA TECNICA: dati non validati scientificamente, non usare per decisioni</div></div>
<header class="top"><div class="in">
<nav aria-label="Pagine del sito"><strong>EPAH Diagnosis</strong><a href="#comuni">Comuni</a><a href="#indicatori">Indicatori</a><a href="#documenti">Documenti</a><a href="documenti.html#epah-benvenuto" lang="en" hreflang="en">English</a></nav>
<div class="hero" id="comuni">
<div class="pick"><div class="intro"><h1>I 27 Comuni di Sinergie in Canavese</h1>
<p class="lead">__N__ indicatori su persone, case, clima e servizi. Descrivono il territorio: non misurano la povertà energetica delle famiglie e non formano una classifica.</p></div>
<div class="find"><label for="cerca">Cerca un Comune</label><input id="cerca" type="search" placeholder="Per esempio Locana" autocomplete="off">
<p id="esito" role="status"></p><ul class="enti">__GROUPS__</ul></div></div>
<div class="map"><p id="nome" aria-hidden="true">Scegli un Comune<small>Tocca la mappa per aprire i suoi indicatori</small></p>
<svg viewBox="__VB__" role="group" aria-label="Mappa dei 27 Comuni. Gli stessi collegamenti sono nell'elenco per Unione Montana.">__PATHS__</svg>
<p class="credit">Confini: ISTAT 2026, semplificati</p></div>
</div></div></header>
<main>
<div class="in band" id="indicatori"><h2>Parti da un indicatore</h2><p>Ogni indicatore ha una mappa, un grafico e la tabella dei 27 Comuni, con fonte e anno. Un dato mancante non vale zero.</p><div class="temi">__THEMES__</div></div>
<div class="docs"><div class="in band" id="documenti"><h2>Documenti e dati</h2><div class="doc">
__DOCS__</div></div></div></main>
<footer><div class="in"><img width="504" height="108" src="data:image/png;base64,__LOGO__" alt="EU Energy Poverty Advisory Hub, Technical Assistance"><p>CERS Fervores, Comunità Energetica Rinnovabile e Solidale. Assistenza tecnica EPAH 26-IT-Unione-TA26, Sinergie in Canavese.</p></div></footer>
<script>{
const all=[...document.querySelectorAll('[data-c]')],nome=document.getElementById('nome'),start=[...nome.childNodes].map(n=>n.cloneNode(true));
const cerca=document.getElementById('cerca'),esito=document.getElementById('esito');
const list=all.filter(a=>a.closest('.enti')),label=a=>list.find(x=>x.dataset.c===a.dataset.c);
const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
const group=l=>l.closest('li').querySelector('h2').textContent;
function show(a){const l=a&&label(a);
  for(const x of all)x.classList.toggle('on',!!a&&x.dataset.c===a.dataset.c);
  const g=l&&l.closest('li').dataset.g;
  for(const x of document.querySelectorAll('svg a'))x.classList.toggle('g',!!a&&x.dataset.g===g);
  if(!a){nome.replaceChildren(...start.map(n=>n.cloneNode(true)));return}
  const s=document.createElement('small');s.textContent=group(l).startsWith('Fuori')?'Non aderisce a un’Unione Montana':'Unione Montana '+group(l);
  nome.replaceChildren(l.textContent,s)}
for(const a of all){a.addEventListener('pointerenter',()=>show(a));a.addEventListener('pointerleave',()=>filter());a.addEventListener('focus',()=>show(a));a.addEventListener('blur',()=>filter())}
function filter(){const q=norm(cerca.value),hit=list.filter(l=>!q||norm(l.textContent).includes(q)),codes=new Set(hit.map(l=>l.dataset.c));
  show(q&&hit.length===1?hit[0]:null);
  for(const x of all)x.classList.toggle('off',!codes.has(x.dataset.c));
  esito.textContent=!q?'':hit.length===0?'Nessun Comune con questo nome tra i 27.':hit.length===1?'Premi Invio per aprire '+hit[0].textContent+'.':hit.length+' Comuni trovati.';return hit}
// Without this a small movement during the click starts dragging the link and nothing opens.
document.querySelector('svg').addEventListener('mousedown',ev=>ev.preventDefault());
// Back from another page: the browser restores the page as it was, with the last Comune still chosen.
addEventListener('pageshow',ev=>{if(ev.persisted){document.activeElement.blur();filter()}});
cerca.addEventListener('input',filter);
cerca.addEventListener('keydown',ev=>{if(ev.key==='Enter'){const h=filter();if(cerca.value.trim()&&h.length===1)h[0].click()}});
}</script></body></html>
"""
