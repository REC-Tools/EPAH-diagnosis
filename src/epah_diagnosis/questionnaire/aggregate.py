"""Per-municipality descriptive counts with small-cell suppression.

Output is written OUTSIDE ``riservato/`` and contains no row-level data. A municipality
already published is repeated unchanged until enough responses have arrived: what was
published is kept in a registry inside ``riservato/``.
The counts are descriptive: they are not prevalence estimates, rates or scores,
and the sample is self-selected, not representative.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..local_data_folder_v0_5 import AGGREGATE_DIR, RESERVED
from .check import check_file
from .disclosure import CELL_MIN, HIDDEN, one_value, publish, step_is_possible
from .schema import NOT_ANSWERED, answer_questions, load_municipalities, load_schema

MUNICIPALITY_MIN = 10
UPDATE_STEP = 5
BELOW_MIN = f"<{MUNICIPALITY_MIN}"
INSUFFICIENT = "campione insufficiente"
NOTE = "conteggio descrittivo, non stima di prevalenza"
TEST_PREFIX = "PROVA-"
REGISTRY_NAME = "registro_conteggi.json"
COUNT_HEADER = ["istat_code", "comune", "domanda_id", "domanda", "valore", "etichetta", "conteggio", "nota"]
RULE = {"cell_min": CELL_MIN, "cell_label": HIDDEN, "municipality_min": MUNICIPALITY_MIN,
        "municipality_label": INSUFFICIENT, "update_step": UPDATE_STEP,
        "cells": f"'{HIDDEN}' sostituisce ogni cella sotto {CELL_MIN}, zero compreso, e le celle visibili più "
                 "piccole finché nessuna cella piccola è ricavabile; se non basta, tutta la domanda",
        "updates": f"un Comune già pubblicato si aggiorna solo con almeno {UPDATE_STEP} risposte nuove; "
                   "altrimenti è ripetuta l'ultima tabella",
        "insufficient_municipalities": f"nessun conteggio per domanda: solo '{BELOW_MIN}' e stato in "
                                       "campione_per_comune.csv"}

README = f"""CONTEGGI DESCRITTIVI DEL QUESTIONARIO - BOZZA TECNICA, NON PUBBLICARE

Questi file NON sono stime di prevalenza della povertà energetica: contano le risposte
ricevute, da un campione auto-selezionato e non rappresentativo. Nessun confronto fra
Comuni, graduatoria o punteggio va ricavato da qui.

- conteggi_per_comune.csv : conteggi per Comune, domanda e valore. "{HIDDEN}" = nascosto:
  meno di {CELL_MIN} risposte (anche zero), oppure un numero che permetterebbe di ricavarne un altro.
- campione_per_comune.csv : risposte contate per Comune. Sotto {MUNICIPALITY_MIN} risposte: "{BELOW_MIN}",
  "{INSUFFICIENT}" e nessun conteggio per domanda.
- manifest.json           : versione dello schema, regola di soppressione, impronta SHA-256 dell'input.

Un Comune si aggiorna al più ogni {UPDATE_STEP} risposte nuove; spesso ne servono di più. Fino ad allora è
ripetuta la tabella precedente, e le risposte più recenti possono non essere ancora contate.

I dati riga per riga restano in riservato/ e non vanno copiati qui.
"""


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _values(question: dict) -> list[str]:
    return [v["value"] for v in question["values"]] + ([] if question["required"] else [NOT_ANSWERED])


def _count(records: list[dict], questions: list[dict]) -> dict[str, tuple[int, ...]]:
    result = {}
    for q in questions:
        cells = Counter(r[q["id"]] or NOT_ANSWERED for r in records)
        result[q["id"]] = tuple(cells.get(v, 0) for v in _values(q))
    return result


def _rows(code: str, name: str, shown: dict[str, tuple[int | str, ...]], questions: list[dict]) -> list[list]:
    rows = []
    for q in questions:
        labels = {v["value"]: v["label_it"] for v in q["values"]} | {NOT_ANSWERED: "Nessuna risposta"}
        rows += [[code, name, q["id"], q["text_it"], v, labels[v], cell, NOTE]
                 for v, cell in zip(_values(q), shown[q["id"]])]
    return rows


def _digest(record: dict) -> str:
    return hashlib.sha256(record["response_id"].encode("utf-8")).hexdigest()


def _update(entry: dict | None, records: list[dict], questions: list[dict]) -> tuple[str, dict, dict]:
    """Decide what to publish for one municipality: (state, registry entry, shown cells).

    States: below, updated, unchanged (too few new responses), waiting (the difference would
    say too much), withdrawn (responses already counted are gone or were changed).
    """
    current = {_digest(r): r for r in records}
    before = set(entry["responses"]) if entry else set()
    fresh = [r for digest, r in current.items() if digest not in before]
    added, removed = len(fresh), len(before - set(current))
    counts = _count(records, questions)
    history = [] if entry is None else entry["history"]
    if entry is None:
        if len(current) < MUNICIPALITY_MIN:
            return "below", {}, {}
    else:
        if not removed and added < UPDATE_STEP:
            return "unchanged", {}, {}
        if len(current) < MUNICIPALITY_MIN or 0 < removed < UPDATE_STEP or 0 < added < UPDATE_STEP:
            return "withdrawn", {}, {}
        old, new = history[-1]["counts"], _count(fresh, questions)
        gone = {q["id"]: tuple(o + a - c for o, a, c in zip(old[q["id"]], new[q["id"]], counts[q["id"]]))
                for q in questions}
        if any(min(row) < 0 for row in gone.values()):
            return "withdrawn", {}, {}  # same identifiers, different answers
        if any(q["sensitive"] and (one_value(new[q["id"]]) or one_value(gone[q["id"]])) for q in questions):
            return "waiting", {}, {}
    step = {"added": added, "removed": removed, "counts": counts}
    shown = {}
    for q in questions:
        qid = q["id"]
        row = publish(tuple((h["added"], h["removed"], h["counts"][qid]) for h in [*history, step]),
                      tuple(h["shown"][qid] for h in history), q["sensitive"])
        if row is None:
            return "waiting", {}, {}
        shown[qid] = row
    history = [*history, {**step, "shown": shown}]
    return "updated", {"responses": sorted(current), "n": len(current), "history": history}, shown


def _published_folders(base: Path) -> list[str]:
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir()
                  if p.is_dir() and not p.name.startswith((TEST_PREFIX, ".")))


def _parse_registry(content: dict, questions: list[dict]) -> dict:
    """Return the registry with counts as tuples; any irregularity raises."""
    def need(condition: bool) -> None:
        if not condition:
            raise ValueError("registro non valido")
    cells = sum(len(_values(q)) for q in questions)
    need(isinstance(content["folders"], list) and all(isinstance(f, str) for f in content["folders"]))
    for entry in content["municipalities"].values():
        need(type(entry["n"]) is int and entry["n"] == len(set(entry["responses"])) == len(entry["responses"]))
        need(all(len(digest) == 64 and int(digest, 16) >= 0 for digest in entry["responses"]))
        need(len(entry["rows"]) == cells and all(len(row) == len(COUNT_HEADER) for row in entry["rows"]))
        need(bool(entry["history"]))
        for step in entry["history"]:
            need(type(step["added"]) is int and type(step["removed"]) is int)
            for part in ("counts", "shown"):
                step[part] = {q["id"]: tuple(step[part][q["id"]]) for q in questions}
                need(all(len(step[part][q["id"]]) == len(_values(q)) for q in questions))
            for qid, row in step["counts"].items():
                need(all(type(v) is int and v >= 0 for v in row))
                need(all(cell in (v, HIDDEN) for v, cell in zip(row, step["shown"][qid])))
        need(all(sum(row) == entry["n"] for row in entry["history"][-1]["counts"].values()))
        need(all(step_is_possible(old["counts"][q["id"]], new["counts"][q["id"]], new["added"], new["removed"])
                 for old, new in zip(entry["history"], entry["history"][1:]) for q in questions))
    return content


def _read_registry(path: Path, base: Path, schema: dict) -> dict:
    """Published state; raises ValueError when the next difference could not be checked."""
    folders = _published_folders(base)
    if not path.exists():
        if folders:
            raise ValueError(
                f"In {base} ci sono già conteggi, ma manca il registro {path}. Senza registro un nuovo "
                "conteggio potrebbe rivelare le risposte di una famiglia. Ripristinare il registro da una "
                "copia; se quei conteggi non sono mai stati condivisi, cancellarne le cartelle e ripetere")
        return {"schema_version": schema["schema_version"], "folders": [], "municipalities": {}}
    advice = "Ripristinarlo da una copia: non cancellarlo se i conteggi sono già stati condivisi"
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        version = content["schema_version"]
        if version == schema["schema_version"]:
            _parse_registry(content, answer_questions(schema))
    except OSError:
        raise ValueError(f"Impossibile leggere il registro {path}: chiuderlo in altri programmi e ripetere") from None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError(f"Il registro dei conteggi {path} è illeggibile. {advice}") from None
    if version != schema["schema_version"]:
        raise ValueError(f"Il registro dei conteggi {path} è di un'altra versione dello schema del questionario: "
                         "i nuovi conteggi non sono confrontabili con quelli già pubblicati. "
                         "Non cancellare il registro: chiedere assistenza")
    unknown = [name for name in folders if name not in content["folders"]]
    if unknown:
        raise ValueError(f"Conteggi non presenti nel registro: {', '.join(unknown)}. Forse un'esecuzione si è "
                         "interrotta. Se non sono mai stati condivisi, cancellare quelle cartelle e ripetere; "
                         "altrimenti non fare altri conteggi. Se è una cartella creata a mano, spostarla altrove")
    return content


def _write_registry(path: Path, registry: dict) -> None:
    """Atomic replacement: an interruption leaves the previous registry intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    for left in path.parent.glob(".registro-*.tmp"):  # left by a run stopped halfway
        left.unlink(missing_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".registro-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(registry, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def build_tables(records: list[dict], schema: dict, municipalities: dict[str, str], registry: dict):
    """Update registry["municipalities"]; return (sample rows, count rows, state of each municipality)."""
    questions = answer_questions(schema)
    published = registry["municipalities"]
    sample, counts_rows, states = [], [], {}
    for code, name in sorted(municipalities.items()):
        mine = [r for r in records if r["municipality_istat"] == code]
        states[code], entry, shown = _update(published.get(code), mine, questions)
        if entry:
            published[code] = {**entry, "rows": _rows(code, name, shown, questions)}
        if code in published:
            counts_rows += published[code]["rows"]
        sample.append([code, name, *([published[code]["n"], "ok"] if code in published
                                     else [BELOW_MIN, INSUFFICIENT])])
    return sample, counts_rows, states


def aggregate(file: Path, data_dir: Path, *, schema: dict | None = None,
              municipalities: dict[str, str] | None = None,
              now: datetime | None = None) -> dict:
    """Validate then aggregate; raises ValueError when the export or the registry is not valid."""
    schema = schema or load_schema()
    municipalities = municipalities if municipalities is not None else load_municipalities()
    result = check_file(file, schema=schema, municipalities=municipalities)
    if result["status"] != "OK":
        raise ValueError("Il file non supera il controllo: eseguire 'epah questionario controlla'")
    base = data_dir / AGGREGATE_DIR
    if base.resolve().is_relative_to((data_dir / RESERVED).resolve()):
        raise ValueError("La destinazione non può stare dentro riservato/")
    test = result.get("test_form", False)
    registry_path = data_dir / RESERVED / "questionario" / REGISTRY_NAME
    registry = {"municipalities": {}} if test else _read_registry(registry_path, base, schema)
    sample, counts_rows, states = build_tables(result["records"], schema, municipalities, registry)
    stamp = (TEST_PREFIX if test else "") + (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    out, suffix = base / stamp, 1
    while out.exists():
        suffix += 1
        out = base / f"{stamp}-{suffix}"
    out.mkdir(parents=True)
    try:
        _write_csv(out / "conteggi_per_comune.csv", COUNT_HEADER, counts_rows)
        _write_csv(out / "campione_per_comune.csv", ["istat_code", "comune", "n_risposte", "stato"], sample)
        (out / "LEGGIMI.txt").write_text(README, encoding="utf-8", newline="\n")
        manifest = {
            "schema_version": schema["schema_version"], "software_version": __version__,
            "status": "technical_draft_do_not_publish", "scientific_approval": False,
            "publication_allowed": False,
            "nature": "descriptive_counts_not_prevalence_estimates",
            "generated_at": (now or datetime.now()).isoformat(timespec="seconds"),
            # only what the tables already show: never the responses still to be counted
            "n_responses": sum(row[2] for row in sample if row[2] != BELOW_MIN),
            "insufficient_municipalities": [row[0] for row in sample if row[2] == BELOW_MIN],
            "suppression_rule": RULE,
            "input_sha256": result["sha256"],
            "input_format": result["source"],
            "test_data": test,
            "outputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted(out.iterdir())},
        }
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8", newline="\n")
        if not test:
            registry["folders"].append(out.name)
            _write_registry(registry_path, registry)
    except BaseException:  # counts missing from the registry must not stay on disk
        shutil.rmtree(out, ignore_errors=True)
        raise

    def names(state):
        return [municipalities[code] for code, value in states.items() if value == state]

    summary = {"responses": len(result["records"]), "updated": len(names("updated")),
               "unchanged": sum(value not in ("updated", "below") for value in states.values()),
               "below": len(names("below")), "waiting": names("waiting"), "withdrawn": names("withdrawn"),
               "excluded": result.get("excluded_rows", 0)}
    return {"folder": out, "manifest": manifest, "summary": summary}
