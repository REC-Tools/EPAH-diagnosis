"""Readable HTML page of the aggregated counts.

It receives the rows already written to the CSV files, after suppression, and never the
responses: a hidden count cannot reach the page.
"""
from __future__ import annotations

from html import escape

from ..brand_v0_5 import branded
from .disclosure import CELL_MIN, HIDDEN

PAGE_NAME = "conteggi.html"
TOWNS_PER_TABLE = 9  # the tables must fit an A4 landscape sheet


def _table(towns: list[list], questions: dict, cells: dict) -> str:
    span = len(towns) + 1
    head = "".join(f'<th scope="col">{escape(name)}</th>' for _, name, *_ in towns)
    total = "".join(f"<td>{escape(str(n))}</td>" for _, _, n, _ in towns)
    body = [f'<tbody><tr class="total"><th scope="row">Risposte ricevute</th>{total}</tr></tbody>']
    for qid, (text, answers) in questions.items():
        rows = [f'<tr class="question"><th scope="rowgroup" colspan="{span}">{escape(text)}</th></tr>']
        for value, label in answers.items():
            shown = [str(cells[code, qid, value]) for code, *_ in towns]
            rows.append(f'<tr><th scope="row">{escape(label)}</th>' + "".join(
                f'<td{" class=hidden" if s == HIDDEN else ""}>{escape(s)}</td>' for s in shown) + "</tr>")
        body.append("<tbody>" + "".join(rows) + "</tbody>")
    return (f'<div class="wrap" tabindex="0" role="region" aria-label="Conteggi per Comune"><table>'
            f'<thead><tr><th scope="col">Domanda e risposta</th>{head}</tr></thead>{"".join(body)}</table></div>')


@branded
def render(sample: list[list], counts: list[list], *, municipality_min: int, test: bool, area: bool = False) -> str:
    """``sample`` and ``counts`` are the rows written to the CSV files; ``area``: one count for all the towns."""
    questions: dict[str, tuple[str, dict[str, str]]] = {}
    cells = {}
    for code, _, qid, text, value, label, shown, _ in counts:
        questions.setdefault(qid, (text, {}))[1][value] = label
        cells[code, qid, value] = shown
    with_counts = {row[0] for row in counts}
    towns = [row for row in sample if row[0] in with_counts]
    below = [row[1] for row in sample if row[0] not in with_counts]
    if area:  # the first row of the sample is the area
        below = [f"{name}: {n}" for _, name, n, _ in sample[1:]]
    title, note = ((_AREA_TITLE, _AREA_NOTE) if area else (_TOWNS_TITLE, _TOWNS_NOTE))
    tables = "".join(_table(towns[i:i + TOWNS_PER_TABLE], questions, cells)
                     for i in range(0, len(towns), TOWNS_PER_TABLE))
    return (_TEMPLATE
            .replace("__TEST__", '<p class="banner"><strong>PROVA: risposte inventate.</strong> '
                                 "Questi numeri non descrivono il territorio.</p>" if test else "")
            .replace("__HIDDEN__", HIDDEN).replace("__CELL_MIN__", str(CELL_MIN))
            .replace("__SECTION__", title).replace("__SECTION_NOTE__", note)
            .replace("__MIN__", str(municipality_min))
            .replace("__BELOW__", f"<p>{escape(', '.join(below))}.</p>" if below
                     else "<p>Nessuno.</p>")
            .replace("__TABLES__", tables or f"<p>{'L’area non' if area else 'Nessun Comune'} raggiunge {municipality_min} risposte: "
                                             "non ci sono conteggi da mostrare.</p>"))


_TOWNS_TITLE, _TOWNS_NOTE = "Comuni con campione insufficiente", "Meno di __MIN__ risposte: nessun conteggio."
_AREA_TITLE = "Da dove arrivano le risposte"
_AREA_NOTE = ("Risposte ricevute per Comune, senza altri conteggi. Le risposte non si distribuiscono come la popolazione: "
              "i totali dell'area pesano di più i Comuni che hanno risposto di più.")

_TEMPLATE = """<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Questionario famiglie: conteggi</title>
<style>
*{box-sizing:border-box}body{margin:0;font-size:16px;line-height:1.5}
header{padding:24px 16px}header h1{margin:0;font-size:1.7rem}header p{margin:4px 0 0}
main{max-width:1200px;margin:0 auto;padding:16px}h2{font-size:1.25rem;margin:28px 0 6px}
.banner{padding:12px 16px;margin:16px 0}
.wrap{overflow:auto;max-height:85vh;background:#fff;border:1px solid var(--line);border-radius:10px;margin:0 0 20px}
.wrap table{width:100%;border-collapse:separate;border-spacing:0;font-size:.9rem}
th,td{padding:6px 10px;text-align:left;vertical-align:top}
thead th{position:sticky;top:0;z-index:2;background:#fff}
thead th+th,td{text-align:right;font-variant-numeric:tabular-nums}
tbody th[scope=row]{font-weight:400;background:#fff;border-bottom:1px solid var(--line)}
.question th{padding-top:14px;font-weight:700}
.total th[scope=row],.total td{font-weight:700}
td.hidden{color:var(--muted)}
@page{size:A4 landscape;margin:10mm}
@media print{body{font-size:10pt}header{padding:0 0 4px}header h1{font-size:15pt}
main{max-width:none;padding:0}.banner{margin:6px 0;padding:6px 10px}
.wrap{overflow:visible;max-height:none;border:0;margin:0}.wrap+.wrap{break-before:page}
.wrap table{font-size:8.5pt}th,td{padding:2px 6px}thead th{position:static}tbody{break-inside:avoid}}
</style></head><body>
<header><h1>Questionario famiglie: conteggi</h1>
<p>Bozza tecnica, non pubblicare · technical_draft_do_not_publish</p></header>
<main>
__TEST__
<p class="banner"><strong>Conteggi descrittivi, non stime di prevalenza.</strong> Contano le risposte di un
campione auto-selezionato e non rappresentativo. Non vanno usati per graduatorie, punteggi o confronti fra
Comuni.</p>
<h2>Come leggere</h2>
<p>Ogni numero è una quantità di risposte. <strong>__HIDDEN__</strong> significa nascosto per proteggere le
famiglie: meno di __CELL_MIN__ risposte (anche zero), oppure un numero che permetterebbe di ricavarne un altro.
Nelle domande con più risposte possibili la somma può superare le risposte ricevute.
I Comuni sono in ordine di codice ISTAT; quelli sotto i 100 residenti sono riuniti in una voce sola.</p>
<h2>Conteggi</h2>
__TABLES__
<h2>__SECTION__</h2>
<p>__SECTION_NOTE__</p>
__BELOW__
</main>
</body></html>
"""
