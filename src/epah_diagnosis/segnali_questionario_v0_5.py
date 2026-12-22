"""Page "Segnali per scegliere i Comuni del questionario" (`atlas/segnali.html`).

Reader: the working group (Unione Montana, CISS, CERS FERVORES) that must choose
the Comuni where the household questionnaire starts (Task 4 of the workplan).
The agreed method is a reading aid, not a score:

- all indicators of the atlas are used together, read from `atlas_data.json`
  only: the v0.4 core and, since v0.6, the open-source indicators approved for
  the atlas (`config/atlas_indicators.json`), with no distinction;
- the reading direction (which side is less favourable) comes from the
  catalogue (`config/indicators.json`) and, for the others, from the
  maintainer's register `docs/v0_5_versi_segnali.json`;
- a Comune shows a "segnale" when its value is in the least favourable quarter
  of the Comuni with a value (third quartile for "higher", first quartile for
  "lower", `statistics.quantiles` method "inclusive") or, for categorical
  items, when it is in a category listed in the register;
- the table lists the 27 Comuni by ISTAT code, one column per indicator, and
  never weights or orders the signals. Since v0.6 a last column counts, for
  each Comune, its signals out of the used indicators with a value, only to
  keep track (maintainer decision, 2026-12-14): it is not a score and does not
  change the order. Choosing the Comuni is a decision of the Unione Montana;
- two indicators with the same values and the same direction (today upper
  secondary school and railway) keep their columns but count as one, and a value
  that its source calls unstable (a share of very few cases) keeps its signal
  with a visible warning (maintainer decisions, 2026-12-22).

Indicators with a contextual or undefined direction are listed as not used.
A missing value is written "dato mancante", never zero. Outputs stay
`technical_draft_do_not_publish`: no ranking, no composite score, no prevalence.

A CSV (`atlas/segnali.csv`, one row per Comune and used indicator, by ISTAT
code) carries the same readings to a spreadsheet, and the page has an A4
landscape print layout with the draft notice on every sheet of the table.
"""
from __future__ import annotations

import csv
import html
import io
import json
import os
import re
from pathlib import Path
import statistics
import tempfile

from . import convalide_enti_v0_5 as convalide
from .brand_v0_5 import branded

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-segnali-questionario-1"
PAGE = "segnali.html"
MANIFEST = "segnali.json"
CSV_FILE = "segnali.csv"
CSV_HEADER = ("codice_istat", "comune", "indicatore_id", "indicatore", "valore", "unita", "periodo", "segnale",
              "criterio", "origine", "stato", "avvertenza")
CSV_STATUS = f"bozza tecnica · {STATUS}"
PRINT_COLUMNS = 7  # indicators per table on an A4 landscape sheet
PRINT_NOTICE = ("BOZZA TECNICA · dati non validati scientificamente · i segnali non si sommano e non formano "
                "una graduatoria · non misurano la povertà energetica delle famiglie")
MISSING = "dato mancante"
UNSTABLE = "⚠ pochi casi"
# The previews write "Meno di 20 gruppi: quota molto instabile." and similar sentences.
_FEW_CASES = re.compile(r"[^.:]*\bmeno di \d+[^.]*", re.IGNORECASE)
CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "indicators.json"
VERSI_PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_5_versi_segnali.json"
VERSI_LABEL = "docs/v0_5_versi_segnali.json"
VERSI_SCHEMA = "0.5-versi-segnali-1"
DIRECTIONS = ("higher", "lower", "categoria")
METHOD = ("Il verso di ogni indicatore (da che parte sta il lato meno favorevole) viene dal catalogo "
          "config/indicators.json e, per gli altri, dal registro docs/v0_5_versi_segnali.json. Un Comune ha un "
          "segnale se il suo valore è nel quarto meno favorevole dei Comuni con un valore: pari o superiore al "
          "terzo quartile quando il lato sfavorevole è quello alto, pari o inferiore al primo quartile quando è "
          "quello basso (metodo 'inclusive'); per gli indicatori a categorie, se il Comune è in una categoria "
          "indicata nel registro. Con valori uguali il segnale può riguardare più di un quarto dei Comuni.")
NOTE = ("Strumento di lettura per scegliere i Comuni da cui partire con il questionario. I segnali non si "
        "pesano, non formano un punteggio e non formano una graduatoria: la scelta dei Comuni spetta all'Unione "
        "Montana. Gli indicatori descrivono il territorio, non misurano la povertà energetica delle famiglie.")
COUNT_HEAD = "Conteggio segnali"
COUNT_NOTE = ("L'ultima colonna conta i segnali di ogni Comune sugli indicatori con un dato, solo per tenere "
              "traccia: non è un punteggio, non ordina i Comuni (la tabella resta per codice ISTAT) e un "
              "conteggio basso con molti dati mancanti non vuol dire una situazione migliore. Due indicatori con "
              "valori identici in tutti i Comuni contano una volta sola.")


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


def _cautions(payload: dict, iid: str) -> dict[str, str]:
    """{code: note} for the values that the source flagged, in the words of the source."""
    cells = ((str(m.get("code")), m.get("values", {}).get(iid)) for m in payload.get("municipalities", []))
    return {code: str(cell["note"]).strip() for code, cell in cells
            if isinstance(cell, dict) and cell.get("flag") is True and cell.get("note")}


def few_cases(caution: str) -> str:
    """The sentence of a caution that says the value rests on very few cases, or ''."""
    found = _FEW_CASES.search(caution)
    return found.group().strip() if found else ""


def series(payload: dict) -> list[dict]:
    """All atlas indicators as {id, nome, unita, tipo, origine, valori: {code: value}}, in atlas order.

    Categorical indicators (unit "categoria") keep their text values; the
    others keep numbers only. Open-source indicators (v0.6) carry their
    `epah fonti` command in "origine".
    """
    out = []
    for ind in payload.get("indicators", []):
        iid = str(ind.get("id"))
        categorical = ind.get("unit") == "categoria" and ind.get("origin") == "fonte_aperta"
        values = {}
        for m in payload.get("municipalities", []):
            raw = m.get("values", {}).get(iid)
            if categorical:
                text = raw.get("value") if isinstance(raw, dict) else None
                if isinstance(text, str) and text.strip():
                    values[str(m.get("code"))] = text
            elif (v := _number(raw)) is not None:
                values[str(m.get("code"))] = v
        command = str(ind.get("command") or "")
        origin = (f"fonte aperta: {command.removeprefix('epah fonti ').strip()}"
                  if ind.get("origin") == "fonte_aperta" else "atlante")
        out.append({"id": iid, "nome": str(ind.get("name") or iid),
                    "unita": "" if categorical else ind.get("unit") or "",
                    "tipo": "categorical" if categorical else "numeric", "origine": origin, "valori": values,
                    "avvertenze": _cautions(payload, iid)})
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


def compute(payload: dict, catalog: dict[str, str], versi: dict | None = None) -> dict:
    """Return used/excluded indicators and, per Comune, the signal of each used indicator."""
    versi = versi or {}
    municipalities = sorted(payload.get("municipalities", []), key=lambda m: str(m.get("code", "")))
    used, excluded = [], []
    for s in series(payload):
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
                         "soglia": None, "comuni_con_valore": len(s["valori"]), "valori": s["valori"],
                         "avvertenze": s["avvertenze"]})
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
                     "comuni_con_valore": len(numbers), "valori": s["valori"], "avvertenze": s["avvertenze"]})
    for index, ind in enumerate(used):
        # Same values, unit and direction as an earlier column: one fact, one signal in the count.
        ind["conta_con"] = next((other["id"] for other in used[:index] if ind["verso"] != "categoria" and all(
            other[key] == ind[key] for key in ("valori", "unita", "verso"))), None)
    once = {ind["id"] for ind in used if ind["conta_con"] is None}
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
            if value is not None and code in ind["avvertenze"]:
                cells[ind["id"]]["avvertenza"] = ind["avvertenze"][code]
        rows.append({"codice": code, "comune": str(m.get("name", "")), "celle": cells,
                     "segnali": sum(1 for i, c in cells.items() if i in once and c["segnale"]),
                     "con_dato": sum(1 for i, c in cells.items() if i in once and c["valore"] is not None)})
    for ind in used:
        del ind["valori"], ind["avvertenze"]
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


def _head(ind: dict, names: dict[str, str]) -> str:
    """Column heading: name, threshold and, for a repeated series, where it is counted."""
    twin = f'<br><span class="meta">conta una volta sola con: {_e(names[ind["conta_con"]])}</span>' if ind["conta_con"] else ""
    return f'<th scope="col">{_e(ind["nome"])}<br><span class="meta">{_e(_threshold(ind))}</span>{twin}</th>'


def _warning(cell: dict) -> str:
    return f'<br><span class="warn">{UNSTABLE}</span>' if few_cases(cell.get("avvertenza", "")) else ""


def _names(result: dict) -> dict[str, str]:
    return {ind["id"]: ind["nome"] for ind in result["usati"]}


def _unstable_block(result: dict) -> str:
    """Every value resting on few cases, with its Comune and the words of the source."""
    items = []
    for ind in result["usati"]:
        towns = [f'{r["comune"]} ({few_cases(cell["avvertenza"])[:1].lower()}{few_cases(cell["avvertenza"])[1:]}'
                 f'{"; dà un segnale" if cell["segnale"] else ""})'
                 for r in result["comuni"] if few_cases((cell := r["celle"][ind["id"]]).get("avvertenza", ""))]
        if towns:
            items.append(f'<li>{_e(ind["nome"])}: {_e(", ".join(towns))}</li>')
    return "".join(items) or "<li>nessuno</li>"


def _safe_cell(text: object) -> str:
    """Text for a spreadsheet cell: never read as a formula (OWASP "CSV injection")."""
    text = str(text)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


def _csv_value(value) -> str:
    """Full value with the Italian decimal comma; numbers stay numbers, negative ones included."""
    if not isinstance(value, float):
        return _safe_cell(value)
    return str(int(value)) if value.is_integer() else repr(value).replace(".", ",")


def csv_text(result: dict, payload: dict) -> str:
    """One row per Comune (by ISTAT code) and used indicator (atlas order). No totals or counts."""
    years = {(str(m.get("code", "")), str(iid)): raw.get("year")
             for m in payload.get("municipalities", [])
             for iid, raw in m.get("values", {}).items() if isinstance(raw, dict)}
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for row in result["comuni"]:
        for ind in result["usati"]:
            cell = row["celle"][ind["id"]]
            if cell["valore"] is None:
                value = period = signal = MISSING
            else:
                value = _csv_value(cell["valore"])
                period = _safe_cell(years.get((row["codice"], ind["id"])) or "non indicato")
                signal = "sì" if cell["segnale"] else "no"
            writer.writerow([_safe_cell(row["codice"]), _safe_cell(row["comune"]), _safe_cell(ind["id"]),
                             _safe_cell(ind["nome"]), value, _safe_cell(ind["unita"]), period, signal,
                             _safe_cell(_threshold(ind)), _safe_cell(ind["origine"]), CSV_STATUS,
                             _safe_cell(cell.get("avvertenza", ""))])
    return out.getvalue()


def _count(row: dict) -> str:
    return f'{row["segnali"]} su {row["con_dato"]}'


def _print_tables(result: dict) -> str:
    """The same table split in blocks of columns that fit a sheet; the notice repeats with each header."""
    used, tables, names = result["usati"], [], _names(result)
    for start in range(0, len(used), PRINT_COLUMNS):
        block = used[start:start + PRINT_COLUMNS]
        last = start + PRINT_COLUMNS >= len(used)
        head = "".join(_head(i, names) for i in block)
        if last:
            head += f'<th scope="col" class="count">{COUNT_HEAD}<br><span class="meta">su indicatori con dato</span></th>'
        body = []
        for row in result["comuni"]:
            tds = []
            for ind in block:
                cell = row["celle"][ind["id"]]
                if cell["valore"] is None:
                    tds.append(f'<td class="missing">{MISSING}</td>')
                elif cell["segnale"]:
                    tds.append(f'<td class="sig">● segnale {_e(_fmt(cell["valore"]))}{_warning(cell)}</td>')
                else:
                    tds.append(f'<td>{_e(_fmt(cell["valore"]))}{_warning(cell)}</td>')
            if last:
                tds.append(f'<td class="count">{_e(_count(row))}</td>')
            body.append(f'<tr><th scope="row">{_e(row["comune"])} <span class="meta">{_e(row["codice"])}</span></th>'
                        + "".join(tds) + "</tr>")
        cols = len(block) + last
        tables.append(f'<table class="print-table"><colgroup><col class="town">{"<col>" * cols}</colgroup><thead><tr><th class="notice" colspan="{cols + 1}">'
                      f'{_e(PRINT_NOTICE)}</th></tr><tr><th scope="col">Comune (codice ISTAT)</th>{head}</tr></thead>'
                      f'<tbody>{"".join(body)}</tbody></table>')
    return f'<div class="print-only">{"".join(tables)}</div>' if tables else ""


def _missing_block(result: dict) -> str:
    """Used indicators for which some Comuni have no value, naming them by ISTAT code order."""
    items = []
    for ind in result["usati"]:
        towns = [f'{r["comune"]} ({r["codice"]})' for r in result["comuni"]
                 if r["celle"][ind["id"]]["valore"] is None]
        if towns:
            items.append(f'<li>{_e(ind["nome"])}: senza valore per {_e(", ".join(towns))}</li>')
    return "".join(items) or "<li>nessuno</li>"


@branded
def render_page(result: dict, *, links: dict[str, str], validations: list[dict] | None = None) -> str:
    used = result["usati"]
    names = _names(result)
    head = "".join(_head(i, names) for i in used)
    head += f'<th scope="col" class="count">{COUNT_HEAD}<br><span class="meta">su indicatori con dato</span></th>'
    body = []
    for row in result["comuni"]:
        tds = []
        for ind in used:
            cell = row["celle"][ind["id"]]
            if cell["valore"] is None:
                tds.append(f'<td class="missing">{MISSING}</td>')
            elif cell["segnale"]:
                tds.append(f'<td class="sig"><span aria-hidden="true">●</span> segnale<br>'
                           f'<span class="meta">{_e(_fmt(cell["valore"]))}</span>{_warning(cell)}</td>')
            else:
                tds.append(f'<td><span class="meta">{_e(_fmt(cell["valore"]))}</span>{_warning(cell)}</td>')
        tds.append(f'<td class="count">{_e(_count(row))}</td>')
        body.append(f'<tr><th scope="row">{_e(row["comune"])}<br><span class="meta">{_e(row["codice"])}</span></th>'
                    + "".join(tds) + "</tr>")
    excluded = "".join(f"<li>{_e(i['nome'])}: {_e(i['motivo'])}</li>" for i in result["esclusi"])
    table = (f'<p class="screen-only"><a href="{CSV_FILE}" download>Scarica la tabella in CSV</a> '
             f'<span class="meta">(per Excel: una riga per Comune e indicatore, ordine per codice ISTAT, '
             f'senza totali)</span></p><p class="meta">{_e(COUNT_NOTE)}</p><div class="wrap" tabindex="0" role="region" aria-label="Tabella dei segnali, scorrevole"><table><thead><tr><th scope="col">Comune (codice ISTAT)</th>{head}</tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div>{_print_tables(result)}' if used else
             '<p class="banner">Nessun indicatore ha un verso definito: nessun segnale.</p>')
    back = " · ".join(f'<a href="{_e(href)}">{_e(text)}</a>' for text, href in links.items())
    return (_TEMPLATE.replace("__NOTE__", _e(NOTE)).replace("__METHOD__", _e(METHOD))
            .replace("__TABLE__", table).replace("__EXCLUDED__", excluded or "<li>nessuno</li>")
            .replace("__MISSING__", _missing_block(result))
            .replace("__UNSTABLE__", _unstable_block(result)).replace("__BACK__", back)
            .replace("__CONVALIDE__", convalide.html_block(validations or [])))


def _remove_previous(atlas_dir: Path) -> None:
    try:
        old = json.loads((atlas_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(old, dict) and old.get("schema_version") == SCHEMA_VERSION:
        # A manifest written before the CSV existed does not own a segnali.csv.
        for name in (PAGE, MANIFEST) + ((CSV_FILE,) if old.get("csv") == CSV_FILE else ()):
            (atlas_dir / name).unlink(missing_ok=True)


def build(atlas_dir: Path, *, catalog_path: Path = CATALOG_PATH, comuni_href: str | None = None,
          validations_path: Path = convalide.REGISTER_PATH, versi_path: Path = VERSI_PATH) -> Path:
    """Write `atlas/segnali.html`, `.csv` and `.json` from `atlas_data.json` (the single source)."""
    payload = json.loads((atlas_dir / "atlas_data.json").read_text(encoding="utf-8"))
    if payload.get("status") != STATUS:
        raise ValueError(f"Lo snapshot deve avere status {STATUS}")
    versi = load_versi(versi_path)
    result = compute(payload, directions(catalog_path), versi)
    links = {"Atlante dei 27 Comuni": "index.html"}
    if comuni_href:
        links["Dashboard per Comune"] = comuni_href
    validations = convalide.load(validations_path)
    page = render_page(result, links=links,
                       validations=validations)
    manifest = {
        "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
        "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
        "no_signal_count": False, "conteggio_segnali": COUNT_NOTE, "page": PAGE, "csv": CSV_FILE, "nota": NOTE, "metodo": METHOD,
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
        (stage / CSV_FILE).write_text(csv_text(result, payload), encoding="utf-8-sig", newline="\n")
        _remove_previous(atlas_dir)
        for name in (PAGE, MANIFEST, CSV_FILE):
            if (atlas_dir / name).exists():
                raise FileExistsError(f"{atlas_dir.name}/{name} esiste e non è stato scritto da questa pagina")
        os.replace(stage / MANIFEST, atlas_dir / MANIFEST)
        os.replace(stage / CSV_FILE, atlas_dir / CSV_FILE)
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
.wrap{overflow:auto;max-height:85vh;background:#fff;border:1px solid var(--line);border-radius:10px}
table{width:100%;font-size:.9rem}th,td{padding:6px 8px;text-align:left;vertical-align:top}
.wrap table{border-collapse:separate;border-spacing:0}.wrap thead th{position:sticky;top:0;z-index:2;background:#fff;min-width:7.5rem;border-bottom:2px solid var(--line)}
.wrap th:first-child{position:sticky;left:0;z-index:1;background:#fff;border-right:2px solid var(--line)}.wrap thead th:first-child{z-index:3}
.warn{font-size:.8rem;font-weight:600;white-space:nowrap}
td.sig{background:var(--pale);font-weight:600}td.missing{color:var(--muted);font-style:italic}
th.count,td.count{border-left:2px solid var(--line);white-space:nowrap}
footer{max-width:1200px;margin:0 auto;padding:16px;font-size:.9rem}
.print-only{display:none}
@page{size:A4 landscape;margin:10mm}
@media print{
body{font-size:10pt;-webkit-print-color-adjust:exact;print-color-adjust:exact}
header{padding:0 0 4px}header h1{font-size:15pt}main{max-width:none;padding:0}h2{font-size:12pt;margin:10px 0 4px;break-after:avoid}
.banner{margin:6px 0;padding:6px 10px}.wrap,.screen-only,footer{display:none}.print-only{display:block}
.print-table{width:100%;table-layout:fixed;font-size:7.5pt;line-height:1.25;break-before:page}
.print-table th,.print-table td{padding:1.5px 4px;border:1px solid #999;overflow-wrap:break-word}
.print-table col.town{width:20%}.print-table .count{white-space:normal}.print-table .meta,.print-table .warn{font-size:7pt}.print-table th.notice{text-align:left;font-size:8pt}
thead{display:table-header-group}tr,li{break-inside:avoid}
#epah-bozza{position:static!important}#epah-bozza a{display:none}
}
</style></head><body>
<header><h1>Segnali per scegliere i Comuni del questionario</h1>
<p>Bozza tecnica · technical_draft_do_not_publish</p></header>
<main>
<p class="banner">__NOTE__</p>
__CONVALIDE__
<h2>Metodo</h2><p>__METHOD__</p>
<h2>27 Comuni per codice ISTAT</h2>
__TABLE__
<section id="non-coperto"><h2>Cosa non è coperto</h2>
<h3>Indicatori non usati</h3><ul>__EXCLUDED__</ul>
<h3>Indicatori usati con dati mancanti</h3><ul>__MISSING__</ul></section>
<section id="pochi-casi"><h2>Valori che poggiano su pochi casi</h2>
<p>Restano in tabella con l'avviso "⚠ pochi casi": con così pochi casi basta uno in più o in meno per cambiare
molto la percentuale, e un segnale può dipendere da questo.</p><ul>__UNSTABLE__</ul></section>
</main>
<footer>__BACK__</footer>
</body></html>
"""
