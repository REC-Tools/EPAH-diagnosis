"""Share of households renting their home in 2021 (V05-19) for the atlas, from the reviewed source pack.

Reader: the maintainer and the municipal technicians. The definition and the
calculation of V05-19 (100 x RENT / ALL, ISTAT 2021, original counts, six
residuals kept) were approved with reservations on 2026-11-24
(`docs/v0_4_rent_decision_20261124.json`). This command does not calculate
anything new: it runs the same audited preview (`rent_preview_v0_5.derive` on the
source-review pack, after `audit_hub`) and checks that the November decision
still matches the data (evidence fingerprint). Only then it writes the standard
`epah fonti` preview read by `epah decisioni` and the atlas.

It stops when the pack is missing, when the originals changed or when the
decision no longer matches: nothing is recalculated in silence. The share is
historical (2021, not 2025) and is not an energy-poverty prevalence.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path

from . import fonti_output_v0_5 as out
from .review_workflow_v0_4 import ROOT

HELP = "V05-19: quota di famiglie in affitto 2021 dal pacchetto fonti revisionato (offline)"
PREFIX = "affitto"
TABLE = "affitto_per_comune.csv"
ITEM_ID = "quota_affitto"
DEFAULT_PACK = Path("work/source-review")
DEFAULT_DECISION = Path("docs/v0_4_rent_decision_20261124.json")
CATALOGS = (Path("docs/v0_5_indicator_contracts.json"), Path("docs/v0_5_housing_contracts.json"))
NOTE = ("Quota storica 2021 (non 2025), calcolata come 100 × famiglie in affitto / famiglie totali sui conteggi "
        "originali ISTAT; famiglie senza tetto escluse; precisione dei conteggi decimali ancora da chiarire. "
        "Non misura la povertà energetica.")
ITEMS = [{"id": ITEM_ID, "label": "Famiglie in affitto (2021)", "note": NOTE}]
MISSING_PACK = ("pacchetto delle fonti non trovato in '{pack}'. È quello usato per la decisione del 24/11/2026: "
                "ricrearlo con `epah methodology tenure-acquire` e `epah methodology source-portal` "
                "(docs/v0_5_tenure_intake.md), oppure indicarne il percorso con --source-pack")


def _decimal_pct(value: str) -> str:
    return f"{Decimal(value):.1f}".replace(".", ",") + " %"


def _plain(value: str) -> str:
    text = format(Decimal(value).normalize(), "f")
    return text.replace(".", ",")


def preview_values(diagnostics: dict, municipalities: dict[str, str]):
    values, extra = {}, {}
    for row in diagnostics["rows"]:
        code = row["geo_code"]
        if code not in municipalities:
            continue
        note = ""
        if row["has_residual"]:
            note = (f"Residuo originale famiglie totali − (proprietà + affitto + altro) = {row['residual']}, "
                    "conservato senza correzione.")
        values[code] = {ITEM_ID: out.item(
            value=_decimal_pct(row["value"]),
            detail=f"{_plain(row['rent'])} famiglie in affitto su {_plain(row['all'])} (censimento 2021)",
            year="2021", note=note, flag=bool(row["has_residual"]))}
        extra[code] = {"famiglie_affitto": row["rent"], "famiglie_totali": row["all"],
                       "famiglie_proprieta": row["own"], "famiglie_altro_titolo": row["oth_or"],
                       "quota_affitto_pct": row["value"], "residuo": row["residual"]}
    return values, extra


def calculate(pack: Path, decision_path: Path, catalogs=CATALOGS) -> tuple[dict, dict, dict]:
    """(snapshot, preview diagnostics, approved decision): the November preview, re-checked."""
    from .indicator_dashboard_v0_5 import load_catalogs, load_json
    from .rent_decision_v0_5 import validate_decision
    from .rent_preview_v0_5 import derive
    from .source_review_hub_audit_v0_5 import audit_hub
    if not (pack / "snapshot.json").is_file():
        raise ValueError(MISSING_PACK.format(pack=pack))
    audit_hub(pack)
    snapshot = load_json((pack / "snapshot.json").read_bytes())
    if snapshot.get("input_kind") == "synthetic_declared":
        raise ValueError("il pacchetto delle fonti è sintetico: serve quello reale")
    contract = load_catalogs([ROOT / c if not Path(c).is_absolute() else Path(c) for c in catalogs])[0]["V05-19"]
    _, diagnostics = derive(pack, snapshot, contract["source"]["url"])
    if not decision_path.is_file():
        raise ValueError(f"decisione V05-19 non trovata: {decision_path}")
    approved = validate_decision(load_json(decision_path.read_bytes()), diagnostics, contract)
    return snapshot, diagnostics, approved


def run(out_dir: Path, *, source_pack: Path = DEFAULT_PACK, decision: Path = DEFAULT_DECISION,
        municipalities: dict[str, str] | None = None, catalogs=CATALOGS) -> dict:
    municipalities = municipalities or out.registry()
    source_pack = source_pack if source_pack.is_absolute() else ROOT / source_pack
    decision = decision if decision.is_absolute() else ROOT / decision
    snapshot, diagnostics, approved = calculate(source_pack, decision, catalogs)
    audited = {m["istat_code"] for m in snapshot["municipalities"]}
    if audited != set(municipalities):
        raise ValueError("i Comuni del pacchetto delle fonti non coincidono con i 27 del registro")
    values, extra = preview_values(diagnostics, municipalities)
    manifest = {
        "indicator_id": "V05-19", "definition": diagnostics["formula"], "period": diagnostics["period"],
        "target_analysis_year": diagnostics["target_analysis_year"],
        "residual_definition": diagnostics["residual_definition"], "residual_count": diagnostics["residual_count"],
        "universe": diagnostics["universe"], "source_sha256": diagnostics["source_sha256"],
        "decision": {"file": decision.name, "approved_by": approved["approved_by"],
                     "decided_on": approved["decided_on"], "decision": approved["decision"],
                     "reservations": approved["reservations"], "evidence_sha256": approved["evidence_sha256"]},
        "not_measured": "povertà energetica; anno obiettivo 2025",
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE,
                             source="ISTAT, Censimento permanente 2021 (titolo di godimento, DF_DCSS_HUDW_1_COM)",
                             year="2021", items=ITEMS, values=values, municipalities=municipalities,
                             extra_columns=extra, manifest=manifest, raw_files={})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti affitto", description=__doc__.splitlines()[0])
    parser.add_argument("--source-pack", type=Path, default=DEFAULT_PACK,
                        help=f"Pacchetto delle fonti revisionato (predefinito {DEFAULT_PACK.as_posix()})")
    parser.add_argument("--decision", type=Path, default=DEFAULT_DECISION,
                        help=f"Decisione V05-19 (predefinita {DEFAULT_DECISION.as_posix()})")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/affitto-<data>")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, source_pack=args.source_pack, decision=args.decision)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"V05-19 2021, copertura {manifest['coverage']}, residui conservati {manifest['residual_count']}; "
          f"decisione del {manifest['decision']['decided_on']} ancora coerente con i dati")
    return 0
