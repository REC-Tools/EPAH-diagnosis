"""Descriptive counts, of the whole area or by municipality, with small-cell suppression.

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
from .disclosure import CELL_MIN, HIDDEN, suppress, suppress_multiple
from .page import PAGE_NAME, render
from .schema import NONE, NOT_ANSWERED, answer_questions, count_towns, load_places, load_schema

MUNICIPALITY_MIN = 10
BELOW_MIN = f"<{MUNICIPALITY_MIN}"
INSUFFICIENT = "campione insufficiente"
TEST_PREFIX = "PROVA-"
AREA = "area"
NOTE = "conteggio descrittivo, non stima di prevalenza"
RULE = {"cell_min": CELL_MIN, "cell_label": HIDDEN, "municipality_min": MUNICIPALITY_MIN,
        "municipality_label": INSUFFICIENT,
        "cells": f"'{HIDDEN}' sostituisce ogni cella sotto {CELL_MIN}, zero compreso, e le celle visibili più "
                 "piccole finché nessuna cella piccola è ricavabile; se non basta, tutta la domanda",
        "multiple_choice": "ogni risposta è protetta da sola, insieme a chi non l'ha scelta; una cella "
                           "in più è nascosta quando il totale farebbe ricavare quelle piccole",
        "single_count": "un solo conteggio, a raccolta chiusa: due conteggi successivi permetterebbero di "
                        "ricavare per differenza le risposte di una famiglia",
        "insufficient_municipalities": f"nessun conteggio per domanda: solo '{BELOW_MIN}' e stato in "
                                       "campione_per_comune.csv"}

README = f"""CONTEGGI DESCRITTIVI DEL QUESTIONARIO - BOZZA TECNICA, NON PUBBLICARE

Questi file NON sono stime di prevalenza della povertà energetica: contano le risposte
ricevute, da un campione auto-selezionato e non rappresentativo. Nessun confronto fra
Comuni, graduatoria o punteggio va ricavato da qui.

- conteggi.html           : gli stessi conteggi in una pagina da leggere o stampare.
- conteggi_area.csv oppure conteggi_per_comune.csv : conteggi per domanda e valore. "{HIDDEN}" = nascosto:
  meno di {CELL_MIN} risposte (anche zero), oppure un numero che permetterebbe di ricavarne un altro.
  Nelle domande con più risposte possibili la somma può superare le risposte ricevute.
- campione_per_comune.csv : numero di risposte per Comune. Sotto {MUNICIPALITY_MIN} risposte: "{BELOW_MIN}",
  "{INSUFFICIENT}" e nessun conteggio per domanda.
- manifest.json           : versione dello schema, regola di soppressione, impronta SHA-256 dell'input.

I dati riga per riga restano in riservato/ e non vanno copiati qui.
"""


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def build_tables(records: list[dict], schema: dict, municipalities: dict[str, str], *, area: bool = False):
    """Sample and counts; with ``area`` the counts put all the municipalities together.

    The two kinds of counts are never made together: their difference would describe few families.
    """
    questions = answer_questions(schema)
    sample, counts_rows, flagged = [], [], []
    groups = [(code, name, [r for r in records if r["municipality_istat"] == code])
              for code, name in sorted(municipalities.items())]
    if area:
        groups.insert(0, (AREA, f"Area dei {count_towns(schema, municipalities)} Comuni", records))
    for code, name, mine in groups:
        enough = len(mine) >= MUNICIPALITY_MIN
        sample.append([code, name, *((len(mine), "ok") if enough else (BELOW_MIN, INSUFFICIENT))])
        if not enough:
            flagged.append(code)
        if not enough or (area and code != AREA):
            continue
        for q in questions:
            multiple = q["type"] == "multiple_choice"
            cells = Counter(code for r in mine
                            for code in (r[q["id"]].split() if multiple else [r[q["id"]] or NOT_ANSWERED]))
            order = [v["value"] for v in q["values"]] + ([] if q["required"] else [NOT_ANSWERED])
            labels = {v["value"]: v["label_it"] for v in q["values"]} | {NOT_ANSWERED: "Nessuna risposta"}
            counts = tuple(cells.get(v, 0) for v in order)
            shown = suppress_multiple(counts, len(mine), order.index(NONE)) if multiple else suppress(counts)
            counts_rows += [[code, name, q["id"], q["text_it"], v, labels[v], cell, NOTE]
                            for v, cell in zip(order, shown)]
    if area and AREA not in flagged and len(flagged) == 1:
        # The total less the other municipalities would give the size of the only small one.
        min((row for row in sample if row[0] not in (AREA, *flagged)), key=lambda row: row[2])[2] = HIDDEN
    return sample, counts_rows, flagged


def _counts_already_made(base: Path) -> str | None:
    """Name of a folder with real counts, if any; the counts of a test form do not matter."""
    folders = sorted(base.iterdir()) if base.is_dir() else []
    return next((p.name for p in folders if p.is_dir() and not p.name.startswith(TEST_PREFIX)), None)


def aggregate(file: Path, data_dir: Path, *, schema: dict | None = None,
              municipalities: dict[str, str] | None = None,
              now: datetime | None = None, test: bool = False, area: bool = False) -> dict:
    """Validate then aggregate; raises ValueError when the export is not valid or already counted.

    ``area`` counts all the municipalities together instead of one by one.
    ``test`` marks invented answers whose form no longer carries the test note.
    """
    schema = schema or load_schema()
    municipalities = municipalities if municipalities is not None else load_places(schema)
    result = check_file(file, schema=schema, municipalities=municipalities)
    if result["status"] != "OK":
        raise ValueError("Il file non supera il controllo: eseguire 'epah questionario controlla'")
    test = test or result.get("test_form", False)
    sample, counts_rows, flagged = build_tables(result["records"], schema, municipalities, area=area)
    base = data_dir / AGGREGATE_DIR
    if base.resolve().is_relative_to((data_dir / RESERVED).resolve()):
        raise ValueError("La destinazione non può stare dentro riservato/")
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    if test:
        stamp = TEST_PREFIX + stamp
    elif done := _counts_already_made(base):
        raise ValueError(
            f"Il conteggio è già stato fatto ({base / done}). Se ne fa uno solo, a raccolta chiusa: dal "
            "confronto fra due conteggi si ricaverebbero le risposte di una famiglia. Se quel conteggio non "
            "è mai stato condiviso e va rifatto, cancellarne la cartella e ripetere")
    out, suffix = base / stamp, 1
    while out.exists():
        suffix += 1
        out = base / f"{stamp}-{suffix}"
    out.mkdir(parents=True)
    _write_csv(out / ("conteggi_area.csv" if area else "conteggi_per_comune.csv"),
               ["istat_code", "comune", "domanda_id", "domanda", "valore", "etichetta", "conteggio", "nota"],
               counts_rows)
    _write_csv(out / "campione_per_comune.csv", ["istat_code", "comune", "n_risposte", "stato"], sample)
    page = render(sample, counts_rows, municipality_min=MUNICIPALITY_MIN, test=test, area=area)
    (out / PAGE_NAME).write_text(page, encoding="utf-8", newline="\n")
    (out / "LEGGIMI.txt").write_text(README, encoding="utf-8", newline="\n")
    manifest = {
        "schema_version": schema["schema_version"], "software_version": __version__,
        "status": "technical_draft_do_not_publish", "scientific_approval": False,
        "publication_allowed": False,
        "nature": "descriptive_counts_not_prevalence_estimates",
        "generated_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "scope": AREA if area else "municipality",
        "n_responses": (sum(row[2] for row in sample if row[0] not in flagged) if not area
                        else 0 if AREA in flagged else sample[0][2]),
        "insufficient_municipalities": [code for code in flagged if code != AREA],
        "suppression_rule": RULE,
        "input_sha256": result["sha256"],
        "input_format": result["source"],
        "test_data": test,
        "outputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(out.iterdir()) if p.name != "manifest.json"},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    return {"folder": out, "manifest": manifest, "received": len(result["records"])}
