"""One plain sentence per indicator: what it measures and what it does not say.

Reader: someone who is not a statistician. The sentences come from
`docs/v0_7_frasi_indicatori.json`; they go with the technical definition and
never replace it. An indicator without a sentence is shown without one.
"""
from __future__ import annotations

import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_7_frasi_indicatori.json"
SCHEMA_VERSION = "0.7-frasi-indicatori-1"


def load(path: Path = PATH) -> dict[str, dict[str, str]]:
    """{indicator id: {"misura": …, "non_dice": …}}; empty if the file is not installed."""
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Frasi degli indicatori: schema atteso {SCHEMA_VERSION}")
    for name, item in payload["frasi"].items():
        if set(item) != {"misura", "non_dice"} or not all(isinstance(t, str) and t.strip() for t in item.values()):
            raise ValueError(f"Frasi degli indicatori: voce non valida per {name}")
    return payload["frasi"]
