"""Collect per-Comune preview values from `epah fonti` folders for the dashboard.

Previews are shown apart from the atlas indicators: they come from public online
sources prepared with `epah fonti`, are still under review and never enter a
score or a ranking (the ones approved for the atlas enter the atlas itself through
fonti_atlante_v0_6 and are then left out here). Only complete, nonpublishable runs are used.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

STATUS = "technical_draft_do_not_publish"
# Maintainer decisions on the `epah fonti` indicators (see decisioni_indicatori_v0_5).
DECISIONS_PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_5_decisioni_indicatori.json"


def _manifest(folder: Path) -> dict | None:
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if manifest.get("status") != STATUS or manifest.get("publication_allowed") is not False:
        return None
    return manifest


def _latest(fonti_dir: Path, prefix: str, table: str, complete) -> tuple[Path, dict] | None:
    for folder in sorted(fonti_dir.glob(prefix + "-*"), reverse=True):
        manifest = _manifest(folder)
        if manifest is not None and (folder / table).is_file() and complete(manifest):
            return folder, manifest
    return None


def _rows(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def _num(text: str) -> str:
    return text.replace(".", ",") if text else ""


def _has_preview(fonti_dir: Path, prefix: str) -> bool:
    """True when a complete `<prefisso>-*` folder declares the "preview" block read by _generic."""
    for folder in fonti_dir.iterdir():
        if folder.is_dir() and folder.name.startswith(prefix + "-"):
            preview = (_manifest(folder) or {}).get("preview")
            if isinstance(preview, dict) and preview.get("prefix") == prefix and preview.get("complete") is True:
                return True
    return False


def _source(folder: Path, table: str, label: str, year: str) -> dict:
    return {"label": label, "folder": folder.name, "table": table, "year": year,
            "sha256": hashlib.sha256((folder / table).read_bytes()).hexdigest()}


def load_previews(fonti_dir: Path | None, decisions_path: Path | None = DECISIONS_PATH) -> dict | None:
    """Return {"sources": [...], "by_code": {code: [item, ...]}} or None.

    ``decisions_path`` is the register of maintainer decisions applied to the generic
    previews; None applies no decision (every item shown as before).
    """
    if fonti_dir is None or not fonti_dir.is_dir():
        return None
    by_code: dict[str, list[dict]] = {}
    sources = []
    # Folders written before 2026-12-14 have no "preview" block: the cards below show them as before;
    # a folder with the block is shown by _generic instead (no duplicate card).
    families = None if _has_preview(fonti_dir, "istat-famiglie") else _latest(fonti_dir, "istat-famiglie", "famiglie_per_comune.csv",
                       lambda m: m.get("coverage") == "27/27")
    if families:
        folder, manifest = families
        label = "ISTAT, Censimento permanente (famiglie per numero di componenti)"
        sources.append(_source(folder, "famiglie_per_comune.csv", label, manifest.get("reference_year", "")))
        for code, row in _rows(folder / "famiglie_per_comune.csv").items():
            small = row.get("denominatore_piccolo") == "True"
            note = "Meno di 100 famiglie: percentuale fragile. " if small else ""
            by_code.setdefault(code, []).extend([
                {"id": "H32_1", "label": "Famiglie di una sola persona",
                 "value": f"{_num(row['quota_1_componente_pct'])} %" if row["quota_1_componente_pct"] else "",
                 "detail": f"{row['famiglie_1_componente']} su {row['famiglie_totali']} famiglie",
                 "year": row["anno"], "source": label, "flag": small,
                 "note": note + "Non indica l'età: non sono necessariamente anziani soli."},
                {"id": "H32_5", "label": "Famiglie di 5 o più componenti",
                 "value": f"{_num(row['quota_5_e_piu_pct'])} %" if row["quota_5_e_piu_pct"] else "",
                 "detail": f"{row['famiglie_5_e_piu_componenti']} su {row['famiglie_totali']} famiglie",
                 "year": row["anno"], "source": label, "flag": small,
                 "note": note + ("Zeri ricostruiti da ISTAT: " + row["zeri_ricostruiti"] + ". "
                                 if row.get("zeri_ricostruiti") else "")}])
    gas = None if _has_preview(fonti_dir, "gas") else _latest(fonti_dir, "gas", "gas_per_comune.csv", lambda m: "network_counts" in m)
    if gas:
        folder, manifest = gas
        label = "Regione Piemonte, consumi gas per Comune"
        sources.append(_source(folder, "gas_per_comune.csv", label, manifest.get("year", "")))
        network_text = {"distributore_indicato": ("Presente", "Distributore indicato dalla fonte"),
                        "comune_non_in_gas_secondo_la_fonte": ("Comune non in gas", "Dichiarato dalla fonte regionale"),
                        "nessun_distributore_nella_fonte": ("Non indicato", "La fonte non indica un distributore"),
                        "sconosciuto": ("Sconosciuto", "Comune assente dalla fonte")}
        for code, row in _rows(folder / "gas_per_comune.csv").items():
            network = row.get("rete_gas", "")
            per_family = row.get("consumo_domestico_per_famiglia", "")
            state = row.get("stato_consumo_domestico", "")
            if per_family:
                value, detail = f"{per_family} per famiglia", (f"{row['consumo_domestico']} in tutto, "
                                             f"famiglie ISTAT {row.get('anno_famiglie', '')}")
            elif state == "source_zero":
                value, detail = "0", "Consumo domestico pari a zero nella fonte"
            else:
                value, detail = "", f"Valore non disponibile ({state or 'assente'})"
            by_code.setdefault(code, []).extend([
                {"id": "H12", "label": "Rete gas", "value": network_text.get(network, (network, ""))[0],
                 "detail": network_text.get(network, ("", network))[1] + (
                     f": {row['distributori']} (indicato nel {row['anno_distributore']})"
                     if row.get("distributori") else ""),
                 "year": row.get("anno_distributore") or row.get("anno", ""), "source": label,
                 "flag": network in {"sconosciuto", "nessun_distributore_nella_fonte"},
                 "note": "Senza gas il riscaldamento dipende da legna, GPL, gasolio o elettricità."
                         if network == "comune_non_in_gas_secondo_la_fonte" else ""},
                {"id": "H06_gas", "label": "Consumo domestico di gas per famiglia", "value": value,
                 "detail": detail, "year": row.get("anno", ""), "source": label, "flag": True,
                 "note": "Unità ancora da verificare nella fonte; non è un consumo energetico totale."}])
    stops = _latest(fonti_dir, "fermate", "fermate_per_comune.csv", lambda m: m.get("coverage") == "27/27")
    if stops:
        folder, manifest = stops
        label = "Regione Piemonte, Anagrafica Fermate TPL (gomma)"
        year = (manifest.get("created_at_utc") or "")[:10]
        sources.append(_source(folder, "fermate_per_comune.csv", label, year))
        for code, row in _rows(folder / "fermate_per_comune.csv").items():
            zero = row.get("zero_nel_registro_regionale") == "True"
            by_code.setdefault(code, []).append(
                {"id": "H27_fermate", "label": "Fermate autobus nel Comune",
                 "value": row["fermate_gomma"],
                 "detail": (f"{row['nodi_fermata']} nodi; aziende: {row['aziende']}" if row.get("aziende")
                            else f"{row['nodi_fermata']} nodi"),
                 "year": year, "source": label, "flag": zero,
                 "note": ("Nessuna fermata nel registro regionale: non significa assenza di ogni servizio. "
                          if zero else "") + "Conta le fermate, non la distanza delle abitazioni né le corse."})
    near = None if _has_preview(fonti_dir, "distanza-fermate") else _latest(fonti_dir, "distanza-fermate", "fermate_entro_1km_per_comune.csv",
                   lambda m: bool(m.get("coverage")) and m["coverage"].split("/")[0] == m["coverage"].split("/")[-1])
    if near:
        folder, manifest = near
        label = "Regione Piemonte (fermate TPL) e ISTAT (sezioni di censimento 2021)"
        sources.append(_source(folder, "fermate_entro_1km_per_comune.csv", label,
                               manifest.get("reference_year_population", "")))
        caveat = ("Indicatore descrittivo di accessibilità, non misura la povertà energetica. "
                  "Distanza in linea retta dal punto della sezione, non a piedi; le fermate non indicano "
                  "la frequenza del servizio.")
        for code, row in _rows(folder / "fermate_entro_1km_per_comune.csv").items():
            empty = not row.get("quota_popolazione_entro_1km_pct")
            by_code.setdefault(code, []).append(
                {"id": "H27_1km", "label": "Residenti entro 1 km da una fermata autobus",
                 "value": "" if empty else f"{_num(row['quota_popolazione_entro_1km_pct'])} %",
                 "detail": f"{row['popolazione_entro_1km']} su {row['popolazione']} residenti; "
                           f"{row['sezioni_entro_1km']} su {row['sezioni']} sezioni",
                 "year": row.get("anno_popolazione", ""), "source": label, "flag": empty,
                 "note": caveat})
    # Folders written before 2026-12-14 have no "preview" block: shown as before, unless a newer
    # folder with the block exists (then _generic below shows it, no duplicate card).
    freq = None if _has_preview(fonti_dir, "frequenza-bus") else _latest(fonti_dir, "frequenza-bus", "frequenza_bus_per_comune.csv",
                   lambda m: bool(m.get("coverage")) and m["coverage"].split("/")[0] == m["coverage"].split("/")[-1])
    if freq:
        folder, manifest = freq
        label = "Regione Piemonte, Servizio programmato del TPL (GTFS autobus)"
        sources.append(_source(folder, "frequenza_bus_per_comune.csv", label,
                               manifest.get("definizione", {}).get("giorno", "")[:4]))
        caveat = ("Indicatore descrittivo di accessibilità, non misura la povertà energetica. "
                  "Anteprima candidata (H28): un solo giorno feriale tipo, orario programmato, entrambi i sensi.")
        notes = {"nessuna_fermata_nel_feed": "Nessuna fermata nel feed: non dimostra l'assenza di servizio. ",
                 "fermate_senza_corse_nel_giorno": "Fermate presenti ma nessuna partenza nel giorno tipo. "}
        for code, row in _rows(folder / "frequenza_bus_per_comune.csv").items():
            flag = row["esito"] != "servizio_nel_feed" or row.get("possibile_doppio_conteggio") == "True"
            extra = "Più feed con corse: possibile doppio conteggio. " if row.get("possibile_doppio_conteggio") == "True" else ""
            by_code.setdefault(code, []).append(
                {"id": "H28", "label": "Partenze di autobus in un giorno feriale (06:00-20:00)",
                 "value": f"{row['corse_giorno']} partenze",
                 "detail": f"{_num(row['corse_per_ora_fascia'])} all'ora su {row['ore_fascia']} ore; "
                           f"{row['linee']} linee; {row['fermate_servite']} fermate servite su "
                           f"{row['fermate_nel_comune']}; giorno {row['giorno']}",
                 "year": row["giorno"][:4], "source": label, "flag": flag,
                 "note": notes.get(row["esito"], "") + extra + caveat})
    decisions = {}
    if decisions_path is not None:
        from .decisioni_indicatori_v0_5 import decisions_by_prefix
        decisions = decisions_by_prefix(decisions_path)
    _generic(fonti_dir, sources, by_code, decisions)
    if not sources:
        return None
    return {"sources": sources, "by_code": by_code}


# Columns a `fonte_*` module writes for each preview item <id> (see _generic).
ITEM_COLUMNS = ("valore", "dettaglio", "anno", "nota", "segnala")


def _generic(fonti_dir: Path, sources: list[dict], by_code: dict[str, list[dict]],
             decisions: dict[str, dict] | None = None) -> None:
    """Previews declared in the manifest, so a new source needs no change here.

    The manifest of a `work/fonti/<prefisso>-<data>/` folder carries
    ``"preview": {"prefix", "table", "source", "year", "complete", "items": [{"id", "label",
    "note"}]}``. The table has `codice_istat` and, for each item id, the display-ready columns
    `<id>_valore`, `<id>_dettaglio`, `<id>_anno`, `<id>_nota` and `<id>_segnala` ("True"
    when the value needs care). Only the newest complete folder of each prefix is shown.

    ``decisions`` maps a prefix to the latest maintainer decision: "respinto" hides the
    preview, "approvato" keeps only `voci_approvate` (all when empty) and adds an
    `approval` line to each item; "sospeso" or no decision leaves it as it is.
    """
    decisions = decisions or {}
    newest: dict[str, tuple[Path, dict]] = {}
    for folder in sorted((p for p in fonti_dir.iterdir() if p.is_dir()), reverse=True):
        manifest = _manifest(folder)
        preview = (manifest or {}).get("preview")
        if not isinstance(preview, dict) or preview.get("complete") is not True:
            continue
        prefix, table = preview.get("prefix"), preview.get("table")
        if not prefix or not table or not folder.name.startswith(prefix + "-") or prefix in newest:
            continue
        if (folder / table).is_file():
            newest[prefix] = (folder, preview)
    for prefix in sorted(newest):
        folder, preview = newest[prefix]
        decision = decisions.get(prefix) or {}
        if decision.get("decisione") == "respinto":
            continue
        approved = decision.get("decisione") == "approvato"
        label = preview.get("source", prefix)
        sources.append(_source(folder, preview["table"], label, str(preview.get("year", ""))))
        items = [item for item in preview.get("items", []) if isinstance(item, dict) and item.get("id")]
        if approved and decision.get("voci_approvate"):
            items = [item for item in items if item["id"] in decision["voci_approvate"]]
        extra = {}
        if approved:
            from .decisioni_indicatori_v0_5 import approval_label
            extra = {"approval": approval_label(decision)}
        for code, row in _rows(folder / preview["table"]).items():
            for item in items:
                key = item["id"]
                by_code.setdefault(code, []).append(
                    {"id": key, "label": item.get("label", key),
                     "value": row.get(f"{key}_valore", ""), "detail": row.get(f"{key}_dettaglio", ""),
                     "year": row.get(f"{key}_anno", ""), "source": label,
                     "flag": row.get(f"{key}_segnala") == "True",
                     "note": " ".join(part for part in (row.get(f"{key}_nota", ""), item.get("note", ""))
                                      if part), **extra})
