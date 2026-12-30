"""Page "Decisioni sugli indicatori" of the atlas (`atlas/decisioni.html`).

Reader: the maintainer who wants to approve, suspend or reject the `epah fonti`
indicators while looking at the dashboard. The site is static (GitHub Pages
from `site/`): it cannot write the register `docs/v0_5_decisioni_indicatori.json`.
So the page only shows, for each discovered `epah fonti` command, the latest
decision, the newest preview and whether its table still matches the data
fingerprint recorded with the decision, and offers two ways to decide:

- three links that open the GitHub form "Decisione su un indicatore"
  (`.github/ISSUE_TEMPLATE/decisione_indicatore.yml`) prefilled through URL
  query parameters named after the form field `id`s;
- the exact `epah decisioni` command to copy and run on the PC, which is the
  only way the register changes.

Each indicator is one row, with a readable name; the rest opens on request.

All the indicators of the atlas (the v0.4 core and, since v0.6, the
open-source indicators approved for it) are shown read-only from
`atlas_data.json`: their status does not change here. Decisions
are technical: no scientific approval, no ranking, no score, no prevalence.
"""
from __future__ import annotations

import ast
import hashlib
import html
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import quote, urlencode

from . import autorizzazioni_enti_v0_6 as autorizzazioni
from . import decisioni_indicatori_v0_5 as decisioni
from . import fonti_registry_v0_5 as fonti_registry
from . import atlas_registry_v0_6 as atlas_registry
from .brand_v0_5 import branded

# Single place for the repository URL used by the HTML outputs.
REPO_URL = "https://github.com/REC-Tools/EPAH-diagnosis"
ISSUE_TEMPLATE = "decisione_indicatore.yml"
ISSUE_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / ".github" / "ISSUE_TEMPLATE" / ISSUE_TEMPLATE
REGISTRY_LABEL = "docs/v0_5_decisioni_indicatori.json"

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-pannello-decisioni-1"
PAGE = "decisioni.html"
MANIFEST = "decisioni.json"
CORE_NOTE = ("Lo stato di questi indicatori viene dalla run: nucleo v0.4 e indicatori da fonti aperte "
             "approvati, in ordine di config/atlas_indicators.json; non si cambia da qui")

# Field ids and dropdown options of the issue form, used when the YAML file is
# not next to the package (installed wheel). The YAML file wins when present.
_FALLBACK_FORM = {
    "ids": ["indicator", "decision", "choice", "items", "atlas", "limits", "who"],
    "options": {"indicator": ["ape-ab", "impianti-termici", "ondate-calore-freddo", "urbanizzazione",
                              "tensione-abitativa", "consumi-elettrici", "patto-sindaci",
                              "decessi-stagionali", "altro"],
                "decision": ["approvato", "respinto", "sospeso"], "atlas": ["sì", "no"]},
}
# (azione del comando, decisione nel registro, testo del pulsante)
ACTIONS = (("approva", "approvato", "Approva"), ("sospendi", "sospeso", "Sospendi"),
           ("respingi", "respinto", "Respingi"))
FINGERPRINT = {
    "uguale": "uguale: la tabella attuale è quella esaminata alla decisione",
    "diversa": "DIVERSA: la tabella attuale non è quella esaminata alla decisione, ricontrollare",
    "non registrata": "non registrata: la decisione non ha un'impronta dei dati",
    "non verificabile": "non verificabile: impronta registrata ma nessuna anteprima disponibile qui",
}


# --- issue form --------------------------------------------------------------------------------------

def _scalar(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


def issue_form(path: Path = ISSUE_TEMPLATE_PATH) -> dict:
    """{"ids": [field ids], "options": {dropdown id: [options]}} read from the issue form YAML.

    A small reader for this one file (no YAML dependency): `- type:` starts an
    element, `id:` names it, `- option` lines under `options:` are the choices.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"ids": list(_FALLBACK_FORM["ids"]),
                "options": {k: list(v) for k, v in _FALLBACK_FORM["options"].items()}}
    ids, options = [], {}
    kind = current = None
    in_options = False
    options_indent = 0
    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if stripped.startswith("- type:"):
            kind, current, in_options = _scalar(stripped[len("- type:"):]), None, False
        elif stripped.startswith("id:") and kind:
            current = _scalar(stripped[3:])
            ids.append(current)
        elif stripped == "options:" and kind == "dropdown" and current:
            in_options, options_indent = True, indent
            options[current] = []
        elif in_options:
            if stripped.startswith("- ") and indent > options_indent:
                options[current].append(_scalar(stripped[2:]))
            elif stripped:
                in_options = False
    return {"ids": ids, "options": options}


def prefill_url(name: str, decision: str, entry: dict | None, form: dict) -> str:
    """Link to the GitHub form with the fields filled: query parameter = field `id`.

    Dropdown values are sent only when they match one of the form's options;
    an indicator missing from the list becomes "altro" (its name stays in the title).
    """
    ids, options = set(form["ids"]), form["options"]
    params = [("template", ISSUE_TEMPLATE), ("title", f"[Decisione] {name}: {decision}")]

    def add(field: str, value: str) -> None:
        if field not in ids or not value:
            return
        if field in options and value not in options[field]:
            return
        params.append((field, value))

    indicator_options = options.get("indicator", [])
    add("indicator", name if name in indicator_options else "altro" if "altro" in indicator_options else "")
    add("decision", decision)
    atlas_allowed = decision == "approvato" and (entry is None or entry["atlante"])
    add("atlas", "sì" if atlas_allowed else "no")
    if entry is not None:
        if decision == "approvato":
            add("choice", entry.get("scelta") or "")
            add("items", " ".join(entry.get("voci_approvate") or []))
        add("limits", "\n".join(entry.get("limiti_aperti") or []))
    return f"{REPO_URL}/issues/new?" + urlencode(params, quote_via=quote, safe="")


def command(action: str, name: str, entry: dict | None = None) -> str:
    """Prepare a PowerShell command without widening the registered approval."""
    text = f'uv run --locked epah decisioni {action} {name} --da "Nome Cognome"'
    if action == "approva" and entry is not None:
        if entry.get("scelta"):
            # Literal PowerShell string, including typographic quote characters.
            choice = re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", entry["scelta"])
            text += f" --scelta '{choice}'"
        if entry.get("voci_approvate"):
            text += " --voci " + " ".join(entry["voci_approvate"])
        if not entry["atlante"]:
            text += " --senza-atlante"
    return text


# --- data -----------------------------------------------------------------------------------------------

def helps(package_dir: Path = fonti_registry.PACKAGE_DIR) -> dict[str, str]:
    """{comando: HELP} of the discovered `epah fonti` modules, read without importing them."""
    found = {}
    for command_name, module in fonti_registry.discovered(package_dir).items():
        text = ""
        tree = ast.parse((package_dir / f"{module}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "HELP" for t in node.targets):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    text = node.value.value
        found[command_name] = text
    return found


def fingerprint(entry: dict | None, preview) -> str:
    """uguale | diversa | non registrata | non verificabile (recorded vs current table SHA-256)."""
    checked = (entry or {}).get("dati_verificati")
    if not checked:
        return "non registrata"
    if preview is None:
        return "non verificabile"
    return "uguale" if checked["tabella_sha256"] == preview.sha256 else "diversa"


def collect(fonti_dir: Path | None, decisions_path: Path) -> tuple[list[dict], bool]:
    """One record per indicator (discovered commands, then names only in the register).

    Raises ValueError if the register is not valid, like the rest of the chain.
    """
    present = decisions_path.is_file()
    entries = decisioni.latest(decisioni.load(decisions_path))
    prefixes = decisioni.indicators()
    texts = {**fonti_registry.BUILTIN_HELP, **{name: text for name, text in helps().items() if text}}
    if fonti_dir is not None and not Path(fonti_dir).is_dir():
        fonti_dir = None
    records = []
    for name in list(prefixes) + sorted(set(entries) - set(prefixes)):
        entry = entries.get(name)
        preview = decisioni.latest_preview(fonti_dir, prefixes.get(name, name)) if fonti_dir else None
        records.append({"name": name, "help": texts.get(name, ""), "known": name in prefixes,
                        "entry": entry, "preview": preview, "fingerprint": fingerprint(entry, preview)})
    return records, present


def core(atlas_dir: Path) -> dict | None:
    """Read-only view of all the atlas indicators from the run's `atlas_data.json` (None if absent)."""
    try:
        payload = json.loads((atlas_dir / "atlas_data.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("indicators"), list):
        return None
    total = payload.get("municipality_count")
    rows = [{"id": str(item.get("id", "")), "name": str(item.get("name", "")),
             "available": item.get("available") is True, "count": item.get("count"),
             "evidence": str(item.get("evidence") or "n.d.")}
            for item in payload["indicators"] if isinstance(item, dict)]
    return {"municipality_count": total if isinstance(total, int) else None, "indicators": rows,
            "synthetic": payload.get("synthetic_fixture") is True}


# --- page -----------------------------------------------------------------------------------------------

def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _decision_block(entry: dict | None) -> str:
    if entry is None:
        return '<p class="state none"><strong>Ultima decisione: nessuna</strong></p>'
    rows = [("Data", entry["data"]), ("Chi", f"{entry['approvato_da']} ({entry['ruolo'] or 'manutentore'})"),
            ("Origine", entry["origine"]), ("Scelta", entry["scelta"] or "nessuna variante"),
            ("Voci ammesse", ", ".join(entry["voci_approvate"]) or "tutte"
             if entry["decisione"] == "approvato" else "nessuna"),
            ("In atlante", "sì" if entry["atlante"] else "no")]
    limits = "".join(f"<li>{_e(text)}</li>" for text in entry["limiti_aperti"]) or "<li>nessuno</li>"
    note = f'<p class="meta">Nota: {_e(entry["note"])}</p>' if entry["note"] else ""
    return (f'<p class="state {_e(entry["decisione"])}"><strong>Ultima decisione: {_e(entry["decisione"])}'
            "</strong></p><dl>" + "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in rows) + "</dl>"
            f"{note}<details><summary>Limiti aperti ({len(entry['limiti_aperti'])})</summary>"
            f"<ul>{limits}</ul></details>")


def _preview_block(record: dict, fonti_given: bool) -> str:
    preview = record["preview"]
    if preview is None:
        text = ("nessuna anteprima completa nelle anteprime di questa run" if fonti_given
                else "anteprime non disponibili in questa pagina (nessuna cartella delle anteprime)")
        body = f"<dd>{_e(text)}</dd>"
    else:
        manifest = preview.manifest
        coverage = manifest.get("coverage") or manifest.get("comuni_presenti") or "n.d."
        body = (f"<dd>{_e(preview.folder.name)} · creata {_e(manifest.get('created_at_utc', 'n.d.'))} · "
                f"copertura {_e(coverage)} Comuni</dd>")
    level = record["fingerprint"]
    css = "diff" if level == "diversa" else "same" if level == "uguale" else "unk"
    return (f"<dl><dt>Ultima anteprima</dt>{body}<dt>Impronta dei dati</dt>"
            f'<dd><span class="fp {css}">{_e(FINGERPRINT[level])}</span></dd></dl>')


# Short form of FINGERPRINT for the row; the full sentence is in the details.
_DATA_STATE = {"uguale": "gli stessi", "diversa": "cambiati", "non registrata": "non registrati",
               "non verificabile": "non verificabili"}


def readable_name(record: dict, names: dict[str, str]) -> str:
    """Atlas names of the approved items, else the command description without technical remarks."""
    items = (record["entry"] or {}).get("voci_approvate") or []
    if items and all(item in names for item in items):
        return "; ".join(names[item] for item in items)
    text = re.sub(r"^[A-Z]\d+(?:-\d+)?(?:/[A-Z]\d+)?(?: candidata)?: ", "", record["help"])
    while (shorter := re.sub(r"\s*\([^()]*\)$", "", text)) != text:
        text = shorter
    text = re.sub(r" per Comune$", "", text) or record["name"]
    return text[0].upper() + text[1:]


def _row(record: dict, names: dict[str, str]) -> str:
    entry = record["entry"]
    state = entry["decisione"] if entry else "nessuna"
    cells = (("Decisione", f'<strong class="tag {_e(state)}">{_e(state)}</strong>'),
             ("Data", _e(entry["data"] if entry else "–")),
             ("Nell'atlante", ("sì" if entry["atlante"] else "no") if entry else "–"),
             ("Dati rispetto alla decisione", _e(_DATA_STATE[record["fingerprint"]]) if entry else "–"))
    return (f'<summary><span class="nome">{_e(readable_name(record, names))}</span>'
            + "".join(f'<span><span class="et">{_e(label)}: </span>{value}</span>' for label, value in cells)
            + "</summary>")


def _card(record: dict, form: dict, fonti_given: bool, names: dict[str, str] | None = None) -> str:
    name, entry = record["name"], record["entry"]
    anchor = "dec-" + re.sub(r"[^a-z0-9-]", "-", name.lower())
    buttons = "".join(
        f'<a class="btn act-{_e(action)}" href="{_e(prefill_url(name, decision, entry, form))}" '
        f'target="_blank" rel="noopener noreferrer">{_e(label)}</a>'
        for action, decision, label in ACTIONS)
    commands = [(f"{name}-mostra", f"uv run --locked epah decisioni mostra {name}", "Prima guardare i dati")]
    commands += [(f"{name}-{action}", command(action, name, entry), label) for action, _, label in ACTIONS]
    pc = "".join(
        f'<div class="cmd"><span class="cmdlabel">{_e(label)}</span><code id="cmd-{_e(cid)}">{_e(text)}</code>'
        f'<button type="button" class="copy" data-target="cmd-{_e(cid)}">Copia</button></div>'
        for cid, text, label in commands)
    absent = "" if record["known"] else ' <span class="meta">(comando assente in questa versione)</span>'
    return (f'<article class="card" id="{_e(anchor)}"><details class="riga">{_row(record, names or {})}<div class="dentro">'
            f'<p class="help">{_e(record["help"] or "Descrizione non disponibile.")} '
            f'<span class="meta">Comando: <code>epah fonti {_e(name)}</code></span>{absent}</p>'
            f"{_decision_block(entry)}{_preview_block(record, fonti_given)}"
            '<div class="actions"><p class="meta">Decidere su GitHub: si apre il modulo "Decisione su un '
            "indicatore\" già compilato, da controllare, completare con chi decide e inviare. "
            "Il registro cambia solo dopo il comando sul PC.</p>"
            f'<div class="buttons">{buttons}</div></div>'
            '<details class="pc"><summary>Oppure dal PC</summary>'
            '<p class="meta">Sostituire "Nome Cognome"; il comando mostra un riepilogo e chiede conferma.</p>'
            f"{pc}</details></div></details></article>")


def _core_section(found: dict | None) -> str:
    head = ('<section class="panel" aria-labelledby="nucleo"><h2 id="nucleo" style="margin-top:0">'
            "Indicatori dell'atlante</h2>"
            f'<p class="lock"><strong>Sola lettura.</strong> {_e(CORE_NOTE)}.</p>')
    if found is None:
        return head + '<p class="meta">Dati dell\'atlante (atlas_data.json) non disponibili per questa run.</p></section>'
    total = found["municipality_count"]
    rows = []
    for item in found["indicators"]:
        count = item["count"] if isinstance(item["count"], int) else "n.d."
        cover = f"{count} su {total} Comuni" if total else f"{count} Comuni"
        rows.append(f'<tr><td class="n">{_e(item["id"])}</td><td>{_e(item["name"])}</td>'
                    f'<td>{"sì" if item["available"] else "no"}</td><td>{_e(cover)}</td>'
                    f"<td><code>{_e(item['evidence'])}</code></td></tr>")
    synthetic = ('<p class="meta"><strong>ESEMPIO SINTETICO:</strong> indicatori e conteggi fittizi.</p>'
                 if found["synthetic"] else "")
    return (head + synthetic + '<details><summary>Mostra la tabella</summary><div class="scroll"><table class="vals"><caption>'
            f'{len(found["indicators"])} indicatori nell\'ordine '
            "dell'atlante (non di valore)</caption><thead><tr><th scope=\"col\">Id</th><th scope=\"col\">Nome</th>"
            '<th scope="col">Disponibile</th><th scope="col">Comuni con valore</th><th scope="col">Evidenza</th>'
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div></details></section>")


@branded
def render_page(records: list[dict], *, registry_present: bool, core_found: dict | None,
                fonti_given: bool, links: dict[str, str], form: dict) -> str:
    decided = sum(1 for r in records if r["entry"] is not None)
    if not registry_present:
        state = "Nessuna decisione registrata: il registro delle decisioni non c'è ancora."
    elif not decided:
        state = "Nessuna decisione registrata nel registro."
    else:
        state = f"{decided} indicatori su {len(records)} hanno una decisione registrata (vale l'ultima)."
    differ = [r["name"] for r in records if r["fingerprint"] == "diversa"]
    warn = (f'<p class="banner">Impronta dei dati diversa per: {_e(", ".join(differ))}. La tabella attuale non '
            "è quella esaminata alla decisione: ricontrollare con <code>epah decisioni mostra</code>.</p>"
            if differ else "")
    names = {item["id"]: item["name"] for item in (core_found or {}).get("indicators", [])}
    cards = "".join(_card(r, form, fonti_given, names) for r in records)
    back = " · ".join(f'<a href="{_e(href)}">{_e(text)}</a>' for text, href in links.items())
    return (_TEMPLATE.replace("__STATE__", _e(state)).replace("__WARN__", warn)
            .replace("__CARDS__", cards).replace("__CORE__", _core_section(core_found))
            .replace("__BACK__", back).replace("__REGISTRY__", _e(REGISTRY_LABEL))
            .replace("__AUTORIZZAZIONI__", autorizzazioni.html_block()))


def _remove_previous(atlas_dir: Path) -> None:
    try:
        old = json.loads((atlas_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(old, dict) and old.get("schema_version") == SCHEMA_VERSION:
        for name in (PAGE, MANIFEST):
            (atlas_dir / name).unlink(missing_ok=True)


def build(atlas_dir: Path, fonti_dir: Path | None, *, decisions_path: Path | None = None,
          comuni_href: str | None = None, integrativi_href: str | None = None,
          form_path: Path = ISSUE_TEMPLATE_PATH) -> Path:
    """Write `atlas/decisioni.html` and `atlas/decisioni.json`; raise ValueError on an invalid register."""
    from .online_previews_v0_5 import DECISIONS_PATH
    decisions_path = decisions_path or DECISIONS_PATH
    records, present = collect(fonti_dir, decisions_path)
    form = issue_form(form_path)
    found = core(atlas_dir)
    links = {"Atlante dei 27 Comuni (tutti gli indicatori approvati)": "index.html"}
    if integrativi_href:
        links["Indicatori da fonti aperte"] = integrativi_href
    if comuni_href:
        links["Dashboard per Comune"] = comuni_href
    page = render_page(records, registry_present=present, core_found=found,
                       fonti_given=fonti_dir is not None and Path(fonti_dir).is_dir(), links=links, form=form)
    indicators = []
    for r in records:
        entry, preview = r["entry"], r["preview"]
        indicators.append({
            "indicatore": r["name"], "descrizione": r["help"], "comando_presente": r["known"],
            "decisione": ({k: entry[k] for k in ("decisione", "data", "approvato_da", "ruolo", "origine", "scelta",
                                                 "voci_approvate", "atlante", "limiti_aperti", "dati_verificati")}
                          if entry else None),
            "anteprima": ({"cartella": preview.folder.name, "creata_utc": preview.manifest.get("created_at_utc"),
                           "copertura": preview.manifest.get("coverage"), "tabella": preview.table,
                           "tabella_sha256": preview.sha256} if preview else None),
            "impronta": r["fingerprint"],
            "modulo_github": {action: prefill_url(r["name"], decision, entry, form)
                              for action, decision, _ in ACTIONS},
            "comandi": {action: command(action, r["name"], entry) for action, _, _ in ACTIONS},
        })
    manifest = {
        "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
        "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
        "core_indicator_slots": len(atlas_registry.core_ids()), "core_changed": False, "page": PAGE,
        "nota": "Decisioni tecniche del manutentore, non approvazione scientifica. La pagina non scrive nel "
                "registro: i pulsanti aprono un modulo GitHub precompilato, il registro cambia con "
                "'epah decisioni' sul PC.",
        "repository": REPO_URL, "modulo_issue": ISSUE_TEMPLATE,
        "registro": REGISTRY_LABEL, "registro_presente": present,
        "registro_sha256": hashlib.sha256(decisions_path.read_bytes()).hexdigest() if present else None,
        "autorizzazioni": autorizzazioni.manifest_entry(),
        "indicatori": indicators,
        "nucleo": ({"fonte": "atlas_data.json", "sola_lettura": True, "nota": CORE_NOTE,
                    "indicatori": found["indicators"]} if found else None),
    }
    with tempfile.TemporaryDirectory(prefix=".decisioni-", dir=atlas_dir) as temp:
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
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; font-src data:">
<title>Decisioni sugli indicatori</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:24px 16px}header h1{margin:0;font-size:1.7rem}header p{margin:4px 0 0;opacity:.9}
main{max-width:1040px;margin:0 auto;padding:16px}h2{font-size:1.25rem;margin:32px 0 6px}h3{font-size:1.05rem;margin:0 0 4px}
.banner{padding:12px 16px;margin:16px 0}
.panel,.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;margin:12px 0}
.meta{font-size:.9rem;margin:4px 0;color:var(--muted)}.help{margin:0 0 8px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:6px 0;font-size:.92rem}dt{font-weight:600}dd{margin:0}
details{margin:8px 0;font-size:.9rem}summary{cursor:pointer;font-weight:600}details ul{margin:6px 0;padding-left:20px}
.state{margin:8px 0 2px}.state strong{display:inline-block;border-radius:4px;padding:2px 8px;background:var(--pale);border:1px solid var(--line)}
.fp{font-weight:600}.fp.diff{background:#FFF6E5;border-left:4px solid var(--warn);padding:1px 6px}.fp.same{color:var(--ink)}
.actions{border-top:1px solid var(--line);margin-top:10px;padding-top:8px}
.buttons{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0}
a.btn{display:inline-block;padding:6px 14px;text-decoration:none;font-weight:600}
main a.btn,main a.btn:visited{color:#fff}
.cmd{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}
.cmdlabel{min-width:150px;font-weight:600}.cmd code{flex:1 1 320px;background:var(--pale);border:1px solid var(--line);border-radius:6px;padding:4px 8px;overflow-wrap:anywhere}
button.copy{padding:4px 12px;font:inherit;cursor:pointer}
.lock{border-left:4px solid var(--accent);padding-left:8px}
.scroll{overflow-x:auto}table.vals{width:100%;font-size:.85rem;margin-top:8px}
table.vals caption{text-align:left;font-size:.85rem;padding:4px 0}
table.vals th,table.vals td{text-align:left;padding:4px 6px;vertical-align:top}td.n{white-space:nowrap}
.elenco{background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.elenco .card{border:0;border-radius:0;border-bottom:1px solid var(--line);padding:0;margin:0}.elenco .card:last-child{border-bottom:0}
.testa,.riga>summary{display:grid;grid-template-columns:minmax(0,1fr) 104px 104px 96px 128px;gap:12px;align-items:center;padding:10px 16px 10px 36px}
.testa{background:var(--pale);font-size:.85rem;font-weight:600;border-bottom:1px solid var(--line);align-items:end}
.riga{margin:0;font-size:.95rem}.riga>summary{position:relative;font-weight:400;list-style:none}.riga>summary::-webkit-details-marker{display:none}
.riga>summary::before{content:"";position:absolute;left:16px;top:18px;width:7px;height:7px;border:solid var(--accent);border-width:0 2px 2px 0;transform:rotate(-45deg)}.riga[open]>summary::before{transform:rotate(45deg)}
.riga>summary:hover,.riga[open]>summary{background:var(--pale)}.nome{font-weight:600}
.tag{font-weight:600}.tag.sospeso,.tag.nessuna{color:var(--muted)}.tag.respinto{text-decoration:line-through}
.et{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.dentro{padding:6px 16px 14px 36px}
@media (max-width:760px){.testa{display:none}.riga>summary{display:flex;flex-wrap:wrap;gap:0 14px;font-size:.9rem;color:var(--muted)}.nome{flex:1 0 100%;font-size:1rem;color:var(--ink)}.et{position:static;clip-path:none}
.dentro{padding-left:16px}.dentro dl{grid-template-columns:minmax(0,1fr)}.dentro dd{margin-bottom:6px;overflow-wrap:anywhere}}
#copied{min-height:1.2em}
@media print{.buttons,.copy,.actions,.pc,.riga>summary::before{display:none}.elenco .card{break-inside:avoid}.testa,.riga>summary{padding-left:8px}}
</style></head><body>
<header><h1>Decisioni sugli indicatori</h1><p>Assistenza tecnica EPAH 26-IT-Unione-TA26 · Sinergie in Canavese · atlante dei 27 Comuni</p></header>
<main>
<p class="banner"><strong>BOZZA TECNICA · dati non validati, non usare per decisioni.</strong> Decisioni tecniche del manutentore, non approvazione scientifica. Nessuna classifica, nessun punteggio, nessuna prevalenza di povertà energetica.</p>
<p class="meta">__STATE__</p>
<details class="panel" id="come-si-decide"><summary>Come si registra una decisione (per chi cura il progetto)</summary>
<p>Questa pagina non scrive nel registro (<code>__REGISTRY__</code>): il sito è statico. I pulsanti <strong>Approva</strong>, <strong>Sospendi</strong> e <strong>Respingi</strong> aprono su GitHub il modulo "Decisione su un indicatore" già compilato, da controllare e inviare. La decisione vale quando il manutentore la registra sul PC con <code>epah decisioni</code> (blocco "Oppure dal PC") e salva il registro nel repository.</p>
</details>
<p class="meta">__BACK__</p>
__WARN__
__AUTORIZZAZIONI__
<section aria-labelledby="nuovi"><h2 id="nuovi">Indicatori da fonti aperte</h2>
<p class="meta">Un indicatore per riga: aprirlo per vedere scelta, limiti e dati esaminati. "Dati rispetto alla decisione" dice se la tabella attuale è ancora quella esaminata.</p>
<div class="elenco"><div class="testa" aria-hidden="true"><span>Indicatore</span><span>Decisione</span><span>Data</span><span>Nell'atlante</span><span>Dati rispetto alla decisione</span></div>
__CARDS__</div>
<p id="copied" class="meta" role="status" aria-live="polite"></p>
</section>
__CORE__
</main>
<script>
(function(){
  // A link to one indicator (#dec-…) opens its row.
  function apri(){var c=location.hash.indexOf('#dec-')===0&&document.getElementById(location.hash.slice(1));if(c)c.querySelector('details').open=true}
  addEventListener('hashchange',apri);apri();
  var status=document.getElementById('copied');
  function say(t){status.textContent=t;}
  function select(el){var r=document.createRange();r.selectNodeContents(el);var s=window.getSelection();s.removeAllRanges();s.addRange(r);}
  function fallback(el){
    select(el);
    var ok=false;try{ok=document.execCommand('copy');}catch(e){ok=false;}
    say(ok?'Comando copiato.':'Copia non disponibile: il comando è selezionato, premere Ctrl+C.');
  }
  document.querySelectorAll('button.copy').forEach(function(b){
    b.addEventListener('click',function(){
      var el=document.getElementById(b.getAttribute('data-target'));if(!el)return;
      var text=el.textContent;
      if(navigator.clipboard&&window.isSecureContext){
        navigator.clipboard.writeText(text).then(function(){say('Comando copiato.');},function(){fallback(el);});
      }else{fallback(el);}
    });
  });
})();
</script>
</body></html>
"""
