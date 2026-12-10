"""Page "Segnali per scegliere i Comuni del questionario" (`atlas/segnali.html`).

Reader: the working group (Unione Montana, CISS, CERS FERVORES) that must choose
the Comuni where the household questionnaire starts (Task 4 of the workplan).
The agreed method is a reading aid, not a score:

- all indicators are used together: the 16 of the atlas and the items of the
  approved open sources (`atlas/integrativi.json`), with no distinction;
- the reading direction (which side is less favourable) comes from the
  catalogue (`config/indicators.json`) and, for the others, from the
  maintainer's register `docs/v0_5_versi_segnali.json`;
- a Comune shows a "segnale" when its value is in the least favourable quarter
  of the Comuni with a value (third quartile for "higher", first quartile for
  "lower", `statistics.quantiles` method "inclusive") or, for categorical
  items, when it is in a category listed in the register;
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
VERSI_PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_5_versi_segnali.json"
VERSI_LABEL = "docs/v0_5_versi_segnali.json"
VERSI_SCHEMA = "0.5-versi-segnali-1"
INTEGRATIVI_MANIFEST = "integrativi.json"
DIRECTIONS = ("higher", "lower", "categoria")
METHOD = ("Il verso di ogni indicatore (da che parte sta il lato meno favorevole) viene dal catalogo "
          "config/indicators.json e, per gli altri, dal registro docs/v0_5_versi_segnali.json. Un Comune ha un "
          "segnale se il suo valore è nel quarto meno favorevole dei Comuni con un valore: pari o superiore al "
          "terzo quartile quando il lato sfavorevole è quello alto, pari o inferiore al primo quartile quando è "
          "quello basso (metodo 'inclusive'); per gli indicatori a categorie, se il Comune è in una categoria "
          "indicata nel registro. Con valori uguali il segnale può riguardare più di un quarto dei Comuni.")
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


def load_versi(path: Path = VERSI_PATH) -> dict:
    """The maintainer's register of reading directions ({} when missing). Invalid entries raise ValueError."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if payload.get("schema_version") != VERSI_SCHEMA:
        raise ValueError(f"{VERSI_LABEL}: schema_version diverso da {VERSI_SCHEMA}")
    versi = payload.get("versi") or {}
    for iid, entry in versi.items():
        verso = entry.get("verso") if isinstance(entry, dict) else None
        if verso not in DIRECTIONS + ("contesto",):
            raise ValueError(f"{VERSI_LABEL}: verso non valido per {iid}: {verso!r}")
        if verso == "categoria" and not entry.get("categorie"):
            raise ValueError(f"{VERSI_LABEL}: {iid} ha verso 'categoria' senza categorie")
    return {"versi": versi, "deciso_da": payload.get("deciso_da", ""), "data": payload.get("data", "")}


def _number(value) -> float | None:
    if isinstance(value, dict):
        value = value.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def series(payload: dict, integrativi: dict | None) -> list[dict]:
    """All indicators as {id, nome, unita, tipo, origine, valori: {code: value}}: atlas first, then open sources."""
    out = []
    for ind in payload.get("indicators", []):
        iid = str(ind.get("id"))
        values = {str(m.get("code")): v for m in payload.get("municipalities", [])
                  if (v := _number(m.get("values", {}).get(iid))) is not None}
        out.append({"id": iid, "nome": str(ind.get("name") or iid), "unita": ind.get("unit") or "",
                    "tipo": "numeric", "origine": "atlante", "valori": values})
    for block in (integrativi or {}).get("indicatori", []):
        for iid, data in (block.get("valori_per_voce") or {}).items():
            raw = data.get("valori") or {}
            if data.get("tipo") == "numeric":
                values = {str(c): v for c, x in raw.items() if (v := _number(x)) is not None}
            else:
                values = {str(c): str(x) for c, x in raw.items() if str(x).strip()}
            out.append({"id": str(iid), "nome": str(data.get("etichetta") or iid), "unita": data.get("unita") or "",
                        "tipo": "numeric" if data.get("tipo") == "numeric" else "categorical",
                        "origine": f"fonte aperta: {block.get('indicatore', '')}", "valori": values})
    return out


def _direction(iid: str, catalog: dict[str, str], versi: dict) -> tuple[str, dict, str]:
    """(direction, register entry, where it comes from); catalogue first, register for the rest."""
    from_catalog = catalog.get(iid, "")
    if from_catalog:
        return from_catalog, {}, "catalogo"
    entry = (versi.get("versi") or {}).get(iid)
    if entry:
        return entry["verso"], entry, "registro dei versi"
    return "", {}, ""


def compute(payload: dict, catalog: dict[str, str], versi: dict | None = None,
            integrativi: dict | None = None) -> dict:
    """Return used/excluded indicators and, per Comune, the signal of each used indicator."""
    versi = versi or {}
    municipalities = sorted(payload.get("municipalities", []), key=lambda m: str(m.get("code", "")))
    used, excluded = [], []
    for s in series(payload, integrativi):
        direction, entry, where = _direction(s["id"], catalog, versi)
        base = {"id": s["id"], "nome": s["nome"], "origine": s["origine"]}
        if direction not in DIRECTIONS:
            reason = (f"verso '{direction}' ({where}): contesto, non indica un lato meno favorevole" if direction
                      else "verso non definito")
            excluded.append({**base, "motivo": reason})
            continue
        if direction == "categoria":
            cats = [str(c) for c in entry.get("categorie", [])]
            used.append({**base, "unita": "", "verso": direction, "fonte_verso": where, "categorie": cats,
                         "soglia": None, "comuni_con_valore": len(s["valori"]), "valori": s["valori"]})
            continue
        numbers = [v for v in s["valori"].values() if isinstance(v, float)]
        if s["tipo"] != "numeric" or len(numbers) < 4:
            excluded.append({**base, "motivo": f"solo {len(numbers)} Comuni con un valore numerico"})
            continue
        if len(set(numbers)) == 1:
            excluded.append({**base, "motivo": "stesso valore per tutti i Comuni: nessuna variazione"})
            continue
        quartiles = statistics.quantiles(numbers, n=4, method="inclusive")
        used.append({**base, "unita": s["unita"], "verso": direction, "fonte_verso": where,
                     "soglia": quartiles[2] if direction == "higher" else quartiles[0],
                     "comuni_con_valore": len(numbers), "valori": s["valori"]})
    rows = []
    for m in municipalities:
        code, cells = str(m.get("code", "")), {}
        for ind in used:
            value = ind["valori"].get(code)
            if value is None:
                cells[ind["id"]] = {"valore": None, "segnale": None}
            elif ind["verso"] == "categoria":
                cells[ind["id"]] = {"valore": value, "segnale": value in ind["categorie"]}
            else:
                hit = value >= ind["soglia"] if ind["verso"] == "higher" else value <= ind["soglia"]
                cells[ind["id"]] = {"valore": value, "segnale": hit}
        rows.append({"codice": code, "comune": str(m.get("name", "")), "celle": cells})
    for ind in used:
        del ind["valori"]
    return {"usati": used, "esclusi": excluded, "comuni": rows}


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _fmt(value) -> str:
    if not isinstance(value, float):
        return str(value)
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _threshold(ind: dict) -> str:
    if ind["verso"] == "categoria":
        return "segnale se: " + ", ".join(ind["categorie"])
    sign = "≥" if ind["verso"] == "higher" else "≤"
    return f"soglia {sign} {_fmt(ind['soglia'])} {ind['unita']}".strip()


@branded
def render_page(result: dict, *, identical: list, links: dict[str, str], validations: list[dict] | None = None) -> str:
    used = result["usati"]
    head = "".join(f'<th scope="col">{_e(i["nome"])}<br><span class="meta">{_e(_threshold(i))}</span></th>'
                   for i in used)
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
             '<p class="banner">Nessun indicatore ha un verso definito: nessun segnale.</p>')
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


def _integrativi(atlas_dir: Path) -> dict | None:
    try:
        payload = json.loads((atlas_dir / INTEGRATIVI_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) and payload.get("status") == STATUS else None


def build(atlas_dir: Path, *, catalog_path: Path = CATALOG_PATH, comuni_href: str | None = None,
          validations_path: Path = convalide.REGISTER_PATH, versi_path: Path = VERSI_PATH) -> Path:
    """Write `atlas/segnali.html` and `atlas/segnali.json` from `atlas_data.json` and `integrativi.json`."""
    payload = json.loads((atlas_dir / "atlas_data.json").read_text(encoding="utf-8"))
    if payload.get("status") != STATUS:
        raise ValueError(f"Lo snapshot deve avere status {STATUS}")
    versi = load_versi(versi_path)
    result = compute(payload, directions(catalog_path), versi, _integrativi(atlas_dir))
    links = {"Atlante dei 27 Comuni": "index.html"}
    if comuni_href:
        links["Dashboard per Comune"] = comuni_href
    validations = convalide.load(validations_path)
    page = render_page(result, identical=payload.get("identical_numeric_series") or [], links=links,
                       validations=validations)
    manifest = {
        "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
        "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
        "no_signal_count": True, "page": PAGE, "nota": NOTE, "metodo": METHOD,
        "catalogo": "config/indicators.json (interpretation_direction)", "registro_versi": VERSI_LABEL,
        "versi_decisi_da": versi.get("deciso_da", ""), "versi_data": versi.get("data", ""),
        "ordine_tabelle": "codice ISTAT",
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
