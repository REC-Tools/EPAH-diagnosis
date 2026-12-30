"""Map and dot chart drawn inside the atlas page, linked to the table of the 27 Comuni.

Choosing a Comune on the map, in the chart, in the table or in the menu marks it
everywhere. The page reads the values it already embeds: this module only adds
the outlines and the colours, which are those of the PNG/SVG files (still
produced, now only to download). Comuni stay in ISTAT-code order, never by
value; a missing value is hatched grey, never zero. On request, the other
Comuni turn grey to show one Unione Montana: no value is grouped or recomputed.
"""
from __future__ import annotations

import json

from pyproj import Transformer

from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis import frasi_indicatori_v0_7 as frasi
from epah_diagnosis.atlas_accessibility_v0_4 import _one
from epah_diagnosis.cartography import RENDER_CRS, _polygons
from epah_diagnosis.fonti_atlante_v0_6 import CATEGORY_COLORS
from epah_diagnosis.release_artifacts import SNAI_COLORS
from epah_diagnosis.thematic_map_labels_v0_4 import MapLabel

WIDTH = 900
OUTSIDE = "#E9EBEF"  # neutral: a paler blue would read as a low value


def drawing(geography: dict, labels: list[MapLabel], enti: dict[str, str] | None) -> dict:
    """Outlines in SVG units, names of the larger Comuni and colours; no indicator value."""
    transform = Transformer.from_crs("EPSG:4326", RENDER_CRS, always_xy=True)
    shapes = {feature["properties"]["municipality_code"]:
              [[transform.transform(x, y) for x, y, *_ in ring]
               for rings in _polygons(feature["geometry"]) for ring in rings]
              for feature in geography["features"]}
    points = [point for rings in shapes.values() for ring in rings for point in ring]
    west, north = min(x for x, _ in points), max(y for _, y in points)
    scale = WIDTH / (max(x for x, _ in points) - west)
    height = (north - min(y for _, y in points)) * scale

    def place(point: tuple) -> str:
        return f"{(point[0] - west) * scale:.1f},{(north - point[1]) * scale:.1f}"

    def line(ring: list[tuple]) -> str:
        return "M" + "L".join(place(point) for point in ring) + "Z"

    return {
        "vista": f"-6 -6 {WIDTH + 12} {height + 12:.0f}",
        "comuni": {code: "".join(line(ring) for ring in rings) for code, rings in sorted(shapes.items())},
        "enti": enti or {},
        "nomi": [[item.name, *(float(v) for v in place((item.x, item.y)).split(","))] for item in labels],
        "scala": list(brand.SEQUENTIAL),
        "snai": SNAI_COLORS,
        "categorie": list(CATEGORY_COLORS),
        "frasi": frasi.load(),
    }


def add_charts(html: str, geography: dict, labels: list[MapLabel], enti: dict[str, str] | None) -> str:
    """Replace the two images of the atlas page (after `enhance_atlas_html`) with linked drawings."""
    data = json.dumps(drawing(geography, labels, enti), ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    html = _one(html, "</style></head><body>", _CSS + "</style></head><body>")
    html = _one(html, '<div id="graphs" class="media"></div>', _MARKUP)
    # The plain sentence first; the technical notes stay one click away and are always printed.
    html = _one(html, '<p id="indicator-note" class="note"></p><p id="source-note" class="note"></p>'
                      '<p id="editorial-note" class="note"></p>',
                '<p id="frase"></p><p id="source-note" class="note"></p><details id="definizione">'
                '<summary>Definizione e limiti</summary><p id="indicator-note" class="note"></p>'
                '<p id="editorial-note" class="note"></p></details>')
    html = _one(html, "$('indicator-note').textContent=item.description;",
                "frase(item);$('indicator-note').textContent=item.description;")
    html = _one(html, '<script type="application/json" id="data">',
                f'<script type="application/json" id="disegno">{data}</script>'
                '<script type="application/json" id="data">')
    start = html.index("if(item.available){for(const kind of ['map','distribution'])")
    end = html.index("const q=normaliseSearch(", start)
    html = html[:start] + "$('graphs').classList.toggle('hidden',!item.available);if(item.available)disegna(item);\n" + html[end:]
    html = _one(html, "const graphs=$('graphs');graphs.replaceChildren();", "")
    html = _one(html, "function normaliseSearch(", _SCRIPT + "function normaliseSearch(")
    return _one(html, "per l’indicatore selezionato.';}", "per l’indicatore selezionato.';altezza();}")


_CSS = f"""
#lettura{{position:sticky;top:42px;z-index:3;display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 18px;
align-content:start;margin:0 -8px 14px;padding:8px;background:#fff;border-bottom:1px solid {brand.LINE}}}
#lettura strong{{font-size:1.25rem;color:{brand.NAVY}}}#lettura b{{font-size:1.25rem;color:{brand.INK}}}
#lettura span{{color:{brand.MUTED}}}#lettura small{{flex-basis:100%;font-size:.89rem;color:{brand.MUTED}}}
.unione{{margin:0 0 12px}}.unione select{{width:auto;max-width:100%}}
#mappa .fuori{{fill:{OUTSIDE}}}#punti .fuori:not(.on)>*{{opacity:.35}}#rows .fuori:not(.on) td{{color:{brand.MUTED};background:#fff}}
#frase{{font-size:1.1rem;max-width:70ch;margin:8px 0}}#frase span{{color:{brand.MUTED}}}#definizione summary{{cursor:pointer;color:{brand.BLUE};font-size:.95rem}}
@media print{{#frase{{font-size:9.5pt;margin:2px 0;max-width:none}}#definizione summary{{display:none}}#definizione .note,#source-note{{margin:2px 0;font-size:8pt;line-height:1.3}}}}
.vista{{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:28px;align-items:start}}
.vista figure{{margin:0;min-width:0}}#mappa{{display:block;width:100%;height:auto}}
#mappa .c{{stroke:#fff;stroke-width:1.4;stroke-linejoin:round;cursor:pointer}}
#mappa .e{{fill:none;stroke-linejoin:round;stroke-linecap:round;pointer-events:none}}
#mappa text{{font-size:19px;font-weight:600;text-anchor:middle;fill:{brand.INK};stroke:#fff;stroke-width:5px;
stroke-linejoin:round;paint-order:stroke;pointer-events:none}}
.legenda{{margin-top:12px;font-size:.89rem;color:{brand.MUTED}}}.legenda>div{{display:flex;flex-wrap:wrap;gap:4px 18px}}
.scala{{position:relative;height:12px;margin:5px 0 3px;border-radius:2px;print-color-adjust:exact;-webkit-print-color-adjust:exact;
background:linear-gradient(90deg,{",".join(brand.SEQUENTIAL)})}}
.scala i{{position:absolute;top:-4px;width:4px;height:20px;margin-left:-2px;background:{brand.INK};outline:2px solid #fff}}
.legenda .capi{{justify-content:space-between}}
.legenda em{{display:inline-block;width:16px;height:12px;margin-right:6px;vertical-align:-1px;border-radius:2px;
print-color-adjust:exact;-webkit-print-color-adjust:exact}}
.manca{{background:repeating-linear-gradient(135deg,#fff 0 3px,#C9CED6 3px 6px)}}
.punti{{--nome:168px;font-size:13px;line-height:20px;position:relative}}
.punti .r{{display:grid;grid-template-columns:var(--nome) minmax(0,1fr);height:20px;cursor:pointer}}
.punti .r:nth-child(odd){{background:{brand.PALE}}}.punti .n{{white-space:nowrap;padding-left:4px;color:{brand.INK}}}
.punti .t{{position:relative;margin:0 12px}}
.punti .t i{{position:absolute;top:5px;width:10px;height:10px;margin-left:-5px;border-radius:50%;background:{brand.MUTED};
print-color-adjust:exact;-webkit-print-color-adjust:exact}}
.punti .t em{{position:relative;z-index:1;padding-right:4px;background:#fff;font-size:12px;color:{brand.MUTED}}}
.punti .r:nth-child(odd) em{{background:{brand.PALE}}}
.punti .r.on,.punti .r.on em{{background:#DCE8FF}}.punti .r.on{{font-weight:700}}.punti .r.on i{{top:3px;width:14px;height:14px;margin-left:-7px;
background:{brand.BLUE};box-shadow:0 0 0 2px #fff}}
.punti .g{{position:absolute;inset:0 12px 0 calc(var(--nome) + 12px);pointer-events:none}}
.punti .g i{{position:absolute;top:0;bottom:0;width:1px;background:{brand.LINE}}}
.punti .g .m{{width:2px;margin-left:-1px;background:{brand.NAVY}}}
.punti .corpo{{position:relative}}.punti .asse{{position:relative;height:20px;margin:0 12px 0 calc(var(--nome) + 12px);color:{brand.MUTED}}}
.punti .asse span{{position:absolute;transform:translateX(-50%);white-space:nowrap}}
.punti .asse .m{{color:{brand.NAVY};font-weight:700}}
.punti .classi{{height:auto;display:grid;line-height:1.25;padding-bottom:6px;align-items:end}}
.punti .classi span{{position:static;transform:none;white-space:normal;text-align:center;padding:0 3px;overflow-wrap:anywhere}}
.scarica{{margin:16px 0 0;font-size:.89rem;color:{brand.MUTED}}}
#rows tr.on td{{background:#DCE8FF}}#rows tr{{cursor:pointer}}
@media(max-width:780px){{.vista{{grid-template-columns:minmax(0,1fr);gap:22px}}#lettura{{top:66px;}}#lettura strong,#lettura b{{font-size:1.1rem}}
.punti{{--nome:150px;font-size:12.5px}}#mappa text{{display:none}}}}
@media print{{#lettura,.scarica,.unione{{display:none}}.vista{{grid-template-columns:1.1fr 1fr;gap:14px;break-inside:avoid}}
#mappa path{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}.legenda{{font-size:8pt}}
.punti{{--nome:112px;font-size:7.5pt;line-height:3.1mm}}.punti .r{{height:3.1mm;print-color-adjust:exact;-webkit-print-color-adjust:exact}}
.punti .t i{{top:.55mm;width:2mm;height:2mm;margin-left:-1mm}}.punti .asse{{height:3.6mm}}.punti .classi{{height:auto}}}}
"""

_MARKUP = """<div id="graphs"><p class="unione" id="unione"><label for="scelta-unione">Evidenzia un’Unione Montana</label>
<select id="scelta-unione"><option value="">Nessuna</option></select></p><div id="lettura"></div><div class="vista">
<figure><svg id="mappa" role="img"></svg><figcaption class="legenda" id="legenda"></figcaption></figure>
<figure class="punti" id="punti" role="img"></figure></div><p class="scarica" id="scarica"></p></div>"""

# No innerHTML: names, units and categories come from the sources.
_SCRIPT = r"""
const disegno=JSON.parse($('disegno').textContent),NS='http://www.w3.org/2000/svg',mappa=$('mappa'),forme={};
const numero=v=>new Intl.NumberFormat('it-IT',{maximumFractionDigits:2}).format(v);
const el=(tag,cls,content)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(content!==undefined)n.textContent=content;return n};
const svg=(tag,attributes,parent=mappa)=>{const n=document.createElementNS(NS,tag);for(const k in attributes)n.setAttribute(k,attributes[k]);parent.append(n);return n};
mappa.setAttribute('viewBox',disegno.vista);
{const p=svg('pattern',{id:'tratteggio',width:12,height:12,patternUnits:'userSpaceOnUse',patternTransform:'rotate(45)'},svg('defs',{}));
svg('rect',{width:12,height:12,fill:'#fff'},p);svg('rect',{width:6,height:12,fill:'#C9CED6'},p)}
for(const r of data.municipalities){forme[r.code]=svg('path',{class:'c',d:disegno.comuni[r.code],'data-c':r.code})}
const bordo=[svg('path',{class:'e',stroke:'#fff','stroke-width':7}),svg('path',{class:'e',stroke:'__INK__','stroke-width':3.5})];
for(const [n,x,y] of disegno.nomi)svg('text',{x,y}).textContent=n;
const scelto=()=>$('municipality-choice').value;let ora=null;
const conUnita=(v,item)=>(typeof v==='number'?numero(v):v)+(item.unit==='categoria'?'':(item.unit.startsWith('%')?'\u00a0':' ')+item.unit);
function colore(t){const s=disegno.scala,p=t*(s.length-1),i=Math.min(Math.floor(p),s.length-2),h=c=>[1,3,5].map(k=>parseInt(c.slice(k,k+2),16));
const a=h(s[i]),b=h(s[i+1]);return 'rgb('+a.map((x,k)=>Math.round(x+(b[k]-x)*(p-i))).join(',')+')'}
function tacche(lo,hi){const grezzo=(hi-lo)/4,base=10**Math.floor(Math.log10(grezzo)),passo=[1,2,2.5,5,10].find(k=>k*base>=grezzo)*base;
const out=[];for(let k=Math.floor(lo/passo+1e-9);k<=Math.ceil(hi/passo-1e-9);k++)out.push(+(k*passo).toPrecision(12));return out}
function frase(item){const f=disegno.frasi[item.id],p=$('frase');p.replaceChildren();p.classList.toggle('hidden',!f);if(f)p.append(f.misura+' ',el('span','',f.non_dice))}
{const d=$('definizione');let chiusa=false;addEventListener('beforeprint',()=>{chiusa=!d.open;d.open=true});addEventListener('afterprint',()=>{if(chiusa)d.open=false})}
function disegna(item){const valori={};for(const r of data.municipalities)if(r.values[item.id])valori[r.code]=r.values[item.id].value;
const profilo=((data.distribution_policy||{}).chart_profiles||{})[item.id]||{},mancanti=data.municipalities.length-Object.keys(valori).length;
const conteggi=profilo.category_counts||profilo.snai_class_counts,classi=conteggi?Object.keys(conteggi):null;
const nomeClasse=k=>profilo.snai_class_counts?'SNAI '+k:k,coloreClasse=k=>profilo.snai_class_counts?disegno.snai[k]:disegno.categorie[classi.indexOf(k)];
let lo,hi,posto,segni;ora={item,valori,classi,nomeClasse};
if(classi){posto=v=>(classi.indexOf(v)+.5)/classi.length;segni=classi.map(posto)}
else{const n=Object.values(valori);lo=Math.min(...n);hi=Math.max(...n);if(lo===hi){lo-=.5;hi+=.5}
const t=tacche(lo,hi),a=t[0],z=t[t.length-1];posto=v=>(v-a)/(z-a);segni=t;ora.lo=lo;ora.hi=hi;ora.mediana=profilo.median_unweighted_descriptive}
const tinta=v=>classi?coloreClasse(v):colore((v-lo)/(hi-lo));
for(const c in forme)forme[c].setAttribute('fill',c in valori?tinta(valori[c]):'url(#tratteggio)');
const altro=' I valori dei 27 Comuni sono nella tabella seguente.';
mappa.setAttribute('aria-label','Mappa dei 27 Comuni: '+item.name+'.'+altro);$('punti').setAttribute('aria-label','Un punto per Comune: '+item.name+'.'+altro);
const legenda=$('legenda'),voce=(cls,sfondo,t)=>{const s=el('span'),e=el('em',cls);if(sfondo)e.style.background=sfondo;s.append(e,t);return s},voci=el('div');legenda.replaceChildren();
if(classi)for(const k of classi)if(conteggi[k])voci.append(voce('',coloreClasse(k),nomeClasse(k)));
if(!classi){const barra=el('div','scala'),capi=el('div','capi');barra.id='barra';capi.append(el('span','',numero(lo)),el('span','',conUnita(hi,item)));legenda.append(barra,capi)}
if(mancanti)voci.append(voce('manca','','Dato mancante ('+mancanti+')'));const altri=voce('','__OUTSIDE__','Altri Comuni');altri.id='altri';voci.append(altri);legenda.append(voci);
const punti=$('punti'),corpo=el('div','corpo'),righe=el('div'),griglia=el('div','g'),sopra=el('div','asse'),sotto=el('div','asse');
const a100=p=>(p*100).toFixed(2)+'%',segna=(p,cls)=>{const i=el('i',cls);i.style.left=a100(p);griglia.append(i)};
if(classi){sopra.classList.add('classi');sopra.style.gridTemplateColumns='repeat('+classi.length+',minmax(0,1fr))';for(const k of classi){const stretto=classi.length>3,s=el('span','',stretto?k:nomeClasse(k));s.append(el('br'),el('strong','',conteggi[k]+(stretto?'':conteggi[k]===1?' Comune':' Comuni')));sopra.append(s)}segni.forEach(p=>segna(p))}
else{for(const s of segni){segna(posto(s));const n=el('span','',numero(s));n.style.left=a100(posto(s));sotto.append(n)}
if(typeof ora.mediana==='number'){const p=posto(ora.mediana);segna(p,'m');const n=el('span','m','Mediana '+numero(ora.mediana));n.style.left=a100(Math.min(Math.max(p,.2),.8));sopra.append(n)}}
for(const r of data.municipalities){const riga=el('div','r'),t=el('span','t');riga.dataset.c=r.code;if(r.code in valori){const i=el('i');i.style.left=a100(posto(valori[r.code]));if(classi)i.style.background=coloreClasse(valori[r.code]);t.append(i)}else t.append(el('em','','dato mancante'));riga.append(el('span','n',r.name),t);righe.append(riga)}
corpo.append(griglia,righe);punti.replaceChildren(sopra,corpo,sotto);
const scarica=$('scarica');scarica.replaceChildren();for(const [kind,nome] of [['map','Mappa'],['distribution','Grafico']]){scarica.append(nome+' da scaricare: ');for(const f of ['png','svg']){const a=el('a','',f.toUpperCase());a.href='charts/'+item.id+'_'+kind+'.'+f;scarica.append(a,f==='png'?', ':'. ')}}
scarica.append('Nelle immagini scaricate la mappa riporta i nomi solo di alcuni dei Comuni più estesi.')}
function evidenzia(code){const r=data.municipalities.find(t=>t.code===code);
for(const x of document.querySelectorAll('#punti .r'))x.classList.toggle('on',x.dataset.c===code);
for(const x of $('rows').children)x.classList.toggle('on',!!r&&x.id==='comune-'+code);
for(const b of bordo)b.setAttribute('d',r?disegno.comuni[code]:'');
const lettura=$('lettura');lettura.replaceChildren();if(!ora)return;const barra=$('barra');if(barra)barra.replaceChildren();
if(!r){lettura.append(el('span','','Scegli un Comune sulla mappa, nel grafico o nella tabella per leggere il suo valore.'));return}
const v=r.values[ora.item.id],pezzi=[];lettura.append(el('strong','',r.name),el('b','',v?(ora.classi?ora.nomeClasse(v.value):conUnita(v.value,ora.item)):'Dato mancante'));
if(v&&barra){const i=el('i');i.style.left=((v.value-ora.lo)/(ora.hi-ora.lo)*100)+'%';barra.append(i)}
const menu=document.querySelector('#epah-bozza a[href$="comuni.html"]');if(menu){const a=el('a','','Tutti gli indicatori di '+r.name);a.href=menu.getAttribute('href')+'#'+code;lettura.append(a)}
if(disegno.enti[code])pezzi.push(disegno.enti[code].startsWith('Unione')?disegno.enti[code]:'Fuori dalle Unioni Montane');if(v)pezzi.push('Anno: '+v.year);
if(typeof ora.mediana==='number')pezzi.push('Mediana dei Comuni con valore: '+conUnita(ora.mediana,ora.item));if(v&&v.flag)pezzi.push('Da leggere con cautela: vedi la nota nella tabella');
lettura.append(el('small','',pezzi.join('. ')+'.'))}
// One Unione Montana at a time, only on request: the others turn grey, their values stay readable.
const unioni=[...new Set(Object.values(disegno.enti))].filter(e=>e.startsWith('Unione')).sort((a,b)=>a.localeCompare(b,'it-IT')),sceltaUnione=$('scelta-unione');
for(const e of unioni){const o=el('option','',e);o.value=e;sceltaUnione.append(o)}
$('unione').classList.toggle('hidden',!unioni.length);sceltaUnione.addEventListener('change',sfuma);
function sfuma(){const u=sceltaUnione.value,fuori=c=>!!u&&disegno.enti[c]!==u;for(const c in forme)forme[c].classList.toggle('fuori',fuori(c));
for(const x of document.querySelectorAll('#punti .r,#rows tr'))x.classList.toggle('fuori',fuori(codice(x)));const altri=$('altri');if(altri)altri.classList.toggle('hidden',!u)}
// The text above the map keeps the height of its longest version: otherwise the rows would move under the pointer.
function altezza(){sfuma();const n=$('lettura');n.style.minHeight='';let alto=0;for(const r of data.municipalities){evidenzia(r.code);alto=Math.max(alto,n.offsetHeight)}n.style.minHeight=alto+'px';evidenzia(scelto())}
{let largo=innerWidth;addEventListener('resize',()=>{if(innerWidth!==largo){largo=innerWidth;altezza()}})}
const codice=t=>{const x=t.closest('[data-c],#rows tr');return x?x.dataset.c||x.id.replace('comune-',''):''};
for(const zona of [mappa,$('punti'),$('rows')]){zona.addEventListener('pointerover',ev=>{if(ev.pointerType==='mouse')evidenzia(codice(ev.target)||scelto())});
zona.addEventListener('pointerleave',()=>evidenzia(scelto()));
zona.addEventListener('click',ev=>{const c=codice(ev.target);if(!c||String(getSelection()))return;const menu=$('municipality-choice');menu.value=menu.value===c?'':c;
if($('search').value){$('search').value='';draw()}else evidenzia(scelto());
const riga=$('comune-'+c),area=document.querySelector('.tablewrap');if(zona!==$('rows')&&riga&&menu.value)area.scrollTop=riga.offsetTop-area.clientHeight/2})}
""".replace("__INK__", brand.INK).replace("__OUTSIDE__", OUTSIDE)
