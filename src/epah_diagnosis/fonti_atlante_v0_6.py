"""Open-source indicators of `config/atlas_indicators.json` inside the atlas (v0.6, "atlante unico").

Reader: the maintainer and the municipal technicians. Since the decision of
2026-12-10 the atlas has no fixed 16 slots: after the v0.4 core it carries,
in registry order, every open-source indicator (`epah fonti NOME`) that the
maintainer approved for the atlas (`docs/v0_5_decisioni_indicatori.json`,
decision "approvato" with atlante "sì") and whose newest complete preview in
`work/fonti/` is the one examined at approval (SHA-256 fingerprint
`dati_verificati`; when no fingerprint is registered yet the indicator enters
with a plain-language warning in its description, and the atlas build tells the
maintainer on the console which command records it: `fingerprint_reminder`).

An indicator of the registry without such a preview does NOT enter the atlas:
it is listed with the reason as "non acquisito" in the atlas manifest. Values
are read from the preview exactly as the former page `atlas/integrativi.html`
did (`item_values`): a missing value stays absent, never zero. No score, no
ranking, no prevalence; outputs stay `technical_draft_do_not_publish`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from . import atlas_registry_v0_6 as atlas_registry
from . import brand_v0_5 as brand
from . import pochi_casi_v0_6

STATUS = "technical_draft_do_not_publish"
COMMAND_PREFIX = "epah fonti "
EVIDENCE = "technical_open_source_approved_unreviewed"
CATEGORY_UNIT = "categoria"
# Public text (municipal technicians, EPAH reviewers): no operator instructions here.
UNVERIFIED_WARNING = (" Attenzione: non è ancora stato verificato che i dati mostrati siano gli stessi "
                      "esaminati al momento dell'approvazione.")

# Machine-readable columns written by the `fonte_*_v0_5.py` commands (extra_columns):
# numerator column(s), denominator column (None = the value itself) and unit.
NUMERIC = {
    "APE_A": (("ape_a4_a1",), "ape_validi", "% dei certificati APE validi"),
    "APE_AB": (("ape_a4_b",), "ape_validi", "% dei certificati APE validi"),
    "CIT01": (("comb_gasolio", "comb_gpl"), "comb_gruppi_totali", "% dei gruppi termici"),
    "CIT02": (("comb_solidi",), "comb_gruppi_totali", "% dei gruppi termici"),
    "CIT03": (("eta_almeno_20_anni_certi",), "eta_gruppi_con_classe", "% dei gruppi termici (valore minimo)"),
    "ondate_calore": (("calore_giorni_anno",), None, "giorni/anno (proiezione)"),
    "reddito_medio": (("reddito_medio_euro",), None, "€ per contribuente"),
    "quota_reddito_pensione": (("pensione_ammontare_euro",), "reddito_complessivo_ammontare_euro",
                               "% del reddito complessivo"),
    "quota_affitto": (("famiglie_affitto",), "famiglie_totali", "% delle famiglie (2021)"),
    "quota_80_piu": (("residenti_80_piu",), "popolazione_totale", "% dei residenti"),
    "pensione_media": (("pensione_media_euro",), None, "€ all'anno per pensionato"),
    "fuori_centro": (("residenti_fuori_centro",), "residenti_totali", "% dei residenti (censimento 2021)"),
    "pm10_legna_famiglia": (("pm10_legna_kg_per_famiglia",), None, "kg di PM10 all'anno per famiglia"),
    "auto_sotto_euro4": (("auto_sotto_euro4_pct",), None, "% delle auto circolanti"),
    "famiglie_monogenitore": (("famiglie_monogenitore",), "famiglie_totali", "% delle famiglie (2021)"),
    "abitazioni_edificio_singolo": (("abitazioni_edificio_singolo",), "abitazioni_occupate",
                                    "% delle abitazioni occupate (2021)"),
    "occupati_20_64": (("occupati_20_64_pct",), None, "% dei residenti tra 20 e 64 anni"),
    "stress_caldo": (("stress_caldo_giorni",), None, "giorni all'anno"),
    "stress_freddo": (("stress_freddo_giorni",), None, "giorni all'anno"),
    "lavoro_fuori_comune": (("pendolari_lavoro_fuori",), "pendolari_lavoro",
                            "% di chi si sposta ogni giorno per lavoro (2019)"),
    "ape_senza_riscaldamento": (("ape_senza_riscaldamento_n",), "ape_residenziali_validi",
                                "% dei certificati APE validi"),
    "ape_solare": (("ape_solare_n",), "ape_residenziali_validi", "% dei certificati APE validi"),
    "reddito_lavoro_dipendente": (("reddito_lavoro_medio_euro",), None, "€ all'anno per lavoratore dipendente"),
    "famiglie_soli_stranieri": (("famiglie_soli_stranieri_pct",), None, "% delle famiglie"),
    "copertura_fibra": (("copertura_fibra_pct",), None, "% delle celle della mappa AGCOM"),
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

    Only Comuni with a displayed value (`<id>_valore` not empty) get a value:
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


def command_name(item: dict) -> str:
    """'epah fonti ape-ab' -> 'ape-ab' (the name used in the decision register)."""
    return str(item.get("comando") or "")[len(COMMAND_PREFIX):].strip()


def fingerprint(entry: dict, preview) -> str:
    """'coincide', 'non_registrata' or 'diversa' (table now vs. table examined at approval)."""
    checked = entry.get("dati_verificati")
    if not checked:
        return "non_registrata"
    return "coincide" if checked.get("tabella_sha256") == preview.sha256 else "diversa"


def _quoted(text: str) -> str:
    """Literal PowerShell string: single quotes, quote characters doubled."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", text) + "'"


def fingerprint_reminder(evidence: dict, *, fonti_dir: str | None = None,
                         registro: str | None = None) -> list[str]:
    """Console lines for the maintainer: commands that record the missing fingerprints.

    ``evidence`` is `input_evidence` of the atlas manifest. `epah decisioni approva`
    appends a new decision, so the commands repeat the registered choice, items
    and role: leaving them out would silently widen or change the approval.
    Empty list when nothing is missing. ``fonti_dir`` and ``registro`` only when
    they differ from the defaults.
    """
    waiting: dict[str, tuple[dict, list[str]]] = {}
    for iid, receipt in evidence.items():
        if receipt.get("decision_fingerprint") == "non_registrata":
            waiting.setdefault(command_name({"comando": receipt["command"]}),
                               (receipt["decision"], []))[1].append(iid)
    if not waiting:
        return []
    paths = "".join(f" {flag} {_quoted(value)}" for flag, value in
                    (("--fonti-dir", fonti_dir), ("--registro", registro)) if value)
    lines = ["ATTENZIONE (manutentore): impronta dei dati non registrata. Per ogni fonte, controllare "
             "l'anteprima,",
             "poi registrarla (sostituire Nome Cognome) e rigenerare l'atlante. In PowerShell:"]
    for name, (decision, ids) in waiting.items():
        command = f"uv run --locked epah decisioni approva {name} --da 'Nome Cognome'"
        if decision.get("ruolo") not in (None, "", "manutentore"):
            command += f" --ruolo {_quoted(decision['ruolo'])}"
        if decision.get("scelta"):
            command += f" --scelta {_quoted(decision['scelta'])}"
        if decision.get("voci_approvate"):
            command += " --voci " + " ".join(decision["voci_approvate"])
        lines += [f"  {name} (indicatori: {', '.join(ids)})",
                  f"    uv run --locked epah decisioni mostra {name}{paths}",
                  f"    {command}{paths}"]
    return lines


def collect(fonti_dir: Path | None, decisions_path: Path) -> tuple[list[dict], list[dict]]:
    """Approved-for-atlas decisions with their newest complete preview, and those without one."""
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


def incomplete(iid: str, note: str, rows: list[dict]) -> str | None:
    """What a report would miss about this indicator, in the maintainer's words; None when nothing.

    Nature and spatial detail are required by the registry itself, which does not load without them.
    """
    if not note:
        return "senza avvertenze: compilare 'note' della voce nell'anteprima (che cosa il valore non dice)"
    if iid in pochi_casi_v0_6.NO_CASES:
        return None
    if iid not in pochi_casi_v0_6.OPEN_COUNTS:
        return ("regola \"pochi casi\" non dichiarata: aggiungere la voce a OPEN_COUNTS o a NO_CASES in "
                "src/epah_diagnosis/pochi_casi_v0_6.py")
    column = pochi_casi_v0_6.OPEN_COUNTS[iid][0]
    if any(column not in row for row in rows):
        return f"regola \"pochi casi\" non applicabile: manca la colonna '{column}' nella tabella dell'anteprima"
    return None


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atlas_series(fonti_dir: Path | None, decisions_path: Path, registry: dict[str, str],
                 items: list[dict] | None = None) -> tuple[list[dict], dict, dict, list[dict]]:
    """Open-source indicators to append to the atlas, in registry order.

    ``registry`` maps the 27 ISTAT codes of the atlas to their names. Returns
    (indicators, values {id: {code: {"value", "year"[, "detail", "note", "flag"]}}}, evidence {id: receipt},
    not_acquired [{"id", "nome", "comando", "motivo"}]).
    """
    from . import decisioni_indicatori_v0_5 as decisioni
    items = atlas_registry.load() if items is None else items
    wanted = [item for item in items if item["origine"] == "fonte_aperta"]
    if fonti_dir is None or not Path(fonti_dir).is_dir():
        fonti_dir = None
    entries = decisioni.latest(decisioni.load(decisions_path)) if wanted else {}
    prefixes = decisioni.indicators() if wanted else {}
    register_sha = _sha(decisions_path) if Path(decisions_path).is_file() else None
    previews: dict[str, object] = {}
    indicators, values, evidence, missing = [], {}, {}, []
    for item in wanted:
        iid, name = item["id"], command_name(item)

        def skip(reason: str) -> None:
            missing.append({"id": iid, "nome": item["nome"], "comando": item["comando"], "motivo": reason})

        entry = entries.get(name)
        if entry is None:
            skip("nessuna decisione del manutentore nel registro")
            continue
        if entry["decisione"] != "approvato" or entry["atlante"] is not True:
            skip(f"decisione '{entry['decisione']}' senza atlante sì")
            continue
        if entry["voci_approvate"] and iid not in entry["voci_approvate"]:
            skip("voce non compresa fra quelle approvate")
            continue
        if name not in previews:
            previews[name] = (decisioni.latest_preview(fonti_dir, prefixes.get(name, name))
                              if fonti_dir else None)
        preview = previews[name]
        if preview is None:
            skip("nessuna anteprima completa in work/fonti")
            continue
        block = preview.manifest.get("preview")
        block = block if isinstance(block, dict) else {}
        declared = next((i for i in block.get("items", []) if isinstance(i, dict) and i.get("id") == iid), None)
        if declared is None:
            skip("voce assente dall'anteprima")
            continue
        check = fingerprint(entry, preview)
        if check == "diversa":
            skip(f"anteprima {preview.folder.name} diversa da quella esaminata all'approvazione "
                 f"({entry['dati_verificati'].get('cartella', '')}): impronta SHA-256 diversa")
            continue
        rows = sorted(preview.rows(), key=lambda r: r.get("codice_istat", ""))
        if {r.get("codice_istat") for r in rows} != set(registry) or len(rows) != len(registry):
            skip("Comuni dell'anteprima diversi da quelli dell'atlante")
            continue
        data = item_values(iid, rows)
        if item["tipo"] == "categorical":
            if data["kind"] != "categorical":  # numbers shown as classes stay classes
                data = {"kind": "categorical", "unit": "", "from": "valore mostrato", "values": {
                    r["codice_istat"]: r[f"{iid}_valore"].strip() for r in rows
                    if (r.get(f"{iid}_valore") or "").strip()}}
            distinct = set(data["values"].values())
            if len(distinct) > len(CATEGORY_COLORS):
                skip(f"{len(distinct)} categorie diverse, troppe per una legenda leggibile")
                continue
        elif data["kind"] != "numeric":
            skip("valori non numerici per un indicatore numerico del registro")
            continue
        if not data["values"]:
            skip("dato mancante per tutti i Comuni")
            continue
        note = str(declared.get("note") or "").strip()
        if gap := incomplete(iid, note, rows):
            skip(gap)
            continue
        block_year = str(block.get("year") or "").strip()
        series = {}
        for row in rows:
            code = row["codice_istat"]
            if code not in data["values"]:
                continue  # missing: absent, never zero
            year = (row.get(f"{iid}_anno") or "").strip() or block_year or "n.d."
            series[code] = {"value": data["values"][code], "year": year}
            # Per-Comune cautions of the preview travel with the value (only when present).
            for key, column in (("detail", "dettaglio"), ("note", "nota")):
                if text := (row.get(f"{iid}_{column}") or "").strip():
                    series[code][key] = text
            if row.get(f"{iid}_segnala") == "True":
                series[code]["flag"] = True
            if iid in pochi_casi_v0_6.OPEN_COUNTS:
                column, cases, threshold = pochi_casi_v0_6.OPEN_COUNTS[iid]
                pochi_casi_v0_6.mark(series[code], pochi_casi_v0_6.number(row.get(column)), cases, threshold)
        source = str(block.get("source") or name)
        warning = "" if check == "coincide" else UNVERIFIED_WARNING
        unit = (CATEGORY_UNIT if item["tipo"] == "categorical"
                else item["unita"] or data["unit"] or "valore")
        categories = []
        if item["tipo"] == "categorical":
            present = set(data["values"].values())
            categories = [c for c in (data.get("order") or []) if c in present]
            categories += sorted(present - set(categories))
        indicators.append({
            "id": iid, "name": item["nome"], "unit": unit, "family": item["gruppo"],
            "description": (f"Indicatore da fonte aperta ({item['comando']}), approvato per l'atlante dal "
                            f"{entry['ruolo'] or 'manutentore'} il {entry['data']}"
                            + (f" (scelta: {entry['scelta']})" if entry.get("scelta") else "")
                            + ". Bozza tecnica, non approvazione scientifica; non sommare agli altri "
                            "indicatori." + (f" {note}" if note else "") + warning).strip(),
            "source": f"{source} · {item['comando']} · anteprima {preview.folder.name}",
            "available": True, "count": len(series),
            "years": sorted({v["year"] for v in series.values()}),
            "evidence": EVIDENCE, "origin": "fonte_aperta", "command": item["comando"],
            **({"categories": categories} if categories else {}),
        })
        values[iid] = series
        evidence[iid] = {
            "preview_sha256": preview.sha256,
            "manifest_sha256": _sha(preview.folder / "manifest.json"),
            "evidence_level": EVIDENCE,
            "input_location": f"work/fonti/{preview.folder.name}/{preview.table}",
            "command": item["comando"], "values_from": data["from"],
            "decision": {k: entry.get(k) for k in ("decisione", "scelta", "voci_approvate", "atlante",
                                                   "ruolo", "data", "origine", "limiti_aperti")},
            "decision_fingerprint": check,
            "decisions_register": "docs/v0_5_decisioni_indicatori.json",
            "decisions_register_sha256": register_sha,
        }
    return indicators, values, evidence, missing
