"""English page of the published site: every indicator, one municipality at a time.

Reader: an EPAH reviewer or partner who does not read Italian. Values come
unchanged from `atlas/atlas_data.json`; names, units and sentences from
`docs/v0_7_indicators_en.json`. Municipalities stay in ISTAT order, with no
score, difference or ranking. Text without a translation is shown in Italian
and marked as such.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from . import frasi_indicatori_v0_7 as frasi
from .sheet_text_v0_6 import THEME_ORDER, THEMES

PAGE = "english.html"
PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_7_indicators_en.json"
SCHEMA_VERSION = "0.7-indicators-en-1"


def texts(path: Path = PATH) -> dict:
    if not path.is_file():
        return {"themes": {}, "values": {}, "periods": {}, "indicators": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Testi inglesi: schema atteso {SCHEMA_VERSION}")
    return payload


def _source(label: str | None) -> str:
    """The source without the command and the local preview that acquired it."""
    parts = [part for part in (label or "").split(" · ")
             if not part.startswith(("epah ", "anteprima", "pilota", "fonte da verificare"))]
    return " · ".join(parts).split(" tramite epah ")[0]


def data(payload: dict, words: dict, sheets: set[str]) -> dict:
    """What the page needs: indicators in theme order, municipalities in ISTAT order."""
    phrases, indicators = frasi.load(), []
    for item in payload["indicators"]:
        english = words["indicators"].get(item["id"])
        italian = phrases.get(item["id"], {})
        theme = THEMES.get(item["family"], item["family"])
        indicators.append({
            "id": item["id"], "theme": theme, "available": item["available"], "source": _source(item.get("source")),
            "translated": bool(english), "categorical": item["unit"] == "categoria",
            **(english or {"name": item["name"], "unit": item["unit"], "measures": italian.get("misura", ""),
                           "does_not_say": italian.get("non_dice", "")})})
    order = {theme: n for n, theme in enumerate(THEME_ORDER)}
    indicators.sort(key=lambda item: order.get(item["theme"], len(order)))
    return {
        "themes": words["themes"], "values": words["values"], "periods": words["periods"], "indicators": indicators,
        "municipalities": [
            {"code": town["code"], "name": town["name"], "sheet": town["code"] in sheets,
             "values": {key: {k: value.get(k) for k in ("value", "year", "flag") if value.get(k) is not None}
                        for key, value in town["values"].items() if value}}
            for town in sorted(payload["municipalities"], key=lambda town: town["code"])]}


def render(site: Path) -> str | None:
    """The page, or None when the site has no atlas data."""
    source = site / "atlas" / "atlas_data.json"
    if not source.is_file():
        return None
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not payload.get("indicators") or not payload.get("municipalities"):
        return None
    sheets = {path.stem for path in (site / "sheets" / "pdf").glob("*.pdf")}
    content = data(payload, texts(), sheets)
    text = json.dumps(content, ensure_ascii=False, allow_nan=False, sort_keys=True)
    # Safe inside <script type="application/json">: no tag can be closed.
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    counts = {"__TOWNS__": len(content["municipalities"]),
              "__AVAILABLE__": sum(item["available"] for item in content["indicators"])}
    page = _TEMPLATE
    for token, count in counts.items():
        page = page.replace(token, html.escape(str(count)))
    return page.replace("__DATA__", text)


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPAH Diagnosis: the __TOWNS__ municipalities of Sinergie in Canavese</title>
<style>
:root{--ink:#242438;--muted:#4A5B70;--line:#D1D9F1;--navy:#083B4C;--blue:#0D47A1}
*{box-sizing:border-box}body{margin:0;color:var(--ink);font:16px/1.55 system-ui,sans-serif}
header{color:#fff}h2{font-size:1.5rem;margin:36px 0 8px}main a{color:var(--blue)}
.notice{background:#FFF6E5;border-left:6px solid #F9AD32;padding:12px 16px;margin:0 0 20px}
.how{padding-left:20px;margin:0 0 8px}.how li{margin:4px 0}
label{display:block;font-weight:600;margin:20px 0 6px}select{font:inherit;min-height:46px;width:100%;max-width:420px;padding:0 10px;border:1px solid var(--muted);border-radius:6px;background:#fff;color:var(--ink)}
:focus-visible{outline:3px solid #F9AD32;outline-offset:2px}
.links{margin:10px 0 0}
table{width:100%;border-collapse:collapse;table-layout:fixed}caption{text-align:left;font:700 1.25rem/1.3 Montserrat,"Segoe UI",sans-serif;color:var(--navy);padding:32px 0 8px}
th,td{text-align:left;vertical-align:top;padding:12px 12px 12px 0;border-bottom:1px solid var(--line);overflow-wrap:break-word}
thead th{border-bottom:2px solid var(--navy);font-size:.9rem}col:first-child{width:52%}
tbody th{font-weight:600}tbody th p{font-weight:400;font-size:.95rem;margin:4px 0 0}small{display:block;color:var(--muted);font-size:.85rem;font-weight:400;margin-top:4px}
.v{font-size:1.15rem;font-weight:700}.care{border-left:3px solid #F9AD32;padding-left:8px}
@media(max-width:600px){colgroup{display:none}table,thead,tbody,caption{display:block}tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-bottom:1px solid var(--line)}
th,td{border:0;padding:4px 10px 10px 0}tbody th{grid-column:1/-1;padding-top:14px}thead th:first-child{display:none}thead tr{border-bottom:2px solid var(--navy)}}
@media print{@page{margin:12mm}header{color:var(--ink)}main{padding:0}label,select,.links{display:none}body{font-size:9.5pt}h2{font-size:13pt;margin:12pt 0 4pt}caption{font-size:12pt;padding:12pt 0 4pt;break-after:avoid}tr{break-inside:avoid}th,td{padding:4px 8px 4px 0}thead{display:table-header-group}tbody th p,small{font-size:8pt;margin:1px 0}.v{font-size:10pt}}
</style></head><body>
<header><h1>The __TOWNS__ municipalities of Sinergie in Canavese</h1>
<p>__AVAILABLE__ indicators on people, homes, climate and services, prepared under EPAH Technical Assistance 26-IT-Unione-TA26.</p></header>
<main>
<p class="notice"><strong>Technical draft: the data are not scientifically validated. Do not use them for decisions.</strong> The indicators describe the territory. They do not measure the energy poverty of households, form no score and set no priority.</p>
<h2>How to read the figures</h2>
<ul class="how"><li>Each value has its own year and source. Two indicators may refer to different years.</li>
<li>The median is the middle value among the municipalities with data. It is a reference point, not a risk threshold.</li>
<li>Missing data does not mean zero.</li>
<li>In very small municipalities a few cases can change a percentage a lot. These values are marked "Read with care".</li></ul>
<h2 id="name">One municipality at a time</h2>
<label for="town">Municipality</label><select id="town"></select>
<p class="links" id="links"></p>
<div id="tables" aria-live="off"></div>
<p>The maps, the charts and the technical notes are in Italian: <a href="atlas/index.html" hreflang="it">atlas of the __TOWNS__ municipalities</a>.</p>
</main>
<script type="application/json" id="data">__DATA__</script>
<script>{
const d=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e};
const fmt=new Intl.NumberFormat('en-GB',{maximumFractionDigits:2}),isNumber=v=>v&&typeof v.value==='number';
const own=(o,k)=>Object.hasOwn(o,k)?o[k]:k;
function show(item,x){if(item.unit.startsWith('%'))return fmt.format(x)+'%';if(item.unit.startsWith('€'))return '€'+Math.round(x).toLocaleString('en-GB');return fmt.format(x)+' '+item.unit}
function qualifier(item){return item.unit.replace(/^[%€]\s*/,'')}
function median(xs){xs.sort((a,b)=>a-b);const m=xs.length>>1;return xs.length%2?xs[m]:(xs[m-1]+xs[m])/2}
function cell(item,v){const td=el('td');
  if(!v||v.value==null){td.append(el('span',item.available?'No data':'Not yet acquired'));return td}
  td.append(el('span',isNumber(v)?show(item,v.value):own(d.values,String(v.value)),'v'));
  const more=[item.unit!=='category'&&(item.unit[0]==='%'||item.unit[0]==='€')?qualifier(item):'',v.year?own(d.periods,String(v.year)):''].filter(Boolean).join(', ');
  if(more)td.append(el('small',more));if(v.flag)td.append(el('small','Read with care: few cases or a limit of the source.','care'));return td}
function draw(code){const town=d.municipalities.find(t=>t.code===code)||d.municipalities[0];
  $('town').value=town.code;$('name').textContent=town.name;
  const links=$('links');links.replaceChildren();const add=(text,href)=>{const a=el('a',text);a.href=href;a.hreflang='it';if(links.firstChild)links.append(' · ');links.append(a)};
  add('Full page with technical notes (Italian)','comuni.html#'+town.code);if(town.sheet)add('PDF sheet (Italian)','sheets/pdf/'+town.code+'.pdf');
  const out=$('tables');out.replaceChildren();
  for(const theme of [...new Set(d.indicators.map(i=>i.theme))]){const t=el('table'),cols=el('colgroup'),head=el('thead'),hr=el('tr'),body=el('tbody');
    for(let i=0;i<3;i++)cols.append(el('col'));for(const h of['Indicator',town.name,'Median'])hr.append(Object.assign(el('th',h),{scope:'col'}));head.append(hr);
    t.append(el('caption',own(d.themes,theme)),cols,head,body);
    for(const item of d.indicators.filter(i=>i.theme===theme)){const tr=el('tr'),th=Object.assign(el('th',item.name),{scope:'row'});if(!item.translated)th.lang='it';
      if(item.measures)th.append(el('p',item.measures+' '+item.does_not_say));if(item.source)th.append(el('small','Source: '+item.source));
      const xs=d.municipalities.map(m=>m.values[item.id]).filter(isNumber).map(v=>v.value),med=el('td');
      if(xs.length>1&&!item.categorical){med.append(el('span',show(item,median(xs))));if(xs.length<d.municipalities.length)med.append(el('small',xs.length+' municipalities with data'))}else med.append('–');
      tr.append(th,cell(item,town.values[item.id]),med);body.append(tr)}
    out.append(t)}
  if(location.hash.slice(1)!==town.code)history.replaceState(null,'','#'+town.code)}
for(const t of d.municipalities){const o=el('option',t.name+' · '+t.code);o.value=t.code;$('town').append(o)}
$('town').addEventListener('change',e=>draw(e.target.value));addEventListener('hashchange',()=>draw(location.hash.slice(1)));
draw(location.hash.slice(1));
}</script></body></html>
"""
