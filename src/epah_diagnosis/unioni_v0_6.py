"""Comune -> local body of the EPAH application (`docs/v0_6_comuni_unioni.json`).

Reader: an Unione Montana that wants to see only its own Comuni in the
per-Comune dashboard. The mapping only filters the list of Comuni: values,
medians and context are still computed on all 27 Comuni.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REGISTER_PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_6_comuni_unioni.json"
SCHEMA_VERSION = "0.6-comuni-unioni-1"
_CODE = re.compile(r"^\d{6}$")


def load(path: Path = REGISTER_PATH) -> dict[str, str]:
    """Return {ISTAT code: ente}; reject a malformed register."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Registro Comuni-Unioni: schema atteso {SCHEMA_VERSION}")
    mapping: dict[str, str] = {}
    for row in payload.get("comuni", []):
        code, ente = row.get("codice_istat"), row.get("ente")
        if not isinstance(code, str) or not _CODE.match(code):
            raise ValueError(f"Registro Comuni-Unioni: codice ISTAT non valido {code!r}")
        if not isinstance(ente, str) or not ente.strip():
            raise ValueError(f"Registro Comuni-Unioni: ente mancante per {code}")
        if code in mapping:
            raise ValueError(f"Registro Comuni-Unioni: codice duplicato {code}")
        mapping[code] = ente.strip()
    return mapping


def for_codes(codes: list[str | None], path: Path = REGISTER_PATH) -> dict[str, str] | None:
    """Mapping restricted to the snapshot's Comuni; None if it covers none of them.

    The synthetic example has fictitious codes, so it gets no filter.
    """
    if not Path(path).is_file():
        return None
    mapping = load(path)
    found = {code: mapping[code] for code in codes if code in mapping}
    return found or None
