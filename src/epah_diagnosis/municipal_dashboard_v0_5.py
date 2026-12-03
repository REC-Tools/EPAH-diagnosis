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


def _embedded(payload: dict, sheet_links: dict[str, str], previews: dict | None = None) -> str:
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
                        "limit": (item.get("editorial") or {}).get("interpretation_limit")}
                       for item in payload["indicators"]],
        "municipalities": [{"code": t["code"], "name": t["name"],
                            "values": t.get("values", {}),
                            "sheet": sheet_links.get(t["code"])}
                           for t in payload["municipalities"]],
        "previews": previews,
    }
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True)
    # Safe inside <script type="application/json">: no tag can be closed.
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


@branded
def render(payload: dict, sheet_links: dict[str, str] | None = None,
           previews: dict | None = None) -> str:
    """Return one self-contained HTML page; all text is inserted with textContent."""
    validate_snapshot(payload)
    synthetic = payload.get("synthetic_fixture") is True
    title = ("ESEMPIO SINTETICO · " if synthetic else "") + "Dashboard per Comune"
    return _TEMPLATE.replace("__TITLE__", html.escape(title)).replace(
        "__DATA__", _embedded(payload, sheet_links or {}, previews))


def _sheet_links(sheets_dir: Path | None, out_path: Path, codes: list[str]) -> dict[str, str]:
    if sheets_dir is None:
        return {}
    links = {}
    for code in codes:
        pdf = sheets_dir / "pdf" / f"{code}.pdf"
        if pdf.is_file():
            links[code] = Path(os.path.relpath(pdf, out_path.parent)).as_posix()
    return links


_SUCCESS = ("technical_review_incomplete", "technical_review_ready")


def run_targets(run_dir: Path | None = None, *, root: Path | None = None) -> tuple[Path, Path, Path]:
    """Atlas, sheets and default page path for a run; latest successful one if omitted."""
    root = root or Path(__file__).resolve().parents[2]
    if run_dir is None:
        runs = root / "work" / "runs"
        candidates = sorted((p for p in runs.iterdir() if p.is_dir()), reverse=True) if runs.is_dir() else []
        for candidate in candidates:
            try:
                status = json.loads((candidate / "run.json").read_text(encoding="utf-8")).get("status")
            except (OSError, ValueError):
                continue
            if status in _SUCCESS:
                run_dir = candidate
                break
        else:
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
          fonti_dir: Path | None = None) -> Path:
    """Write the dashboard to a new file; never overwrite an existing path."""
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
    page = render(payload, links, load_previews(fonti_dir))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    return out_path


_TEMPLATE = r"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<meta name="robots" content="noindex,nofollow">
<title>__TITLE__</title>
<style>
:root{--ink:#17324d;--muted:#55606b;--line:#d5dde4;--bg:#f3f6f7;--warn:#fff8ea;--accent:#0b6e8a;--dot:#9aa7b2}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:var(--bg)}
header{background:var(--ink);color:#fff;padding:24px 16px}header p{margin:4px 0 0;opacity:.9}
main{max-width:1040px;margin:0 auto;padding:16px}h1{margin:0;font-size:1.7rem}h2{font-size:1.2rem;margin:28px 0 8px}
.banner{background:var(--warn);border-left:5px solid #a66a2c;padding:12px 16px;margin:16px 0}
.panel{background:#fff;border:1px solid var(--line);border-radius:8px;padding:16px;margin:12px 0}
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:end}.controls>div{flex:1 1 260px}
label{display:block;font-weight:600;margin-bottom:4px}select,input,button{font:inherit;padding:10px;border:1px solid #8a96a1;border-radius:6px;width:100%;background:#fff;color:var(--ink)}
button{width:auto;cursor:pointer;background:var(--ink);color:#fff;border-color:var(--ink)}button.secondary{background:#fff;color:var(--ink)}
:focus-visible{outline:3px solid #f0b429;outline-offset:2px}
.summary{display:flex;flex-wrap:wrap;gap:12px}.summary div{flex:1 1 150px;background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px}
.summary strong{display:block;font-size:1.6rem}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px;break-inside:avoid}
.card h3{font-size:1rem;margin:0 0 6px}.value{font-size:1.5rem;font-weight:700}.missing{color:#8a3b12;font-weight:700}
.meta{color:var(--muted);font-size:.9rem;margin:4px 0}.ctx{font-size:.85rem;color:var(--muted)}
svg{display:block;width:100%;height:auto;margin-top:6px}details{margin-top:6px;font-size:.9rem}summary{cursor:pointer;color:var(--accent)}
a{color:var(--accent)}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media print{header{background:none;color:#000;padding:0}.controls,.noprint{display:none}body{background:#fff}.card,.panel{border-color:#999}details{display:none}}
</style></head><body>
<header><h1 id="page-title">__TITLE__</h1><p>EPAH Technical Assistance · Sinergie in Canavese · uso interno tecnico</p></header>
<main>
<p id="synthetic" class="banner" hidden><strong>ESEMPIO SINTETICO:</strong> Comuni e valori fittizi, nessuna fonte territoriale verificata.</p>
<p class="banner"><strong>BOZZA TECNICA — NON PUBBLICARE.</strong> Indicatori territoriali descrittivi: non misurano la povertà energetica delle famiglie, non formano un punteggio e non stabiliscono priorità. Un dato mancante non vale zero.</p>
<section class="panel controls" aria-label="Scelta del Comune">
<div><label for="town">Comune</label><select id="town"></select></div>
<div class="noprint" style="flex:0 1 auto;display:flex;gap:8px;flex-wrap:wrap">
<button id="download" type="button">Scarica CSV del Comune</button>
<button id="print" type="button" class="secondary">Stampa</button></div>
</section>
<section aria-labelledby="town-name">
<h2 id="town-name"></h2>
<p id="sheet" class="meta"></p>
<div class="summary" role="status" aria-live="polite">
<div><strong id="n-present">0</strong>indicatori con valore</div>
<div><strong id="n-missing">0</strong>senza valore per questo Comune</div>
<div><strong id="n-pending">0</strong>serie non ancora acquisite</div></div>
<div id="groups"></div>
<section id="previews" hidden aria-labelledby="previews-title">
<h2 id="previews-title">Anteprime da fonti online</h2>
<p class="banner"><strong>Da revisionare.</strong> Valori preparati con <code>epah fonti</code> da fonti pubbliche: non fanno parte dell'atlante a 16 indicatori, non sono approvati e non vanno sommati agli altri indicatori.</p>
<div id="preview-cards" class="cards"></div>
<p id="preview-sources" class="meta"></p></section>
</section>
<section class="panel"><h2>Come leggere la pagina</h2>
<p>Il pallino scuro è il Comune scelto; i punti grigi sono gli altri Comuni con un valore; la tacca verticale è la mediana non ponderata. La posizione serve solo come contesto: per alcuni indicatori (altitudine, tempi di accesso) un valore alto non indica di per sé maggiore vulnerabilità, e nessun valore va letto come soglia di rischio.</p>
<p class="meta">Schema <code id="schema"></code> · stato <code>technical_draft_do_not_publish</code></p></section>
</main>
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
function strip(item,town){
  const vals=data.municipalities.map(t=>t.values[item.id]).filter(numeric).map(v=>v.value);
  if(vals.length<2)return null;
  const lo=Math.min(...vals),hi=Math.max(...vals),span=hi-lo||1,x=v=>12+(v-lo)/span*276;
  const s=svg('svg',{viewBox:'0 0 300 34',role:'img'});
  s.append(svg('line',{x1:12,x2:288,y1:17,y2:17,stroke:'#d5dde4','stroke-width':2}));
  for(const v of vals)s.append(svg('circle',{cx:x(v),cy:17,r:3.5,fill:'#9aa7b2','fill-opacity':.7}));
  const med=median(vals);s.append(svg('line',{x1:x(med),x2:x(med),y1:5,y2:29,stroke:'#17324d','stroke-width':1.5}));
  const own=town.values[item.id];
  if(numeric(own))s.append(svg('circle',{cx:x(own.value),cy:17,r:7,fill:'#0b6e8a',stroke:'#fff','stroke-width':2}));
  const u=item.unit&&item.unit!=='categoria'?' '+item.unit:'';
  s.setAttribute('aria-label','Contesto tra '+vals.length+' Comuni: minimo '+fmt.format(lo)+u+', mediana '+fmt.format(med)+u+', massimo '+fmt.format(hi)+u+(numeric(own)?'; valore del Comune '+fmt.format(own.value)+u:'; nessun valore per questo Comune')+'.');
  const box=el('div');box.append(s,el('p','ctx','min '+fmt.format(lo)+' · mediana '+fmt.format(med)+' · max '+fmt.format(hi)+u+' · '+vals.length+' Comuni con valore'));
  return box;
}
function categoryContext(item,town){
  const counts={};for(const t of data.municipalities){const v=t.values[item.id];if(present(v))counts[v.value]=(counts[v.value]||0)+1}
  const keys=Object.keys(counts).sort();if(!keys.length)return null;
  return el('p','ctx','Distribuzione tra i Comuni: '+keys.map(k=>k+' = '+counts[k]).join(' · '));
}
function card(item,town){
  const c=el('article','card');c.append(el('h3',null,item.name));
  const v=town.values[item.id];
  if(!item.available){c.append(el('p','missing','Serie non ancora acquisita'));c.append(el('p','meta','Nessun Comune ha un valore per questo indicatore nello snapshot.'))}
  else if(!present(v)){c.append(el('p','missing','Non acquisito per questo Comune'));c.append(el('p','meta','Il dato manca: non equivale a zero.'))}
  else{
    const shown=numeric(v)?fmt.format(v.value)+(item.unit&&item.unit!=='categoria'?' '+item.unit:''):String(v.value);
    c.append(el('p','value',shown));c.append(el('p','meta','Periodo: '+(v.year||'n.d.')));
  }
  if(item.available){const ctx=item.unit==='categoria'||(present(v)&&!numeric(v))?categoryContext(item,town):strip(item,town);if(ctx)c.append(ctx)}
  const d=el('details');d.append(el('summary',null,'Definizione, fonte e limiti'));
  for(const[label,text]of[['Significato',item.meaning||item.description],['Universo',item.population],['Fonte',item.source],['Limite',item.limit]])if(text)d.append(el('p','meta',label+': '+text));
  c.append(d);return c;
}
function draw(code){
  const town=data.municipalities.find(t=>t.code===code)||sorted[0];
  $('town').value=town.code;$('town-name').textContent=town.name+' · ISTAT '+town.code;
  const sheet=$('sheet');sheet.replaceChildren();
  if(town.sheet){const a=el('a',null,'Apri la scheda PDF del Comune');a.href=town.sheet;sheet.append(a)}
  let p=0,m=0,q=0;const groups=$('groups');groups.replaceChildren();const fam=new Map();
  for(const item of data.indicators){if(!item.available)q++;else if(present(town.values[item.id]))p++;else m++;
    const f=item.family||'Altro';if(!fam.has(f))fam.set(f,[]);fam.get(f).push(item)}
  for(const[f,items]of fam){groups.append(el('h2',null,f));const g=el('div','cards');for(const i of items)g.append(card(i,town));groups.append(g)}
  drawPreviews(town);
  $('n-present').textContent=p;$('n-missing').textContent=m;$('n-pending').textContent=q;
  document.title=town.name+' · '+$('page-title').textContent;
  if(location.hash.slice(1)!==town.code)history.replaceState(null,'','#'+town.code);
}
function drawPreviews(town){
  const box=$('preview-cards');box.replaceChildren();const pv=data.previews;
  if(!pv){$('previews').hidden=true;return}
  $('previews').hidden=false;
  for(const it of (pv.by_code[town.code]||[])){
    const c=el('article','card');c.append(el('h3',null,it.label));
    c.append(it.value?el('p','value',it.value):el('p','missing','Non disponibile'));
    if(it.detail)c.append(el('p','meta',it.detail));
    c.append(el('p','meta','Anno: '+(it.year||'n.d.')+' · '+it.source));
    if(it.note)c.append(el('p','ctx',(it.flag?'Attenzione: ':'')+it.note));
    box.append(c)}
  $('preview-sources').textContent='Cartelle usate: '+pv.sources.map(s=>s.folder+' ('+s.year+', SHA-256 '+s.sha256.slice(0,12)+'…)').join('; ');
}
function csvCell(s){s=String(s??'');return /[;"\n\r]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s}
function downloadCsv(){
  const town=data.municipalities.find(t=>t.code===$('town').value);
  const rows=[['codice_istat','comune','indicatore_id','indicatore','valore','unita','periodo','disponibilita','fonte','stato']];
  for(const i of data.indicators){const v=town.values[i.id];
    rows.push([town.code,town.name,i.id,i.name,present(v)?v.value:'',i.unit,present(v)?v.year:'',!i.available?'serie_non_acquisita':present(v)?'valore_presente':'non_acquisito_per_comune',i.source,data.status])}
  if(data.previews)for(const it of (data.previews.by_code[town.code]||[]))
    rows.push([town.code,town.name,it.id,it.label,it.value,'',it.year,'anteprima_fonte_online',it.source,data.status]);
  const blob=new Blob(['﻿'+rows.map(r=>r.map(csvCell).join(';')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});
  const a=el('a');a.href=URL.createObjectURL(blob);a.download='epah_'+town.code+'_bozza_tecnica.csv';document.body.append(a);a.click();a.remove();
}
const sorted=[...data.municipalities].sort((a,b)=>a.name.localeCompare(b.name,'it-IT'));
for(const t of sorted){const o=el('option',null,t.name+' · '+t.code);o.value=t.code;$('town').append(o)}
$('synthetic').hidden=!data.synthetic_fixture;$('schema').textContent=data.schema_version;
$('town').addEventListener('change',e=>draw(e.target.value));
window.addEventListener('hashchange',()=>draw(location.hash.slice(1)));
$('download').addEventListener('click',downloadCsv);$('print').addEventListener('click',()=>window.print());
draw(location.hash.slice(1));
</script></body></html>
"""
