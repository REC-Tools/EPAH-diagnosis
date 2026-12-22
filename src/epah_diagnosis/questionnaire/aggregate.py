"""Per-municipality descriptive counts with small-cell suppression.

Output is written OUTSIDE ``riservato/`` and contains no row-level data.
The counts are descriptive: they are not prevalence estimates, rates or scores,
and the sample is self-selected, not representative.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..local_data_folder_v0_5 import AGGREGATE_DIR, RESERVED
from .check import check_file
from .schema import NOT_ANSWERED, answer_questions, load_municipalities, load_schema

CELL_MIN = 5
MUNICIPALITY_MIN = 10
SUPPRESSED = f"<{CELL_MIN}"
SECONDARY = "n.d."
INSUFFICIENT = "campione insufficiente"
NOTE = "conteggio descrittivo, non stima di prevalenza"
RULE = {"cell_min": CELL_MIN, "cell_label": SUPPRESSED, "municipality_min": MUNICIPALITY_MIN,
        "municipality_label": INSUFFICIENT,
        "secondary_suppression": f"se in una domanda di un Comune è soppressa una sola cella, "
                                 f"anche la cella visibile più piccola è sostituita da '{SECONDARY}' "
                                 "(altrimenti si ricaverebbe per differenza dal totale); si nascondono altre "
                                 "celle, fino a tutta la domanda, se le celle soppresse sommano meno di 5 o sono "
                                 "ricavabili",
        "insufficient_municipalities": "nessun conteggio per domanda: solo n e stato in campione_per_comune.csv"}

README = f"""CONTEGGI DESCRITTIVI DEL QUESTIONARIO - BOZZA TECNICA, NON PUBBLICARE

Questi file NON sono stime di prevalenza della povertà energetica: contano le risposte
ricevute, da un campione auto-selezionato e non rappresentativo. Nessun confronto fra
Comuni, graduatoria o punteggio va ricavato da qui.

- conteggi_per_comune.csv : conteggi per Comune, domanda e valore. "{SUPPRESSED}" = meno di {CELL_MIN}
  risposte; "{SECONDARY}" = nascosto per evitare di ricavare per differenza un valore soppresso.
- campione_per_comune.csv : numero di risposte per Comune. Sotto {MUNICIPALITY_MIN} risposte:
  "{INSUFFICIENT}" e nessun conteggio per domanda.
- manifest.json           : versione dello schema, regola di soppressione, impronta SHA-256 dell'input.

I dati riga per riga restano in riservato/ e non vanno copiati qui.
"""


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _recoverable(counts: dict[str, int], shown: dict[str, str | int]) -> bool:
    """True when the total, minus the visible cells, gives away something about the "<5" cells.

    Without a "n.d." cell they must not add up to fewer than CELL_MIN (nor to their maximum):
    hiding more only in the exact-value cases would itself reveal the value.
    """
    labels = list(shown.values())
    primary, secondary = labels.count(SUPPRESSED), labels.count(SECONDARY)
    if not primary:
        return False
    visible = [v for v in labels if isinstance(v, int)]
    total = sum(counts.values())
    hidden = total - sum(visible)
    if not secondary and (hidden < CELL_MIN or hidden == primary * (CELL_MIN - 1)):
        return True
    ceiling = min(visible, default=total)  # a "n.d." cell was never larger than a visible one
    low = max(0, hidden - (primary - 1) * (CELL_MIN - 1) - secondary * ceiling)
    high = min(CELL_MIN - 1, hidden - secondary * CELL_MIN)
    return low >= high


def suppress(counts: dict[str, int]) -> dict[str, str | int]:
    """Apply primary (<5) and secondary suppression to one question's counts."""
    shown: dict[str, str | int] = {k: (v if v >= CELL_MIN else SUPPRESSED) for k, v in counts.items()}
    hidden = [k for k, v in shown.items() if v == SUPPRESSED]
    visible = [k for k, v in shown.items() if v != SUPPRESSED]
    if len(hidden) == 1 and visible:
        smallest = min(visible, key=lambda k: counts[k])
        shown[smallest] = SECONDARY
        visible.remove(smallest)
    while visible and _recoverable(counts, shown):
        smallest = min(visible, key=lambda k: counts[k])
        shown[smallest] = SECONDARY
        visible.remove(smallest)
    if _recoverable(counts, shown):  # nothing left to hide: withhold the whole question
        return dict.fromkeys(counts, SECONDARY)
    return shown


def build_tables(records: list[dict], schema: dict, municipalities: dict[str, str]):
    questions = answer_questions(schema)
    sample, counts_rows, flagged = [], [], []
    for code, name in sorted(municipalities.items()):
        mine = [r for r in records if r["municipality_istat"] == code]
        enough = len(mine) >= MUNICIPALITY_MIN
        sample.append([code, name, len(mine), "ok" if enough else INSUFFICIENT])
        if not enough:
            flagged.append(code)
            continue
        for q in questions:
            cells = Counter(r[q["id"]] or NOT_ANSWERED for r in mine)
            order = [v["value"] for v in q["values"]] + ([] if q["required"] else [NOT_ANSWERED])
            labels = {v["value"]: v["label_it"] for v in q["values"]} | {NOT_ANSWERED: "Nessuna risposta"}
            shown = suppress({v: cells.get(v, 0) for v in order})
            counts_rows += [[code, name, q["id"], q["text_it"], v, labels[v], shown[v], NOTE]
                            for v in order]
    return sample, counts_rows, flagged


def aggregate(file: Path, data_dir: Path, *, schema: dict | None = None,
              municipalities: dict[str, str] | None = None,
              now: datetime | None = None) -> dict:
    """Validate then aggregate; raises ValueError when the export is not valid."""
    schema = schema or load_schema()
    municipalities = municipalities if municipalities is not None else load_municipalities()
    result = check_file(file, schema=schema, municipalities=municipalities)
    if result["status"] != "OK":
        raise ValueError("Il file non supera il controllo: eseguire 'epah questionario controlla'")
    sample, counts_rows, flagged = build_tables(result["records"], schema, municipalities)
    base = data_dir / AGGREGATE_DIR
    if base.resolve().is_relative_to((data_dir / RESERVED).resolve()):
        raise ValueError("La destinazione non può stare dentro riservato/")
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    if result.get("test_form"):
        stamp = f"PROVA-{stamp}"
    out, suffix = base / stamp, 1
    while out.exists():
        suffix += 1
        out = base / f"{stamp}-{suffix}"
    out.mkdir(parents=True)
    _write_csv(out / "conteggi_per_comune.csv",
               ["istat_code", "comune", "domanda_id", "domanda", "valore", "etichetta", "conteggio", "nota"],
               counts_rows)
    _write_csv(out / "campione_per_comune.csv", ["istat_code", "comune", "n_risposte", "stato"], sample)
    (out / "LEGGIMI.txt").write_text(README, encoding="utf-8", newline="\n")
    manifest = {
        "schema_version": schema["schema_version"], "software_version": __version__,
        "status": "technical_draft_do_not_publish", "scientific_approval": False,
        "publication_allowed": False,
        "nature": "descriptive_counts_not_prevalence_estimates",
        "generated_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "n_responses": len(result["records"]),
        "n_municipalities_with_responses": sum(1 for row in sample if row[2] > 0),
        "insufficient_municipalities": flagged,
        "suppression_rule": RULE,
        "input_sha256": result["sha256"],
        "input_format": result["source"],
        "test_data": result.get("test_form", False),
        "excluded_not_approved": result.get("excluded_rows", 0),
        "outputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(out.iterdir()) if p.name != "manifest.json"},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    return {"folder": out, "manifest": manifest}
