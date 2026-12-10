"""Atlas page "Indicatori da fonti aperte" (`atlas/integrativi.html`).

Reader: the maintainer and the municipal technicians who open the atlas and
want to see, Comune by Comune, the `epah fonti` indicators the maintainer
approved for the atlas (register `docs/v0_5_decisioni_indicatori.json`,
decision "approvato" with `atlante: true`).

The 16-slot core of the atlas is fixed by the release contract and is not
touched: this is a separate page next to it. For each admitted item of the
newest complete preview in `work/fonti/` the page shows title, source, year,
territorial level, notes and open limits, the approval line, a map of the 27
Comuni and a table of the 27 Comuni ordered by ISTAT code (never by value).
A missing value is written "dato mancante", never zero. No score, no ranking,
no prevalence; outputs stay `technical_draft_do_not_publish`.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace

from . import brand_v0_5 as brand
from . import atlas_registry_v0_6 as atlas_registry
from .brand_v0_5 import branded

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-atlante-integrativi-1"
PAGE = "integrativi.html"
MANIFEST = "integrativi.json"
MAPS_DIR = "integrativi"
MISSING = "dato mancante"
SECTION_NOTE = ("Indicatori da fonti aperte approvati dal manutentore, letti insieme ai 16 indicatori "
                "nella pagina Segnali; non sommare, non confrontare come punteggio.")
LEVEL = "Comune: un valore per ciascuno dei 27 Comuni (salvo note della voce)"

# Machine-readable columns written by the `fonte_*_v0_5.py` commands (extra_columns):
# numerator column(s), denominator column (None = the value itself) and unit.
NUMERIC = {
    "APE_A": (("ape_a4_a1",), "ape_validi", "% dei certificati APE validi"),
    "APE_AB": (("ape_a4_b",), "ape_validi", "% dei certificati APE validi"),
    "CIT01": (("comb_gasolio", "comb_gpl"), "comb_gruppi_totali", "% dei gruppi termici"),
    "CIT02": (("comb_solidi",), "comb_gruppi_totali", "% dei gruppi termici"),
    "CIT03": (("eta_almeno_20_anni_certi",), "eta_gruppi_con_classe", "% dei gruppi termici (valore minimo)"),
    "ondate_calore": (("calore_giorni_anno",), None, "giorni/anno (proiezione)"),
    "ondate_freddo": (("freddo_giorni_anno",), None, "giorni/anno (proiezione)"),
}
# Categorical items with a machine column: column and {code in the column: label}.
CATEGORICAL = {
    "degurba": ("degurba_classe", {"1": "Città (1)", "2": "Piccole città e sobborghi (2)",
                                   "3": "Aree rurali (3)"}),
    "ATA": ("ata_in_elenco", {"1": "Sì (nell'elenco ATA)", "0": "No"}),
}
# Brand colours for categories (never an order of merit); grey + hatch = missing.
CATEGORY_COLORS = (brand.BLUE, brand.AMBER, brand.SKY, brand.NAVY, brand.SEQUENTIAL[0], brand.MUTED)
_NUMBER = re.compile(r"^\s*(?:almeno\s+)?(-?\d{1,3}(?:\.\d{3})+|-?\d+)(?:,(\d+))?\s*(%|[^\W\d_].*)?$")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_number(text: str) -> tuple[float, str] | None:
    """"12,5 %" -> (12.5, "%"); "almeno 30,0 %" -> (30.0, "%"); text or dates -> None."""
    match = _NUMBER.match(text or "")
    if not match:
        return None
    whole = match.group(1).replace(".", "")
    value = float(whole + ("." + match.group(2) if match.group(2) else ""))
    return value, (match.group(3) or "").strip()


def _number(cell: str) -> float | None:
    try:
        return float(cell)
    except (TypeError, ValueError):
        return None


def item_values(item_id: str, rows: list[dict]) -> dict:
    """{"kind": numeric|categorical, "unit", "values": {code: number or category label}}.

    Only Comuni with a displayed value (`<id>_valore` not empty) get a map value:
    a missing value is never a zero.
    """
    present = [row for row in rows if (row.get(f"{item_id}_valore") or "").strip()]
    if item_id in NUMERIC:
        numerators, denominator, unit = NUMERIC[item_id]
        values = {}
        for row in present:
            parts = [_number(row.get(column, "")) for column in numerators]
            base = _number(row.get(denominator, "")) if denominator else 1.0
            if None in parts or base is None or base == 0:
                values = None
                break
            values[row["codice_istat"]] = sum(parts) / base * (100 if denominator else 1)
        if values is not None:
            return {"kind": "numeric", "unit": unit, "values": values, "from": "colonne della tabella"}
    if item_id in CATEGORICAL:
        column, labels = CATEGORICAL[item_id]
        if all(row.get(column, "") in labels for row in present):
            return {"kind": "categorical", "unit": "", "from": "colonne della tabella",
                    "order": list(labels.values()),
                    "values": {row["codice_istat"]: labels[row[column]] for row in present}}
    parsed = {row["codice_istat"]: parse_number(row[f"{item_id}_valore"]) for row in present}
    units = {p[1] for p in parsed.values() if p}
    if parsed and all(parsed.values()) and len(units) == 1:
        return {"kind": "numeric", "unit": units.pop(), "from": "valore mostrato",
                "values": {code: p[0] for code, p in parsed.items()}}
    return {"kind": "categorical", "unit": "", "from": "valore mostrato",
            "values": {row["codice_istat"]: row[f"{item_id}_valore"].strip() for row in present}}


# --- geometries ---------------------------------------------------------------------------------

def _usable(geojson: object) -> bool:
    if not isinstance(geojson, dict) or geojson.get("type") != "FeatureCollection":
        return False
    features = geojson.get("features")
    if not isinstance(features, list) or not features:
        return False
    for feature in features:
        props = (feature or {}).get("properties") or {}
        code = props.get("municipality_code")
        if not (isinstance(code, str) and re.fullmatch(r"\d{6}", code)):
            return False
        if not isinstance(props.get("municipality"), str):
            return False
        if ((feature.get("geometry") or {}).get("type")) not in {"Polygon", "MultiPolygon"}:
            return False
    return True


def resolve_boundaries(run_dir: Path | None, root: Path | None = None) -> tuple[dict, str] | None:
    """Municipal polygons already used by the run, then the repository fallbacks.

    Order: `inputs/municipality_profile.geojson` of the run (synthetic example),
    the pilot bundle named in the run's `run.json` (the same polygons as the
    atlas maps), `data/geography/municipalities_2026.geojson`,
    `work/dati-reali/pilota/municipality_profile.geojson`. The label never
    contains a path of the PC.
    """
    root = root or Path(__file__).resolve().parents[2]
    candidates: list[tuple[Path, str]] = []
    if run_dir is not None:
        candidates.append((run_dir / "inputs" / "municipality_profile.geojson",
                           "confini comunali dei dati della run (inputs/municipality_profile.geojson)"))
        try:
            plan = json.loads((run_dir / "run.json").read_text(encoding="utf-8")).get("plan") or {}
            bundle = (plan.get("inputs") or {}).get("bundle")
        except (OSError, ValueError, AttributeError):
            bundle = None
        if isinstance(bundle, str) and bundle:
            candidates.append((Path(bundle) / "municipality_profile.geojson",
                               "confini comunali del bundle pilota usato dalla run, gli stessi delle "
                               "mappe dell'atlante (municipality_profile.geojson)"))
    candidates += [(root / "data" / "geography" / "municipalities_2026.geojson",
                    "confini comunali ISTAT 2026 (data/geography/municipalities_2026.geojson)"),
                   (root / "work" / "dati-reali" / "pilota" / "municipality_profile.geojson",
                    "confini comunali del bundle pilota locale (work/dati-reali/pilota/municipality_profile.geojson)")]
    for path, label in candidates:
        try:
            geojson = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _usable(geojson):
            return geojson, label
    return None


# --- maps ---------------------------------------------------------------------------------------

def _render_numeric(geojson: dict, title: str, unit: str, source: str, values: dict, output: Path) -> None:
    from .thematic_map_labels_v0_4 import render_thematic_map, select_map_labels
    metric = SimpleNamespace(category="numeric", name=title, unit=unit, source=source)
    observations = {code: {"value": value} for code, value in values.items()}
    render_thematic_map(geojson, metric, observations, output, "png", select_map_labels(geojson))


def _render_categorical(geojson: dict, title: str, values: dict, output: Path,
                        order: list | None = None) -> None:
    from .cartography import render_thematic_map
    present = set(values.values())
    order = [label for label in (order or []) if label in present] or list(
        dict.fromkeys(values[c] for c in sorted(values)))
    colors = {label: CATEGORY_COLORS[i] for i, label in enumerate(order)}
    missing = sum(1 for f in geojson["features"] if f["properties"]["municipality_code"] not in values)
    labels = {label: label for label in order}
    if missing:
        colors["__mancante__"] = brand.MISSING
        labels["__mancante__"] = f"Dato mancante ({missing})"
    keys = {label: f"c{i}" for i, label in enumerate(colors)}
    features = [{**f, "properties": {**f["properties"], "_categoria": keys[
        values.get(f["properties"]["municipality_code"], "__mancante__")]}} for f in geojson["features"]]
    render_thematic_map({**geojson, "features": features}, "_categoria", title, "", output,
                        category_colors={keys[k]: v for k, v in colors.items()},
                        category_labels={keys[k]: v for k, v in labels.items()},
                        footer="BOZZA TECNICA · indicatore da fonte aperta · colori = categorie, non priorità")


def render_map(geojson: dict, title: str, data: dict, source: str, output: Path) -> None:
    """Draw one PNG map with the existing atlas renderers and the brand palette."""
    if data["kind"] == "numeric":
        _render_numeric(geojson, title, data["unit"], source, data["values"], output)
    else:
        _render_categorical(geojson, title, data["values"], output, data.get("order"))


# --- collection ---------------------------------------------------------------------------------

def _limits(entry: dict, item: dict) -> list[str]:
    notes = [text for text in (item.get("note", ""),) if text]
    notes += list(entry.get("limiti_aperti") or [])
    if entry.get("note"):
        notes.append("Nota della decisione: " + entry["note"])
    return notes


def collect(fonti_dir: Path | None, decisions_path: Path) -> tuple[list[dict], list[dict]]:
    """Applicable indicators (decision, preview, admitted items) and the approved ones left out."""
    from . import decisioni_indicatori_v0_5 as decisioni
    if fonti_dir is None or not Path(fonti_dir).is_dir():
        fonti_dir = None
    entries = decisioni.latest(decisioni.load(decisions_path))
    prefixes = decisioni.indicators()
    chosen, skipped = [], []
    for name in sorted(entries):
        entry = entries[name]
        if entry["decisione"] != "approvato" or entry["atlante"] is not True:
            continue
        prefix = prefixes.get(name, name)
        preview = decisioni.latest_preview(fonti_dir, prefix) if fonti_dir else None
        block = preview.manifest.get("preview") if preview else None
        items = [i for i in (block or {}).get("items", []) if isinstance(i, dict) and i.get("id")]
        if entry["voci_approvate"]:
            items = [i for i in items if i["id"] in entry["voci_approvate"]]
        if preview is None or not isinstance(block, dict) or not items:
            skipped.append({"indicatore": name, "motivo": "nessuna anteprima completa con voci in work/fonti"})
            continue
        chosen.append({"name": name, "prefix": prefix, "entry": entry, "preview": preview,
                       "block": block, "items": items})
    return chosen, skipped


# --- page ---------------------------------------------------------------------------------------

def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _table(item_id: str, rows: list[dict]) -> str:
    body = []
    for row in sorted(rows, key=lambda r: r["codice_istat"]):
        value = (row.get(f"{item_id}_valore") or "").strip()
        flag = row.get(f"{item_id}_segnala") == "True"
        note = (row.get(f"{item_id}_nota") or "").strip()
        if flag and value:
            note = ("Da controllare. " + note).strip()
        cell = (f'<td class="v">{_e(value)}</td>' if value
                else f'<td class="v"><span class="missing">{MISSING}</span></td>')
        body.append(f"<tr><td class=\"n\">{_e(row['codice_istat'])}</td><td>{_e(row.get('comune', ''))}</td>"
                    f"{cell}<td>{_e(row.get(f'{item_id}_dettaglio', ''))}</td>"
                    f"<td>{_e(row.get(f'{item_id}_anno', ''))}</td><td>{_e(note)}</td></tr>")
    return ('<div class="scroll"><table class="vals"><caption>27 Comuni in ordine di codice ISTAT '
            "(non di valore)</caption><thead><tr><th scope=\"col\">Codice ISTAT</th><th scope=\"col\">Comune</th>"
            '<th scope="col">Valore</th><th scope="col">Dettaglio</th><th scope="col">Anno</th>'
            '<th scope="col">Nota</th></tr></thead><tbody>' + "".join(body) + "</tbody></table></div>")


def _verified_note(entry: dict, preview) -> str:
    checked = entry.get("dati_verificati")
    if not checked:
        return "Impronta dei dati non ancora registrata nel registro (epah decisioni approva sul PC)."
    if checked["tabella_sha256"] == preview.sha256:
        return f"Tabella identica a quella esaminata all'approvazione ({checked['cartella']})."
    return (f"ATTENZIONE: la tabella mostrata ({preview.folder.name}) è diversa da quella esaminata "
            f"all'approvazione ({checked['cartella']}): ricontrollare con 'epah decisioni mostra'.")


@branded
def render_page(sections: list[dict], *, boundaries_label: str | None, links: dict[str, str]) -> str:
    nav = "".join(f'<li><a href="#{_e(s["anchor"])}">{_e(s["label"])}</a></li>'
                  for section in sections for s in section["cards"])
    if boundaries_label:
        geo = f"Mappe disegnate sui {_e(boundaries_label)}."
    else:
        geo = ("Geometrie comunali non disponibili per questa run: la sezione mostra solo le tabelle. "
               "Le mappe compaiono quando la run ha i confini dei 27 Comuni.")
    parts = []
    for section in sections:
        parts.append(f'<section class="indicator" aria-labelledby="{_e(section["anchor"])}">'
                     f'<h2 id="{_e(section["anchor"])}">{_e(section["title"])}</h2>'
                     f'<p class="meta">Comando: <code>epah fonti {_e(section["name"])}</code> · '
                     f'anteprima {_e(section["folder"])} · {_e(section["verified"])}</p>')
        for card in section["cards"]:
            limits = "".join(f"<li>{_e(text)}</li>" for text in card["limits"])
            if card["map"]:
                figure = (f'<figure><img src="{_e(card["map"])}" width="760" alt="{_e(card["alt"])}">'
                          f'<figcaption>{_e(card["caption"])}</figcaption></figure>')
            else:
                figure = f'<p class="meta nomap">{_e(card["nomap"])}</p>'
            parts.append(
                f'<article class="card" id="{_e(card["anchor"])}"><h3>{_e(card["label"])}</h3>'
                f'<dl><dt>Fonte</dt><dd>{_e(card["source"])}</dd><dt>Anno</dt><dd>{_e(card["year"] or "n.d.")}</dd>'
                f'<dt>Livello territoriale</dt><dd>{_e(LEVEL)}</dd>'
                f'<dt>Copertura</dt><dd>{card["present"]} Comuni con valore su {card["total"]}; '
                f'{card["total"] - card["present"]} con {MISSING}</dd></dl>'
                f'<p class="approval">{_e(card["approval"])}</p>'
                f'<details open><summary>Nota e limiti</summary><ul>{limits}</ul></details>'
                f'{figure}{card["table"]}</article>')
        parts.append("</section>")
    back = " · ".join(f'<a href="{_e(href)}">{_e(text)}</a>' for text, href in links.items())
    return _TEMPLATE.replace("__NAV__", nav).replace("__GEO__", geo).replace(
        "__BACK__", back).replace("__SECTIONS__", "".join(parts)).replace(
        "__NOTE__", _e(SECTION_NOTE)).replace("__MISSING__", brand.MISSING).replace(
        "__AMBER__", brand.AMBER)


def _remove_previous(atlas_dir: Path) -> None:
    """Remove a section written earlier by this module (recognised by its manifest)."""
    try:
        old = json.loads((atlas_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(old, dict) or old.get("schema_version") != SCHEMA_VERSION:
        return
    for name in (PAGE, MANIFEST):
        (atlas_dir / name).unlink(missing_ok=True)
    shutil.rmtree(atlas_dir / MAPS_DIR, ignore_errors=True)


def build(atlas_dir: Path, fonti_dir: Path | None, *, decisions_path: Path | None = None,
          boundaries: dict | None = None, boundaries_label: str = "",
          comuni_href: str | None = None, decisioni_href: str | None = None, draw=None) -> Path | None:
    """Write `atlas/integrativi.html`, `atlas/integrativi.json` and the maps; None if nothing applies.

    ``boundaries`` is a GeoJSON FeatureCollection of the 27 Comuni (property
    `municipality_code`) or None for tables only; ``boundaries_label`` names it
    on the page. ``draw`` replaces `render_map` (tests).
    """
    from .online_previews_v0_5 import DECISIONS_PATH
    decisions_path = decisions_path or DECISIONS_PATH
    draw = draw or render_map
    chosen, skipped = collect(fonti_dir, decisions_path)
    if not chosen:
        _remove_previous(atlas_dir)
        return None
    from .decisioni_indicatori_v0_5 import approval_label
    if boundaries is not None and not _usable(boundaries):
        boundaries = None
    geo_codes = ({f["properties"]["municipality_code"] for f in boundaries["features"]}
                 if boundaries else set())
    sections, indicators = [], []
    with tempfile.TemporaryDirectory(prefix=".integrativi-", dir=atlas_dir) as temp:
        stage = Path(temp)
        (stage / MAPS_DIR).mkdir()
        any_map = False
        for found in chosen:
            preview, block, entry = found["preview"], found["block"], found["entry"]
            rows = sorted(preview.rows(), key=lambda r: r["codice_istat"])
            codes = {row["codice_istat"] for row in rows}
            source, year = str(block.get("source") or found["name"]), str(block.get("year") or "")
            anchor = "ind-" + re.sub(r"[^a-z0-9-]", "-", found["name"].lower())
            cards, maps, item_data = [], {}, {}
            for item in found["items"]:
                item_id = item["id"]
                label = item.get("label") or item_id
                data = item_values(item_id, rows)
                item_data[item_id] = {"etichetta": label, "tipo": data["kind"], "unita": data["unit"],
                                      "valori": data["values"]}
                present = sum(1 for r in rows if (r.get(f"{item_id}_valore") or "").strip())
                card = {"anchor": f"{anchor}-{re.sub(r'[^A-Za-z0-9_-]', '-', item_id)}", "label": label,
                        "source": source, "year": year, "approval": approval_label(entry),
                        "limits": _limits(entry, item), "present": present, "total": len(rows),
                        "table": _table(item_id, rows), "map": None, "nomap": ""}
                distinct = set(data["values"].values())
                if not boundaries:
                    card["nomap"] = "Mappa non disponibile: geometrie comunali assenti. Valori nella tabella."
                elif geo_codes != codes:
                    card["nomap"] = ("Mappa non disponibile: i confini disponibili non corrispondono ai Comuni "
                                     "della tabella. Valori nella tabella.")
                elif not data["values"]:
                    card["nomap"] = f"Mappa non disegnata: {MISSING} per tutti i Comuni."
                elif data["kind"] == "categorical" and len(distinct) > len(CATEGORY_COLORS):
                    card["nomap"] = (f"Mappa non disegnata: {len(distinct)} valori diversi, troppi per una "
                                     "legenda leggibile. Valori nella tabella.")
                else:
                    name = re.sub(r"[^A-Za-z0-9_-]", "-", f"{found['prefix']}-{item_id}") + ".png"
                    draw(boundaries, label, data, source, stage / MAPS_DIR / name)
                    card["map"] = f"{MAPS_DIR}/{name}"
                    any_map = True
                    kind = ("scala di blu, dal chiaro (valori bassi) allo scuro (valori alti)"
                            if data["kind"] == "numeric" else "colori per categoria, non per priorità")
                    unit = f" Unità: {data['unit']}." if data["unit"] else ""
                    card["caption"] = (f"Mappa dei 27 Comuni: {kind}; grigio tratteggiato o grigio = "
                                       f"{MISSING}.{unit} Non è una classifica.")
                    card["alt"] = (f"Mappa dei 27 Comuni per {label}. {present} Comuni con valore; "
                                   "tutti i valori sono nella tabella sotto, in ordine di codice ISTAT.")
                    maps[item_id] = {"file": card["map"], "sha256": _sha(stage / MAPS_DIR / name),
                                     "tipo": "numerica" if data["kind"] == "numeric" else "categoriale",
                                     "valori_da": data["from"]}
                cards.append(card)
            sections.append({"anchor": anchor, "name": found["name"], "title": f"{found['name']} · {source}",
                             "folder": preview.folder.name, "verified": _verified_note(entry, preview),
                             "cards": cards})
            checked = entry.get("dati_verificati")
            indicators.append({
                "indicatore": found["name"], "prefisso": found["prefix"], "cartella": preview.folder.name,
                "tabella": preview.table, "tabella_sha256": preview.sha256,
                "copertura": preview.manifest.get("coverage"),
                "voci": [i["id"] for i in found["items"]], "mappe": maps, "valori_per_voce": item_data,
                "dati_verificati_coincidono": (checked["tabella_sha256"] == preview.sha256) if checked else None,
                "decisione": {k: entry[k] for k in ("decisione", "scelta", "voci_approvate", "atlante", "ruolo",
                                                    "data", "origine", "dati_verificati", "limiti_aperti")},
            })
        links = {"Atlante dei 27 Comuni (16 indicatori)": "index.html"}
        if comuni_href:
            links["Dashboard per Comune"] = comuni_href
        if decisioni_href:
            links["Decisioni sugli indicatori"] = decisioni_href
        page = render_page(sections, boundaries_label=boundaries_label if (boundaries and any_map) else None,
                           links=links)
        (stage / PAGE).write_text(page, encoding="utf-8", newline="\n")
        manifest = {
            "schema_version": SCHEMA_VERSION, "status": STATUS, "publication_allowed": False,
            "scientific_approval": False, "no_ranking": True, "no_composite_score": True,
            "core_indicator_slots": len(atlas_registry.core_ids()), "core_changed": False, "page": PAGE,
            "nota": SECTION_NOTE, "ordine_tabelle": "codice ISTAT, mai per valore",
            "confini": boundaries_label if (boundaries and any_map) else None,
            "registro": "docs/v0_5_decisioni_indicatori.json",
            "registro_sha256": _sha(decisions_path) if decisions_path.is_file() else None,
            "indicatori": indicators,
            "decisioni_applicate": [{"indicatore": i["indicatore"], "decisione": "approvato", "atlante": True,
                                     "data": i["decisione"]["data"], "voci": i["voci"]} for i in indicators],
            "decisioni_senza_anteprima": skipped,
        }
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")
        _remove_previous(atlas_dir)
        for name in (PAGE, MANIFEST):
            if (atlas_dir / name).exists():
                raise FileExistsError(f"{atlas_dir.name}/{name} esiste e non è stato scritto da questa sezione")
        if any_map:
            os.replace(stage / MAPS_DIR, atlas_dir / MAPS_DIR)
        os.replace(stage / MANIFEST, atlas_dir / MANIFEST)
        os.replace(stage / PAGE, atlas_dir / PAGE)
    return atlas_dir / PAGE


_TEMPLATE = r"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Indicatori da fonti aperte</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:24px 16px}header h1{margin:0;font-size:1.7rem}header p{margin:4px 0 0;opacity:.9}
main{max-width:1040px;margin:0 auto;padding:16px}h2{font-size:1.25rem;margin:32px 0 6px}h3{font-size:1.05rem;margin:0 0 8px}
.banner{padding:12px 16px;margin:16px 0}
.panel,.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;margin:12px 0}
.meta{font-size:.9rem;margin:4px 0}.approval{font-weight:600;margin:8px 0}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:0;font-size:.92rem}dt{font-weight:600}dd{margin:0}
details{margin:8px 0;font-size:.9rem}summary{cursor:pointer;font-weight:600}details ul{margin:6px 0;padding-left:20px}
figure{margin:12px 0}figure img{display:block;max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px}
figcaption,.meta{color:var(--muted)}figcaption{font-size:.85rem;margin-top:4px}
.scroll{overflow-x:auto}table.vals{width:100%;font-size:.85rem;margin-top:8px}
table.vals caption{text-align:left;font-size:.85rem;padding:4px 0}
table.vals th,table.vals td{text-align:left;padding:4px 6px;vertical-align:top}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
td.v{white-space:nowrap;font-weight:600}.missing{font-weight:600;background:__MISSING__;border-radius:4px;padding:1px 6px}
.nomap{border-left:4px solid __AMBER__;padding-left:8px}
nav ul{columns:2 260px;margin:6px 0;padding-left:20px}
@media print{.scroll{overflow:visible}details{display:block}}
</style></head><body>
<header><h1>Indicatori da fonti aperte</h1><p>EPAH Technical Assistance · Sinergie in Canavese · sezione dell'atlante dei 27 Comuni · uso interno tecnico</p></header>
<main>
<p class="banner"><strong>BOZZA TECNICA — NON PUBBLICARE.</strong> __NOTE__ Nessuna classifica, nessun punteggio, nessuna prevalenza di povertà energetica. Un dato mancante non vale zero.</p>
<section class="panel"><h2 style="margin-top:0">Che cosa contiene</h2>
<p>Gli indicatori delle nuove fonti (<code>epah fonti</code>) che il manutentore ha approvato per l'atlante nel registro delle decisioni. Ogni voce ha una mappa e una tabella dei 27 Comuni in ordine di codice ISTAT. Il nucleo dell'atlante resta di 16 indicatori e non cambia.</p>
<p class="meta">__GEO__</p>
<p class="meta">__BACK__</p>
<nav aria-label="Voci della sezione"><ul>__NAV__</ul></nav></section>
__SECTIONS__
</main></body></html>
"""
