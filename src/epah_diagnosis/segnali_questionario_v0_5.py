"""Page "Segnali per scegliere i Comuni del questionario" (`atlas/segnali.html`).

Reader: the working group (Unione Montana, CISS, CERS FERVORES) that must choose
the Comuni where the household questionnaire starts (Task 4 of the workplan).
The agreed method is a reading aid, not a score:

- only the indicators of the 16-slot atlas whose catalogue direction
  (`config/indicators.json`, `interpretation_direction`) is "higher" are used:
  for them a higher value is the less favourable side;
- for each of those indicators a Comune shows a "segnale" when its value is in
  the least favourable quarter of the Comuni with a value, i.e. at or above
  the third quartile (`statistics.quantiles`, method "inclusive");
- the table lists the 27 Comuni by ISTAT code, one column per indicator, and
  never adds, counts, weights or orders the signals. Choosing the Comuni is a
  decision of the Unione Montana.

Indicators with a contextual or undefined direction are listed as not used.
A missing value is written "dato mancante", never zero. Outputs stay
`technical_draft_do_not_publish`: no ranking, no composite score, no prevalence.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
import statistics
import tempfile

from . import convalide_enti_v0_5 as convalide
from .brand_v0_5 import branded

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-segnali-questionario-1"
PAGE = "segnali.html"
MANIFEST = "segnali.json"
MISSING = "dato mancante"
CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "indicators.json"
UNFAVOURABLE_HIGH = "higher"
METHOD = ("Per ogni indicatore con verso definito nel catalogo (valore più alto = lato meno favorevole), un "
          "Comune ha un segnale se il suo valore è nel quarto meno favorevole dei Comuni con un valore, cioè "
          "pari o superiore al terzo quartile (metodo 'inclusive'). Con valori uguali il segnale può riguardare "
          "più di un quarto dei Comuni.")
NOTE = ("Strumento di lettura per scegliere i Comuni da cui partire con il questionario. I segnali non si "
        "sommano, non si contano e non formano una graduatoria: la scelta dei Comuni spetta all'Unione Montana. "
        "Gli indicatori descrivono il territorio, non misurano la povertà energetica delle famiglie.")


def directions(catalog_path: Path = CATALOG_PATH) -> dict[str, str]:
    """Map indicator id -> `interpretation_direction` from the catalogue (empty if unreadable)."""
    try:
        payload = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    items = payload if isinstance(payload, list) else payload.get("indicators", [])
    return {str(i["id"]): str(i.get("interpretation_direction") or "")
            for i in items if isinstance(i, dict) and i.get("id")}


def _number(cell) -> float | None:
    value = cell.get("value") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def compute(payload: dict, catalog: dict[str, str]) -> dict:
    """Return used/excluded indicators and, per Comune, the signal of each used indicator."""
    municipalities = sorted(payload.get("municipalities", []), key=lambda m: str(m.get("code", "")))
    used, excluded = [], []
    for ind in payload.get("indicators", []):
        iid, name = str(ind.get("id")), str(ind.get("name") or ind.get("id"))
        direction = catalog.get(iid, "")
        values = [v for m in municipalities if (v := _number(m.get("values", {}).get(iid))) is not None]
        if direction != UNFAVOURABLE_HIGH:
            reason = (f"verso '{direction}' nel catalogo: non indica un lato meno favorevole" if direction
                      else "verso non definito nel catalogo")
            excluded.append({"id": iid, "nome": name, "motivo": reason})
        elif len(values) < 4:
            excluded.append({"id": iid, "nome": name, "motivo": f"solo {len(values)} Comuni con un valore"})
        else:
            q3 = statistics.quantiles(values, n=4, method="inclusive")[2]
            used.append({"id": iid, "nome": name, "unita": ind.get("unit") or "", "soglia": q3,
                         "comuni_con_valore": len(values)})
    rows = []
    for m in municipalities:
        cells = {}
        for ind in used:
            value = _number(m.get("values", {}).get(ind["id"]))
            cells[ind["id"]] = ({"valore": None, "segnale": None} if value is None
                                else {"valore": value, "segnale": value >= ind["soglia"]})
        rows.append({"codice": str(m.get("code", "")), "comune": str(m.get("name", "")), "celle": cells})
    return {"usati": used, "esclusi": excluded, "comuni": rows}


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _fmt(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


@branded
def render_page(result: dict, *, identical: list, links: dict[str, str], validations: list[dict] | None = None) -> str:
    used = result["usati"]
    head = "".join(f'<th scope="col">{_e(i["nome"])}<br><span class="meta">soglia ≥ {_e(_fmt(i["soglia"]))} '
                   f'{_e(i["unita"])}</span></th>' for i in used)
    body = []
    for row in result["comuni"]:
        tds = []
        for ind in used:
            cell = row["celle"][ind["id"]]
            if cell["valore"] is None:
                tds.append(f'<td class="missing">{MISSING}</td>')
            elif cell["segnale"]:
                tds.append(f'<td class="sig"><span aria-hidden="true">●</span> segnale<br>'
                           f'<span class="meta">{_e(_fmt(cell["valore"]))}</span></td>')
            else:
                tds.append(f'<td><span class="meta">{_e(_fmt(cell["valore"]))}</span></td>')
        body.append(f'<tr><th scope="row">{_e(row["comune"])}<br><span class="meta">{_e(row["codice"])}</span></th>'
                    + "".join(tds) + "</tr>")
    excluded = "".join(f"<li>{_e(i['nome'])}: {_e(i['motivo'])}</li>" for i in result["esclusi"])
    same = "".join(f"<li>{_e(' e '.join(pair))}</li>" for pair in identical if isinstance(pair, list))
    same_block = (f"<p class=\"meta\">Serie numericamente identiche nell'atlante (lo stesso segnale compare in "
                  f"entrambe le colonne):</p><ul>{same}</ul>" if same else "")
    table = (f'<div class="wrap"><table><thead><tr><th scope="col">Comune (codice ISTAT)</th>{head}</tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div>' if used else
             '<p class="banner">Nessun indicatore dell\'atlante ha un verso definito nel catalogo: nessun segnale.</p>')
    back = " · ".join(f'<a href="{_e(href)}">{_e(text)}</a>' for text, href in links.items())
    return (_TEMPLATE.replace("__NOTE__", _e(NOTE)).replace("__METHOD__", _e(METHOD))
            .replace("__TABLE__", table).replace("__EXCLUDED__", excluded or "<li>nessuno</li>")
            .replace("__SAME__", same_block).replace("__BACK__", back)
            .replace("__CONVALIDE__", convalide.html_block(validations or [])))


def _remove_previous(atlas_dir: Path) -> None:
    try:
        old = json.loads((atlas_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(old, dict) and old.get("schema_version") == SCHEMA_VERSION:
        for name in (PAGE, MANIFEST):
            (atlas_dir / name).unlink(missing_ok=True)


def build(atlas_dir: Path, *, catalog_path: Path = CATALOG_PATH, comuni_href: str | None = None,
          validations_path: Path = convalide.REGISTER_PATH) -> Path:
    """Write `atlas/segnali.html` and `atlas/segnali.json` from the run's `atlas_data.json`."""
    payload = json.loads((atlas_dir / "atlas_data.json").read_text(encoding="utf-8"))
    if payload.get("status") != STATUS:
        raise ValueError(f"Lo snapshot deve avere status {STATUS}")
    result = compute(payload, directions(catalog_path))
    links = {"Atlante dei 27 Comuni (16 indicatori)": "index.html"}
    if comuni_href:
        links["Dashboard per Comune"] = comuni_href
    validations = convalide.load(validations_path)
    page = render_page(result, identical=payload.get("identical_numeric_series") or [], links=links,
                       validations=validations)
    manifest = {
        "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
        "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
        "no_signal_count": True, "page": PAGE, "nota": NOTE, "metodo": METHOD,
        "catalogo": "config/indicators.json (interpretation_direction)", "ordine_tabelle": "codice ISTAT",
        "convalide": validations, "registro_convalide": convalide.REGISTER_LABEL,
        **result,
    }
    with tempfile.TemporaryDirectory(prefix=".segnali-", dir=atlas_dir) as temp:
        stage = Path(temp)
        (stage / PAGE).write_text(page, encoding="utf-8", newline="\n")
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")
        _remove_previous(atlas_dir)
        for name in (PAGE, MANIFEST):
            if (atlas_dir / name).exists():
                raise FileExistsError(f"{atlas_dir.name}/{name} esiste e non è stato scritto da questa pagina")
        os.replace(stage / MANIFEST, atlas_dir / MANIFEST)
        os.replace(stage / PAGE, atlas_dir / PAGE)
    return atlas_dir / PAGE


_TEMPLATE = r"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Segnali per il questionario</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:24px 16px}header h1{margin:0;font-size:1.7rem}header p{margin:4px 0 0;opacity:.9}
main{max-width:1200px;margin:0 auto;padding:16px}h2{font-size:1.25rem;margin:28px 0 6px}
.banner{padding:12px 16px;margin:16px 0}.meta{font-size:.85rem;color:var(--muted)}
.wrap{overflow-x:auto;background:#fff;border:1px solid var(--line);border-radius:10px}
table{width:100%;font-size:.9rem}th,td{padding:6px 8px;text-align:left;vertical-align:top}
td.sig{background:var(--pale);font-weight:600}td.missing{color:var(--muted);font-style:italic}
footer{max-width:1200px;margin:0 auto;padding:16px;font-size:.9rem}
</style></head><body>
<header><h1>Segnali per scegliere i Comuni del questionario</h1>
<p>Bozza tecnica · technical_draft_do_not_publish</p></header>
<main>
<p class="banner">__NOTE__</p>
__CONVALIDE__
<h2>Metodo</h2><p>__METHOD__</p>
<h2>27 Comuni per codice ISTAT</h2>
__TABLE__
<h2>Indicatori non usati</h2><ul>__EXCLUDED__</ul>
__SAME__
</main>
<footer>__BACK__</footer>
</body></html>
"""
