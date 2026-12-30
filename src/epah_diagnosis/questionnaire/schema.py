"""Load the versioned questionnaire schema and the municipality registry."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from ..review_workflow_v0_4 import ROOT

SCHEMA_PATH = Path(__file__).with_name("schema_v0_4.json")
REGISTRY_PATH = ROOT / "data" / "municipalities.csv"
# Columns that carry no answer: excluded from the aggregated counts.
NON_ANSWER = ("response_id", "municipality_istat", "consent")
NOT_ANSWERED = "non_risposto"
NONE = "none"  # in a multiple choice, the answer that excludes all the others


def load_schema(path: Path = SCHEMA_PATH) -> dict:
    schema = json.loads(path.read_text(encoding="utf-8"))
    ids = [q["id"] for q in schema["questions"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Schema non valido: identificativi di domanda duplicati")
    for q in schema["questions"]:
        if q["type"] == "multiple_choice" and not (q["required"] and any(v["value"] == NONE for v in q["values"])):
            raise ValueError(f"Schema non valido: {q['id']} deve essere obbligatoria e avere la risposta '{NONE}'")
    return schema


def columns(schema: dict) -> list[str]:
    return [q["id"] for q in schema["questions"]]


def load_municipalities(path: Path = REGISTRY_PATH) -> dict[str, str]:
    """ISTAT code (6 digits, as text) -> municipality name; read-only."""
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["istat_code"].strip(): row["municipality"].strip()
                for row in csv.DictReader(handle)}


def _groups(schema: dict) -> list[dict]:
    return [g for q in schema["questions"] if q["type"] == "municipality" for g in q.get("groups", [])]


def load_places(schema: dict, path: Path = REGISTRY_PATH) -> dict[str, str]:
    """Answers allowed for the municipality: the smallest towns are one answer only.

    In a town with few residents the answers together could point to one family, so its
    name is never collected.
    """
    places = load_municipalities(path)
    for group in _groups(schema):
        for code in group["municipalities"]:
            if places.pop(code, None) is None:
                raise ValueError(f"Schema non valido: Comune {code} assente dal registro o ripetuto nei gruppi")
        places[group["value"]] = group["label_it"]
    return places


def count_towns(schema: dict, places: dict[str, str]) -> int:
    """Number of municipalities behind the allowed answers."""
    sizes = {g["value"]: len(g["municipalities"]) for g in _groups(schema)}
    return sum(sizes.get(code, 1) for code in places)


def answer_questions(schema: dict) -> list[dict]:
    return [q for q in schema["questions"] if q["id"] not in NON_ANSWER]
