"""Single registry of the atlas indicators (`config/atlas_indicators.json`).

Reader: the maintainer and future agents who add an indicator to the atlas of
the 27 Comuni. The registry lists, in display order, the 16 indicators of the
v0.4 core (builder order) and the open-source indicators approved for the
atlas (`epah fonti` + `epah decisioni`). For each one it records name, unit,
group, type, origin, the `epah fonti` command and the reading direction used
by the Signals page.

This module only reads and validates the registry. Since v0.6 PR 2 the v0.4
editorial catalog, evidence ledger, run contract, municipal sheets and browser
checks derive their admitted indicators and counts from it; the builders still
produce only the core until open-source indicators enter the atlas. The
procedure to add an indicator is in `docs/v0_6_aggiungere_indicatore.md`.
Outputs stay `technical_draft_do_not_publish`: no score, no ranking.
"""
from __future__ import annotations

import json
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "config" / "atlas_indicators.json"
REGISTRY_LABEL = "config/atlas_indicators.json"
SCHEMA_VERSION = "0.6-atlas-indicators-1"
ORIGINS = ("nucleo_v0_4", "fonte_aperta")
TYPES = ("numeric", "categorical")
DIRECTIONS = ("higher", "lower", "categoria", "contesto", None)
REQUIRED = ("id", "nome", "unita", "gruppo", "tipo", "origine", "comando", "verso", "natura", "dettaglio")
# What kind of number it is and the finest level at which the source gives it (v0.6.1): a report
# must not compare a projection with a count, nor two Comuni that share the same grid cell.
NATURES = ("misura", "stima", "proiezione", "norma", "elenco amministrativo")
DETAILS = ("Comune", "sezione di censimento", "cella di griglia", "punto")


def load(path: Path = REGISTRY_PATH) -> list[dict]:
    """Return the indicators in display order; raise ValueError on any inconsistency."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"{REGISTRY_LABEL}: schema_version diverso da {SCHEMA_VERSION}")
    if payload.get("scientific_approval") is not False or payload.get("no_composite_score") is not True:
        raise ValueError(f"{REGISTRY_LABEL}: deve dichiarare scientific_approval false e no_composite_score true")
    items = payload.get("indicatori")
    if not isinstance(items, list) or not items:
        raise ValueError(f"{REGISTRY_LABEL}: elenco 'indicatori' vuoto")
    seen = set()
    for item in items:
        missing = [key for key in REQUIRED if key not in item]
        if missing:
            raise ValueError(f"{REGISTRY_LABEL}: voce {item.get('id')!r} senza {', '.join(missing)}")
        iid = item["id"]
        if not isinstance(iid, str) or not iid.strip() or iid in seen:
            raise ValueError(f"{REGISTRY_LABEL}: id mancante o ripetuto: {iid!r}")
        seen.add(iid)
        if not isinstance(item["nome"], str) or not item["nome"].strip():
            raise ValueError(f"{REGISTRY_LABEL}: {iid} senza nome")
        if item["origine"] not in ORIGINS or item["tipo"] not in TYPES or item["verso"] not in DIRECTIONS:
            raise ValueError(f"{REGISTRY_LABEL}: {iid} ha origine, tipo o verso non ammessi")
        if item["natura"] not in NATURES or item["dettaglio"] not in DETAILS:
            raise ValueError(f"{REGISTRY_LABEL}: {iid} ha natura o dettaglio non ammessi "
                             f"(natura: {', '.join(NATURES)}; dettaglio: {', '.join(DETAILS)})")
        if item["origine"] == "fonte_aperta" and not str(item["comando"] or "").startswith("epah fonti "):
            raise ValueError(f"{REGISTRY_LABEL}: {iid} da fonte aperta senza comando 'epah fonti ...'")
        if item["origine"] == "nucleo_v0_4" and item["comando"] is not None:
            raise ValueError(f"{REGISTRY_LABEL}: {iid} del nucleo non ha un comando 'epah fonti'")
    origins = [item["origine"] for item in items]
    if origins != sorted(origins, key=ORIGINS.index):
        raise ValueError(f"{REGISTRY_LABEL}: prima gli indicatori del nucleo, poi quelli da fonti aperte")
    return items


def core_ids(items: list[dict] | None = None) -> list[str]:
    """IDs of the v0.4 core, in builder order."""
    return [item["id"] for item in (items if items is not None else load()) if item["origine"] == "nucleo_v0_4"]


def open_ids(items: list[dict] | None = None) -> list[str]:
    """IDs of the approved open-source indicators, in display order."""
    return [item["id"] for item in (items if items is not None else load()) if item["origine"] == "fonte_aperta"]
