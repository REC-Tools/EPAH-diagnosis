"""Offline per-municipality dashboard derived from a verified v0.4 atlas snapshot.

Reader: municipal technicians and administrators who ask "what does the
snapshot say about *my* Comune?". The atlas is organised by indicator; this
page shows every indicator slot for one Comune at a time, with period, unit,
source, interpretation limit and explicit missingness.

The page only re-presents ``atlas_data.json``: it computes no score, no rank
and no threshold. The unweighted median and the range of the 27 values are
shown as descriptive context, exactly as in the atlas distribution policy.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
import re
from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis.brand_v0_5 import branded

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-municipal-dashboard-1"
_CODE = re.compile(r"^\d{6}$")


def validate_snapshot(payload: dict) -> None:
    """Reject snapshots that are not nonpublishable, score-free and complete."""
    if payload.get("status") != STATUS:
        raise ValueError(f"Lo snapshot deve avere status {STATUS}")
    if payload.get("publication_allowed") is not False:
        raise ValueError("Lo snapshot non può autorizzare la pubblicazione")
    # Real v0.4 atlases omit the key; only an explicit approval is refused.
    if "scientific_approval" in payload and payload["scientific_approval"] is not False:
        raise ValueError("Lo snapshot non può dichiarare approvazione scientifica")
    if payload.get("no_composite_score") is not True:
        raise ValueError("Lo snapshot deve escludere punteggi compositi")
    indicators = payload.get("indicators")
    towns = payload.get("municipalities")
    if not isinstance(indicators, list) or not indicators:
        raise ValueError("Nessun indicatore nello snapshot")
    if not isinstance(towns, list) or len(towns) != payload.get("municipality_count"):
        raise ValueError("Numero di Comuni diverso da municipality_count")
    ids = [item.get("id") for item in indicators]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("Identificativi degli indicatori mancanti o duplicati")
    codes = [town.get("code") for town in towns]
    if len(set(codes)) != len(codes) or not all(isinstance(c, str) and _CODE.match(c) for c in codes):
        raise ValueError("Codici ISTAT mancanti, duplicati o non a sei cifre")
    known = set(ids)
    for town in towns:
        if not isinstance(town.get("name"), str) or not town["name"].strip():
            raise ValueError(f"Nome mancante per il Comune {town['code']}")
        unknown = set(town.get("values", {})) - known
        if unknown:
            raise ValueError(f"Valori per indicatori sconosciuti in {town['code']}: {sorted(unknown)}")


def _embedded(payload: dict, sheet_links: dict[str, str], previews: dict | None = None,
              unioni: dict[str, str] | None = None) -> str:
    from .frasi_indicatori_v0_7 import load as load_sentences

    sentences = load_sentences()
    keep_indicator = ("id", "name", "unit", "family", "source", "description",
                      "available", "count", "years")
    data = {
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "synthetic_fixture": payload.get("synthetic_fixture") is True,
        "indicators": [{**{k: item.get(k) for k in keep_indicator},
                        "role": (item.get("editorial") or {}).get("role"),
                        "population": (item.get("editorial") or {}).get("population_reference"),
                        "meaning": (item.get("editorial") or {}).get("operational_meaning"),
                        "limit": (item.get("editorial") or {}).get("interpretation_limit"),
                        "sentence": sentences.get(item.get("id"))}
                       for item in payload["indicators"]],
        "municipalities": [{"code": t["code"], "name": t["name"],
                            "values": t.get("values", {}),
                            "sheet": sheet_links.get(t["code"]),
                            "ente": (unioni or {}).get(t["code"])}
                           for t in payload["municipalities"]],
        "previews": previews,
    }
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True)
    # Safe inside <script type="application/json">: no tag can be closed.
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


# Data marks use the shared brand palette: BLUE = the chosen Comune, NAVY = the
# median tick, MUTED (drawn translucent) = the other Comuni, AMBER only warns,
# PALE/LINE/SURFACE = card surfaces. No colour here is a category or a scale.
_PALETTE = {
    "__BLUE__": brand.BLUE, "__NAVY__": brand.NAVY, "__INK__": brand.INK,
    "__MUTED__": brand.MUTED, "__AMBER__": brand.AMBER, "__AMBER_BG__": brand.AMBER_BG,
    "__PALE__": brand.PALE, "__LINE__": brand.LINE, "__SURFACE__": brand.SURFACE,
}


@branded
def render(payload: dict, sheet_links: dict[str, str] | None = None,
           previews: dict | None = None, integrativi_href: str | None = None,
           decisioni_href: str | None = None, unioni: dict[str, str] | None = None) -> str:
    """Return one self-contained HTML page; all text is inserted with textContent.

    ``unioni`` ({ISTAT code: ente}, see unioni_v0_6) adds a filter of the
    Comune list by Unione Montana; context and medians stay on all Comuni.
    """
    validate_snapshot(payload)
    synthetic = payload.get("synthetic_fixture") is True
    title = ("ESEMPIO SINTETICO · " if synthetic else "") + "Dashboard per Comune"
    template = _TEMPLATE
    for token, colour in _PALETTE.items():  # before __DATA__: data is never rewritten
        template = template.replace(token, colour)
    template = template.replace("__INTEGRATIVI__", "")  # the open-source indicators are in the atlas cards
    template = template.replace("__DECISIONI__", (
        f'<p class="meta noprint"><a href="{html.escape(decisioni_href, quote=True)}">Decisioni sugli '
        "indicatori</a>: stato delle decisioni tecniche del manutentore sui nuovi indicatori e link per "
        "proporne di nuove (non approvazione scientifica).</p>") if decisioni_href else "")
    return template.replace("__TITLE__", html.escape(title)).replace(
        "__DATA__", _embedded(payload, sheet_links or {}, previews, unioni))


def _sheet_links(sheets_dir: Path | None, out_path: Path, codes: list[str]) -> dict[str, str]:
    if sheets_dir is None:
        return {}
    links = {}
    for code in codes:
        pdf = sheets_dir / "pdf" / f"{code}.pdf"
        if pdf.is_file():
            links[code] = Path(os.path.relpath(pdf, out_path.parent)).as_posix()
    return links


def without_atlas_items(previews: dict | None, payload: dict) -> dict | None:
    """Drop preview items already shown as atlas indicators (v0.6): one value, one place."""
    if not previews:
        return previews
    ids = {item.get("id") for item in payload.get("indicators", [])}
    by_code = {code: [item for item in items if item.get("id") not in ids]
               for code, items in previews.get("by_code", {}).items()}
    by_code = {code: items for code, items in by_code.items() if items}
    labels = {item.get("source") for items in by_code.values() for item in items}
    sources = [s for s in previews.get("sources", []) if s.get("label") in labels]
    return {**previews, "by_code": by_code, "sources": sources} if by_code else None


def run_targets(run_dir: Path | None = None, *, root: Path | None = None) -> tuple[Path, Path, Path]:
    """Atlas, sheets and default page path for a run; latest successful one on real data if omitted."""
    from .local_runs_v0_5 import latest_successful

    root = root or Path(__file__).resolve().parents[2]
    if run_dir is None:
        runs = root / "work" / "runs"
        run_dir = latest_successful(runs)
        if run_dir is None:
            raise FileNotFoundError(
                f"Nessuna run riuscita in {runs}. Lanciare prima "
                "'epah outputs run --data-dir work/dati-reali --allow-incomplete'")
    run_dir = run_dir if run_dir.is_absolute() else Path.cwd() / run_dir
    atlas = run_dir / "hub" / "atlas"
    if not (atlas / "atlas_data.json").is_file():
        raise FileNotFoundError(f"La run {run_dir} non contiene hub/atlas/atlas_data.json")
    return atlas, run_dir / "hub" / "sheets", run_dir / "comuni.html"


def next_free(path: Path) -> Path:
    """comuni.html, then comuni-2.html, comuni-3.html…: earlier pages are kept."""
    if not path.exists():
        return path
    for index in range(2, 1000):
        candidate = path.with_name(f"{path.stem}-{index}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Troppe versioni di {path.name} nella stessa run")


def build(atlas_dir: Path, out_path: Path, sheets_dir: Path | None = None,
          fonti_dir: Path | None = None, *, run_dir: Path | None = None,
          decisions_page: bool = True) -> Path:
    """Write the dashboard to a new file; never overwrite an existing path.

    Since v0.6 the open-source indicators approved for the atlas are in
    `atlas_data.json` and appear here as cards like all the others; the
    `epah fonti` previews still shown below are only those not in the atlas.
    It also (re)writes the pointer page `atlas/integrativi.html` (old links,
    atlante_integrativi_v0_5) and the page `atlas/decisioni.html`
    (pannello_decisioni_v0_5) with the state of the maintainer's decisions.
    ``run_dir`` is accepted for compatibility.
    ``decisions_page=False`` skips `atlas/decisioni.html` (synthetic example,
    whose audited hub must keep exactly the files of its manifest).
    """
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"Destinazione già esistente, scegliere un nuovo file: {out_path}")
    source = atlas_dir / "atlas_data.json"
    if not source.is_file():
        raise FileNotFoundError(f"File non trovato: {source}. Controllare --atlas-dir")
    payload = json.loads(source.read_text(encoding="utf-8"))
    validate_snapshot(payload)
    links = _sheet_links(sheets_dir, out_path.resolve(),
                         [t["code"] for t in payload["municipalities"]])
    from .online_previews_v0_5 import load_previews
    from . import atlante_integrativi_v0_5 as integrativi
    from . import pannello_decisioni_v0_5 as pannello
    comuni_href = Path(os.path.relpath(out_path.resolve(), atlas_dir.resolve())).as_posix()
    integrativi.build(atlas_dir, fonti_dir, comuni_href=comuni_href,
                      decisioni_href=pannello.PAGE if decisions_page else None)
    decisions_href = None
    if decisions_page:
        written = pannello.build(atlas_dir, fonti_dir, comuni_href=comuni_href)
        from . import segnali_questionario_v0_5 as segnali
        segnali.build(atlas_dir, comuni_href=comuni_href)
        decisions_href = Path(os.path.relpath(written.resolve(), out_path.resolve().parent)).as_posix()
    previews = without_atlas_items(load_previews(fonti_dir), payload)
    from . import unioni_v0_6
    unioni = unioni_v0_6.for_codes([t["code"] for t in payload["municipalities"]])
    page = render(payload, links, previews, None, decisions_href, unioni)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    return out_path


_TEMPLATE = r"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; font-src data:">
<meta name="robots" content="noindex,nofollow">
<title>__TITLE__</title>
<style>
:root{--ink:__INK__;--muted:__MUTED__;--line:__LINE__;--bg:__PALE__;--warn:__AMBER_BG__;--accent:__BLUE__;--sel:__BLUE__;--med:__NAVY__;--dot:__MUTED__;--surface:__SURFACE__;--pale:__PALE__}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:var(--bg)}[hidden]{display:none!important}
header{background:var(--ink);color:#fff;padding:24px 16px}header p{margin:4px 0 0;opacity:.9}
main{max-width:1040px;margin:0 auto;padding:16px}h1{margin:0;font-size:1.7rem}h2{font-size:1.2rem;margin:28px 0 8px}
.banner{background:var(--warn);border-left:5px solid __AMBER__;padding:12px 16px;margin:16px 0}
.panel{background:#fff;border:1px solid var(--line);border-radius:8px;padding:16px;margin:12px 0}
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:end}.controls>div{flex:1 1 260px}
label{display:block;font-weight:600;margin-bottom:4px}select,input,button{font:inherit;padding:10px;border:1px solid #8a96a1;border-radius:6px;width:100%;background:#fff;color:var(--ink)}
button{width:auto;cursor:pointer;background:var(--ink);color:#fff;border-color:var(--ink)}button.secondary{background:#fff;color:var(--ink)}
:focus-visible{outline:3px solid __AMBER__;outline-offset:2px}
.summary{display:flex;flex-wrap:wrap;gap:12px}.summary div{flex:1 1 150px;background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px}
.summary strong{display:block;font-size:1.6rem}
#temi{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 4px}#temi a{padding:7px 14px;border:1px solid var(--line);border-radius:18px;background:#fff;text-decoration:none;font-weight:600;font-size:.95rem}#temi a:hover{border-color:var(--accent)}
.frase{margin:0 0 6px;font-size:.92rem}.frase span{color:var(--muted)}
.due{width:100%;border-collapse:collapse;background:#fff;table-layout:fixed}.due th,.due td{text-align:left;vertical-align:top;padding:10px 12px;border-bottom:1px solid var(--line);overflow-wrap:break-word}
.due thead th{border-bottom:2px solid var(--line)}.due col:first-child{width:40%}.due tbody th{font-weight:600}.due tbody th p{font-weight:400}.due td b{font-size:1.1rem}.due td.med{color:var(--muted)}
details.tema{margin:0;font-size:1rem}.tema>summary{display:flex;align-items:center;gap:10px;margin:28px 0 8px;list-style:none;color:var(--ink)}.tema>summary::-webkit-details-marker{display:none}
.tema>summary h2{margin:0}.tema>summary::before{content:"";width:9px;height:9px;margin:0 3px;border:solid var(--accent);border-width:0 2.5px 2.5px 0;transform:rotate(-45deg);flex:none}.tema[open]>summary::before{transform:rotate(45deg)}
.tema>summary span{color:var(--muted);font-size:.9rem}
@media (max-width:640px){.due thead{position:static}.due,.due tbody,.due thead,.due tr{display:block}.due tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid var(--line)}.due colgroup{display:none}.due th,.due td{border:0;padding:6px 10px}.due tbody th{grid-column:1/-1;padding-top:12px}.due thead th:first-child{display:none}
.summary{gap:8px}.summary div{flex:1 1 0;padding:8px;font-size:.8rem;line-height:1.3}.summary strong{font-size:1.25rem}
.tema{border-bottom:1px solid var(--line)}.tema>summary{margin:0;padding:14px 0}.tema>.cards{padding-bottom:16px}}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px;break-inside:avoid}
.card h3{font-size:1rem;margin:0 0 6px}.value{font-size:1.5rem;font-weight:700}.missing{color:var(--ink);font-weight:700;background:var(--pale);border:1px solid var(--line);border-radius:6px;padding:4px 8px;display:inline-block}
.meta{color:var(--muted);font-size:.9rem;margin:4px 0}.meta.approval{color:var(--ink);font-weight:600}.ctx{font-size:.85rem;color:var(--muted)}.ctx.flag{border-left:4px solid __AMBER__;padding-left:8px}
svg{display:block;width:100%;height:auto;margin-top:6px}
svg.strip{overflow:visible;touch-action:pan-y}svg.strip:focus-visible{outline-offset:4px;border-radius:4px}
.track{stroke:var(--line);stroke-width:2}.dot{fill:var(--dot);fill-opacity:.6;stroke:var(--surface);stroke-width:1.5}
.dot.hot{fill-opacity:1;stroke:var(--med)}.own{fill:var(--sel);stroke:var(--surface);stroke-width:2}.own.hot{stroke:var(--med)}
.med{stroke:var(--med);stroke-width:2;stroke-linecap:round}.med.hot{stroke-width:3.5}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;font-size:.85rem;color:var(--muted);margin:8px 0 0}
.legend span{display:inline-flex;align-items:center;gap:6px}.legend svg{display:inline-block;width:18px;height:18px;margin:0;flex:none}
#tip{position:fixed;z-index:10;display:none;max-width:260px;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:6px 10px;font-size:.85rem;box-shadow:0 2px 8px rgba(21,39,55,.18)}
#tip strong{display:block;font-size:1rem}#tip span{color:var(--muted)}
table.vals{border-collapse:collapse;width:100%;font-size:.85rem;margin-top:6px}table.vals th,table.vals td{text-align:left;padding:3px 6px;border-bottom:1px solid var(--line)}table.vals td.n{text-align:right;font-variant-numeric:tabular-nums}details{margin-top:6px;font-size:.9rem}summary{cursor:pointer;color:var(--accent)}
a{color:var(--accent)}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media print{header{background:none;color:#000;padding:0}.controls,.noprint,#temi{display:none}.frase{font-size:7.5pt;line-height:1.3;margin:0}.due{font-size:9pt}.due .meta,.due .ctx{font-size:7.5pt;margin:0;line-height:1.3}.due td b{font-size:10pt}.due th,.due td{padding:5px 8px}.due tr{break-inside:avoid}#tip{display:none!important}body{background:#fff}h2{break-after:avoid}details:not(.tema){display:none}.tema>summary{margin:10px 0 2px}.tema>summary::before{display:none}
.banner{margin:6px 0;padding:6px 10px}h2{font-size:12pt;margin:10px 0 2px}.panel{padding:8px 12px;margin:8px 0}.legend{margin:4px 0}
.summary{gap:8px}.summary div{padding:4px 10px}.summary strong{font-size:13pt}
.cards{display:block}.card{display:grid;grid-template-columns:36% 22% 1fr;column-gap:12px;align-items:start;border:0;border-bottom:1px solid var(--line);border-radius:0;padding:4px 0}
.card>*{grid-column:1;margin:0}.card h3{font-size:9.5pt}.card .meta,.card .ctx{font-size:7.5pt;line-height:1.3}
.card>.value,.card>.missing{grid-column:2;grid-row:1/span 4;font-size:11pt;line-height:1.25}
.card>div,.card>.classes{grid-column:3;grid-row:1/span 4}.card svg.strip{margin:0;max-width:260px}.dot{fill-opacity:.75}svg{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
@media (forced-colors:active){.own{fill:Highlight}.dot{fill:GrayText;fill-opacity:1}.med{stroke:CanvasText}.track{stroke:GrayText}}
</style></head><body>
<header><h1 id="page-title">__TITLE__</h1><p>Assistenza tecnica EPAH 26-IT-Unione-TA26 · Sinergie in Canavese</p></header>
<main>
<p id="synthetic" class="banner" hidden><strong>ESEMPIO SINTETICO:</strong> Comuni e valori fittizi, nessuna fonte territoriale verificata.</p>
<p class="banner"><strong>BOZZA TECNICA · dati non validati, non usare per decisioni.</strong> Indicatori territoriali descrittivi: non misurano la povertà energetica delle famiglie, non formano un punteggio e non stabiliscono priorità. Un dato mancante non vale zero.</p>
__INTEGRATIVI__
__DECISIONI__
<section class="panel controls" aria-label="Scelta del Comune">
<div id="ente-box" hidden><label for="ente">Unione Montana</label><select id="ente"></select></div>
<div><label for="town">Comune</label><select id="town"></select></div>
<div><label for="town-b">Confronta con</label><select id="town-b"></select></div>
<div class="noprint" style="flex:0 1 auto;display:flex;gap:8px;flex-wrap:wrap">
<button id="download" type="button">Scarica CSV</button>
<button id="print" type="button" class="secondary">Stampa</button></div>
</section>
<section aria-labelledby="town-name">
<h2 id="town-name"></h2>
<p id="ente-name" class="meta" hidden></p>
<p id="sheet" class="meta"></p>
<p id="confronto-nota" class="meta" hidden>I due Comuni sono in ordine di codice ISTAT. La tabella affianca i valori: non dice quale Comune sta meglio, e una differenza può dipendere da territorio, età o pochi casi.</p>
<div id="riepilogo" class="summary" role="status" aria-live="polite">
<div><strong id="n-present">0</strong>indicatori con valore</div>
<div><strong id="n-missing">0</strong>senza valore per questo Comune</div>
<div><strong id="n-pending">0</strong>serie non ancora acquisite</div></div>
<p class="legend" id="legend" aria-label="Legenda dei grafici"></p>
<nav id="temi" class="noprint" aria-label="Temi"></nav>
<div id="groups"></div>
<section id="previews" hidden aria-labelledby="previews-title">
<h2 id="previews-title">Anteprime da fonti online</h2>
<p class="banner"><strong>Da revisionare.</strong> Valori preparati con programmi del progetto da fonti pubbliche che non sono (ancora) indicatori dell'atlante: gli indicatori da fonti aperte approvati per l'atlante compaiono sopra, con gli altri. Restano bozze tecniche, senza approvazione scientifica, da non sommare agli altri indicatori.</p>
<div id="preview-cards" class="cards"></div>
<details><summary>Provenienza delle anteprime</summary><p id="preview-sources" class="meta"></p></details></section>
</section>
<section class="panel"><h2>Come leggere la pagina</h2>
<p>Il pallino blu, più grande, è il Comune scelto; i punti grigio-azzurro sono gli altri Comuni con un valore; la tacca verticale blu scuro è la mediana non ponderata. Passando il mouse su un punto (o usando le frecce della tastiera dopo aver selezionato il grafico) compaiono nome del Comune e valore; i Comuni sono scorsi in ordine di codice ISTAT, non di valore. La posizione serve solo come contesto: per alcuni indicatori (altitudine, tempi di accesso) un valore alto non indica di per sé maggiore vulnerabilità, e nessun valore va letto come soglia di rischio. Il filtro per ente (Unione Montana o Comune) restringe solo l'elenco dei Comuni: mediana, minimo, massimo e punti restano calcolati su tutti i Comuni.</p></section>
</main>
<div id="tip" role="tooltip"></div><p id="tip-live" class="sr-only" aria-live="polite"></p>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
const data=JSON.parse(document.getElementById('data').textContent);
const $=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat('it-IT',{maximumFractionDigits:1});
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
const SVG='http://www.w3.org/2000/svg';
function svg(tag,attrs){const n=document.createElementNS(SVG,tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);return n}
function numeric(v){return v!==undefined&&v!==null&&typeof v.value==='number'&&Number.isFinite(v.value)}
function present(v){return v!==undefined&&v!==null&&v.value!==null&&v.value!==undefined&&v.value!==''}
function median(xs){const s=[...xs].sort((a,b)=>a-b);const m=Math.floor(s.length/2);return s.length%2?s[m]:(s[m-1]+s[m])/2}
const MISSING='dato mancante';
const unitOf=item=>item.unit&&item.unit!=='categoria'?' '+item.unit:'';
const byCode=(a,b)=>a.code<b.code?-1:a.code>b.code?1:0;
const tip=$('tip'),live=$('tip-live');
function showTip(stop,anchor){
  tip.replaceChildren(el('strong',null,stop.strong),el('span',null,stop.second));
  tip.style.display='block';
  const r=anchor.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
  const left=Math.max(4,Math.min(innerWidth-w-4,r.left+r.width/2-w/2));
  tip.style.left=left+'px';tip.style.top=(r.top-h-8>4?r.top-h-8:r.bottom+8)+'px';
  live.textContent=stop.second+': '+stop.strong;
}
function hideTip(){tip.style.display='none'}
function valuesTable(item){
  const t=el('table','vals'),head=el('tr');
  for(const h of['Comune','ISTAT','Valore'])head.append(el('th',null,h));
  t.append(head);
  for(const m of [...data.municipalities].sort(byCode)){
    const v=m.values[item.id],tr=el('tr');
    tr.append(el('td',null,m.name),el('td',null,m.code),el('td','n',numeric(v)?fmt.format(v.value)+unitOf(item):present(v)?String(v.value):MISSING));
    if(v&&v.flag)tr.lastChild.append(' (attenzione)');
    t.append(tr)}
  return t;
}
function strip(item,town){
  const pts=[...data.municipalities].sort(byCode).filter(t=>numeric(t.values[item.id])).map(t=>({code:t.code,name:t.name,v:t.values[item.id].value}));
  const vals=pts.map(p=>p.v);
  if(vals.length<2)return null;
  const lo=Math.min(...vals),hi=Math.max(...vals),span=hi-lo||1,x=v=>12+(v-lo)/span*276;
  const u=unitOf(item),own=town.values[item.id],med=median(vals);
  const s=svg('svg',{viewBox:'0 0 300 34',role:'group',tabindex:0,class:'strip'});
  s.append(svg('line',{x1:12,x2:288,y1:17,y2:17,class:'track'}));
  const dots=new Map();
  for(const p of pts){const c=svg('circle',{cx:x(p.v),cy:17,r:4,class:'dot'});dots.set(p.code,c);s.append(c)}
  const tick=svg('line',{x1:x(med),x2:x(med),y1:5,y2:29,class:'med'});s.append(tick);
  let ownMark=null;
  if(numeric(own)){ownMark=svg('circle',{cx:x(own.value),cy:17,r:7,class:'own'});s.append(ownMark)}
  // One stop per distinct position (Comuni with equal values share it), in ISTAT-code order.
  const groups=new Map();
  for(const p of pts){const k=x(p.v).toFixed(2);if(!groups.has(k))groups.set(k,{x:x(p.v),v:p.v,names:[],els:[]});
    const g=groups.get(k);g.names.push(p.name);g.els.push(dots.get(p.code));if(ownMark&&p.code===town.code)g.els.push(ownMark)}
  const stops=[...groups.values()].map(g=>({x:g.x,els:g.els,anchor:g.els[g.els.length-1],strong:fmt.format(g.v)+u,
    second:g.names.length>8?g.names.slice(0,8).join(', ')+' e altri '+(g.names.length-8):g.names.join(', ')}));
  stops.push({x:x(med),els:[tick],anchor:tick,strong:fmt.format(med)+u,second:'Mediana non ponderata dei '+vals.length+' Comuni con valore'});
  let current=-1;
  const mark=i=>{if(current>=0)for(const e of stops[current].els)e.classList.remove('hot');current=i;if(i>=0)for(const e of stops[i].els)e.classList.add('hot')};
  const open=i=>{mark(i);showTip(stops[i],stops[i].anchor)};
  const close=()=>{mark(-1);hideTip()};
  const near=ev=>{const r=s.getBoundingClientRect(),px=(ev.clientX-r.left)/r.width*300;let best=-1,d=13;
    stops.forEach((st,i)=>{const e=Math.abs(st.x-px);if(e<d||(e===d&&i<stops.length-1)){d=e;best=i}});return best};
  s.addEventListener('pointermove',ev=>{const i=near(ev);if(i<0)close();else if(i!==current)open(i)});
  s.addEventListener('pointerdown',ev=>{const i=near(ev);if(i>=0)open(i)});
  s.addEventListener('pointerleave',close);
  s.addEventListener('focus',()=>{const own_i=ownMark?stops.findIndex(st=>st.els.includes(ownMark)):-1;open(own_i>=0?own_i:0)});
  s.addEventListener('blur',close);
  s.addEventListener('keydown',ev=>{
    const n=stops.length,k=ev.key;let i=current<0?0:current;
    if(k==='ArrowRight'||k==='ArrowDown')i=(i+1)%n;else if(k==='ArrowLeft'||k==='ArrowUp')i=(i+n-1)%n;
    else if(k==='Home')i=0;else if(k==='End')i=n-1;else if(k==='Escape'){close();return}else return;
    ev.preventDefault();open(i)});
  s.setAttribute('aria-label','Contesto tra '+vals.length+' Comuni: minimo '+fmt.format(lo)+u+', mediana '+fmt.format(med)+u+', massimo '+fmt.format(hi)+u+(numeric(own)?'; valore del Comune '+fmt.format(own.value)+u:'; valore del Comune: '+MISSING)+'. Con le frecce scorri i Comuni in ordine di codice ISTAT.');
  const box=el('div');box.append(s,el('p','ctx','min '+fmt.format(lo)+' · mediana '+fmt.format(med)+' · max '+fmt.format(hi)+u+' · '+vals.length+' Comuni con valore'));
  if(!numeric(own))box.append(el('p','ctx',town.name+': '+MISSING+' (non equivale a zero)'));
  const d=el('details');d.append(el('summary',null,'Valori dei Comuni (tabella)'));
  d.addEventListener('toggle',()=>{if(d.open&&d.children.length===1)d.append(valuesTable(item))});
  box.append(d);
  return box;
}
function categoryContext(item,town){
  const counts={};for(const t of data.municipalities){const v=t.values[item.id];if(present(v))counts[v.value]=(counts[v.value]||0)+1}
  const keys=Object.keys(counts).sort();if(!keys.length)return null;
  return el('p','ctx classes','Distribuzione tra i Comuni: '+keys.map(k=>k+' = '+counts[k]).join(' · '));
}
function caution(box,v){
  if(v.detail)box.append(el('p','meta','Calcolo: '+v.detail));
  if(v.flag)box.append(el('p','ctx flag','Attenzione: '+(v.note||'valore da leggere con cautela.')));
  else if(v.note)box.append(el('p','ctx','Nota: '+v.note));
}
function card(item,town){
  const c=el('article','card');c.append(el('h3',null,item.name));if(item.sentence)c.append(sentence(item));
  const v=town.values[item.id];
  if(!item.available){c.append(el('p','missing','Serie non ancora acquisita'));c.append(el('p','meta','Nessun Comune ha un valore per questo indicatore.'))}
  else if(!present(v)){c.append(el('p','missing','Dato mancante per questo Comune'));c.append(el('p','meta','Il dato manca: non equivale a zero.'))}
  else{
    const shown=numeric(v)?fmt.format(v.value)+(item.unit&&item.unit!=='categoria'?' '+item.unit:''):String(v.value);
    c.append(el('p','value',shown));c.append(el('p','meta','Periodo: '+(v.year||'n.d.')));caution(c,v);
  }
  if(item.available){const ctx=item.unit==='categoria'||(present(v)&&!numeric(v))?categoryContext(item,town):strip(item,town);if(ctx)c.append(ctx)}
  const d=el('details');d.append(el('summary',null,'Definizione, fonte e limiti'));
  for(const[label,text]of[['Significato',item.meaning||item.description],['Universo',item.population],['Fonte',item.source],['Limite',item.limit]])if(text)d.append(el('p','meta',label+': '+text));
  c.append(d);return c;
}
// On a phone only the first theme starts open; what the reader opens or closes stays so for the next Comune.
const stretto=matchMedia('(max-width:640px)'),aperti=new Set(),chiusi=new Set();
// Paper gets every theme, then the page goes back as it was.
let daChiudere=[];
addEventListener('beforeprint',()=>{daChiudere=[...document.querySelectorAll('.tema:not([open])')];for(const d of daChiudere)d.open=true});
addEventListener('afterprint',()=>{for(const d of daChiudere)d.open=false;daChiudere=[]});
function shownValue(item,v){return numeric(v)?fmt.format(v.value)+unitOf(item):present(v)?String(v.value):null}
// Two Comuni side by side: left to right by ISTAT code, no difference, no winner.
function table2(items,towns){
  const t=el('table','due'),cg=el('colgroup'),head=el('tr'),body=el('tbody'),th=el('thead');
  for(let i=0;i<4;i++)cg.append(el('col'));
  for(const h of['Indicatore',...towns.map(x=>x.name),'Mediana dei Comuni']){const c=el('th',null,h);c.scope='col';head.append(c)}
  th.append(head);t.append(cg,th,body);
  for(const item of items){const tr=el('tr'),h=el('th',null,item.name);h.scope='row';if(item.sentence)h.append(sentence(item));tr.append(h);
    for(const x of towns){const v=x.values[item.id],s=shownValue(item,v),td=el('td');
      td.append(s===null?el('span','missing',item.available?MISSING:'non acquisito'):el('b',null,s));
      if(s!==null)td.append(el('p','meta','Periodo: '+(v.year||'n.d.')));if(v&&v.flag)td.append(el('p','ctx flag','Attenzione: '+(v.note||'valore da leggere con cautela.')));tr.append(td)}
    const vals=data.municipalities.map(x=>x.values[item.id]).filter(numeric).map(v=>v.value);
    tr.append(el('td','med',vals.length>1&&item.unit!=='categoria'?fmt.format(median(vals))+unitOf(item):'–'));body.append(tr)}
  return t;
}
function sentence(item){const p=el('p','frase',item.sentence.misura+' ');p.append(el('span',null,item.sentence.non_dice));return p}
function draw(hash){
  let [code,codeB]=hash.split('+');
  const town=data.municipalities.find(t=>t.code===code)||sorted[0];
  if(town.ente&&$('ente').value&&$('ente').value!==town.ente){$('ente').value=town.ente;fillTowns()}
  const other=codeB!==town.code&&data.municipalities.find(t=>t.code===codeB)||null,both=other?[town,other].sort(byCode):[town];
  $('town').value=town.code;fillOther(town.code,other?other.code:'');
  $('town-name').textContent=other?both.map(t=>t.name).join(' e '):town.name+' · ISTAT '+town.code;
  for(const id of['riepilogo','legend'])$(id).hidden=!!other;$('confronto-nota').hidden=!other;
  $('ente-name').hidden=!both.some(t=>t.ente);$('ente-name').textContent=other?both.map(t=>t.name+': '+(t.ente?enteLabel(t.ente):'n.d.')).join(' · '):town.ente?enteLabel(town.ente):'';
  const sheet=$('sheet');sheet.replaceChildren();
  for(const t of both)if(t.sheet){if(sheet.firstChild)sheet.append(' · ');const a=el('a',null,other?'Scheda PDF di '+t.name:'Apri la scheda PDF del Comune');a.href=t.sheet;sheet.append(a)}
  let p=0,m=0,q=0;const groups=$('groups');groups.replaceChildren();const fam=new Map();
  for(const item of data.indicators){if(!item.available)q++;else if(present(town.values[item.id]))p++;else m++;
    const f=item.family||'Altro';if(!fam.has(f))fam.set(f,[]);fam.get(f).push(item)}
  $('temi').replaceChildren();
  [...fam].forEach(([f,items],n)=>{const d=el('details','tema'),s=el('summary'),g=other?table2(items,both):el('div','cards');d.id='tema-'+(n+1);d.open=aperti.has(f)||(!stretto.matches||n===0)&&!chiusi.has(f);
    s.append(el('h2',null,f),el('span',null,items.length===1?'1 indicatore':items.length+' indicatori'));if(!other)for(const i of items)g.append(card(i,town));d.append(s,g);groups.append(d);
    s.addEventListener('click',()=>{(d.open?chiusi:aperti).add(f);(d.open?aperti:chiusi).delete(f)});
    const a=el('a',null,f);a.href='#'+d.id;a.addEventListener('click',ev=>{ev.preventDefault();d.open=true;aperti.add(f);chiusi.delete(f);d.scrollIntoView();s.focus({preventScroll:true})});$('temi').append(a)});
  drawPreviews(town);if(other)$('previews').hidden=true;
  $('n-present').textContent=p;$('n-missing').textContent=m;$('n-pending').textContent=q;
  document.title=both.map(t=>t.name).join(' e ')+' · '+$('page-title').textContent;
  const now=town.code+(other?'+'+other.code:'');if(location.hash.slice(1)!==now)history.replaceState(null,'','#'+now);
}
function drawPreviews(town){
  const box=$('preview-cards');box.replaceChildren();const pv=data.previews;
  if(!pv){$('previews').hidden=true;return}
  $('previews').hidden=false;
  for(const it of (pv.by_code[town.code]||[])){
    const c=el('article','card');c.append(el('h3',null,it.label));
    c.append(it.value?el('p','value',it.value):el('p','missing',MISSING));
    if(it.detail)c.append(el('p','meta',it.detail));
    c.append(el('p','meta','Anno: '+(it.year||'n.d.')+' · '+it.source));
    if(it.note)c.append(el('p',it.flag?'ctx flag':'ctx',(it.flag?'Attenzione: ':'')+it.note));
    if(it.approval)c.append(el('p','meta approval',it.approval));
    box.append(c)}
  $('preview-sources').textContent='Cartelle usate: '+pv.sources.map(s=>s.folder+' ('+s.year+', SHA-256 '+s.sha256.slice(0,12)+'…)').join('; ');
}
function csvCell(s){s=String(s??'');return /[;"\n\r]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s}
function downloadCsv(){
  const towns=[$('town').value,$('town-b').value].filter(Boolean).sort().map(c=>data.municipalities.find(t=>t.code===c));
  const rows=[['codice_istat','comune','indicatore_id','indicatore','valore','unita','periodo','disponibilita','fonte','stato','dettaglio','nota','segnala']];
  for(const town of towns){for(const i of data.indicators){const v=town.values[i.id];
    rows.push([town.code,town.name,i.id,i.name,present(v)?v.value:'',i.unit,present(v)?v.year:'',!i.available?'serie_non_acquisita':present(v)?'valore_presente':'non_acquisito_per_comune',i.source,data.status,v?.detail??'',v?.note??'',v?.flag?'True':''])}
  if(data.previews)for(const it of (data.previews.by_code[town.code]||[]))
    rows.push([town.code,town.name,it.id,it.label,it.value,'',it.year,'anteprima_fonte_online',it.source,data.status,it.detail??'',it.note??'',it.flag?'True':'']);}
  const blob=new Blob(['﻿'+rows.map(r=>r.map(csvCell).join(';')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});
  const a=el('a');a.href=URL.createObjectURL(blob);a.download='epah_'+towns.map(t=>t.code).join('_')+'_bozza_tecnica.csv';document.body.append(a);a.click();a.remove();
}
const sorted=[...data.municipalities].sort((a,b)=>a.name.localeCompare(b.name,'it-IT'));
// Filter by Unione: it only narrows the list; cards and context keep all Comuni.
const enti=[...new Set(data.municipalities.map(t=>t.ente).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'it-IT'));
const enteLabel=e=>e.startsWith('Unione')?e:'Fuori dalle Unioni Montane';
function fillTowns(){const f=$('ente').value,sel=$('town');sel.replaceChildren();
  for(const t of sorted)if(!f||t.ente===f){const o=el('option',null,t.name+' · '+t.code);o.value=t.code;sel.append(o)}}
if(enti.length){$('ente-box').hidden=false;const all=el('option',null,'Tutti i '+data.municipalities.length+' Comuni');all.value='';$('ente').append(all);
  for(const e of enti){const n=data.municipalities.filter(t=>t.ente===e).length;const o=el('option',null,enteLabel(e)+' ('+n+')');o.value=e;$('ente').append(o)}}
function fillOther(code,chosen){const sel=$('town-b');sel.replaceChildren();const none=el('option',null,'Nessun altro Comune');none.value='';sel.append(none);
  for(const t of sorted)if(t.code!==code){const o=el('option',null,t.name+' · '+t.code);o.value=t.code;sel.append(o)}sel.value=chosen}
const chosen=()=>draw($('town').value+($('town-b').value?'+'+$('town-b').value:''));
fillTowns();
$('ente').addEventListener('change',()=>{fillTowns();chosen()});
(function legend(){const L=$('legend');
  const key=(shape,text)=>{const sp=el('span');const g=svg('svg',{viewBox:'0 0 18 18','aria-hidden':'true'});g.append(shape);sp.append(g,document.createTextNode(text));L.append(sp)};
  key(svg('circle',{cx:9,cy:9,r:7,class:'own'}),'Comune scelto');
  key(svg('circle',{cx:9,cy:9,r:4,class:'dot'}),'Altri Comuni con un valore');
  key(svg('line',{x1:9,x2:9,y1:2,y2:16,class:'med'}),'Mediana non ponderata')})();
$('synthetic').hidden=!data.synthetic_fixture;
for(const id of['town','town-b'])$(id).addEventListener('change',chosen);
window.addEventListener('hashchange',()=>draw(location.hash.slice(1)));
$('download').addEventListener('click',downloadCsv);$('print').addEventListener('click',()=>window.print());
draw(location.hash.slice(1));
</script></body></html>
"""
