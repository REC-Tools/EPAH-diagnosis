"""Shared output for the `fonte_*_v0_5.py` commands: one folder, one table, one manifest.

Reader: whoever adds a source to `epah fonti`. Every source writes
`work/fonti/<prefisso>-AAAAMMGG-HHMMSS/` atomically (hidden stage, then rename),
with `<tabella>.csv` (one row per Comune, 27 rows, `codice_istat` first) and a
`manifest.json` whose `"preview"` block lets the Dashboard per Comune show the
values without further code (see `online_previews_v0_5._generic`).

Fixed rules: status `technical_draft_do_not_publish`, `publication_allowed`
false, no ranking, no score. A Comune the source does not cover gets an empty
value flagged as missing: a missing value is never a zero.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from .directory_publication import staged_directory
from .online_previews_v0_5 import ITEM_COLUMNS
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
MISSING = "Dato mancante nella fonte: non vale zero."


def registry(path: Path = ROOT / "data" / "municipalities.csv") -> dict[str, str]:
    """{codice ISTAT a 6 cifre: nome} for the 27 Comuni."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["istat_code"].strip().zfill(6): row["municipality"].strip() for row in csv.DictReader(stream)}


def default_out_dir(prefix: str, now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"{prefix}-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def item(value: str = "", detail: str = "", year: str = "", note: str = "", flag: bool = False) -> dict:
    """Display-ready cells of one preview item for one Comune."""
    return {"valore": value, "dettaglio": detail, "anno": year, "nota": note, "segnala": str(bool(flag))}


def write_preview(out_dir: Path, *, prefix: str, table: str, source: str, year: str,
                  items: list[dict], values: dict[str, dict[str, dict]], municipalities: dict[str, str],
                  extra_columns: dict[str, dict[str, str]] | None = None, manifest: dict | None = None,
                  raw_files: dict[str, bytes] | None = None, complete: bool = True,
                  now: datetime | None = None) -> dict:
    """Write the folder atomically and return the manifest.

    ``items`` lists ``{"id", "label", "note"}``; ``values[code][item_id]`` comes from `item()`.
    ``extra_columns[code]`` adds machine-readable columns (numbers, counts) after the display
    cells. ``raw_files`` are copied under `raw/` with their SHA-256 in the manifest.
    ``complete`` is False when the source itself was read only in part: the dashboard then
    ignores the folder. Comuni absent from a complete source are shown as missing values.
    """
    if not items:
        raise ValueError("Nessuna voce di anteprima dichiarata")
    unknown = sorted(set(values) - set(municipalities))
    if unknown:
        raise ValueError(f"Codici fuori dai 27 Comuni: {', '.join(unknown)}")
    extra_columns = extra_columns or {}
    extra_names = sorted({name for row in extra_columns.values() for name in row})
    header = ["codice_istat", "comune"] + [f"{entry['id']}_{column}" for entry in items for column in ITEM_COLUMNS]
    header += extra_names
    rows, covered = [], 0
    for code, name in sorted(municipalities.items()):
        cells = values.get(code, {})
        covered += code in values
        row = {"codice_istat": code, "comune": name}
        for entry in items:
            cell = cells.get(entry["id"]) or item(note=MISSING, flag=True)
            row.update({f"{entry['id']}_{column}": cell[column] for column in ITEM_COLUMNS})
        row.update({name: extra_columns.get(code, {}).get(name, "") for name in extra_names})
        rows.append(row)
    with staged_directory(out_dir) as stage:
        raw = {}
        if raw_files:
            (stage / "raw").mkdir()
            for name, data in raw_files.items():
                (stage / "raw" / name).write_bytes(data)
                raw[name] = sha256(data)
        target = stage / table
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        result = {
            **(manifest or {}),
            "status": STATUS, "publication_allowed": False, "scientific_approval": False, "no_ranking": True,
            "coverage": f"{covered}/{len(municipalities)}",
            "created_at_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "raw_sha256": raw, f"{Path(table).stem}_sha256": sha256(target.read_bytes()),
            "preview": {"prefix": prefix, "table": table, "source": source, "year": year,
                        "complete": bool(complete) and covered > 0, "items": items},
        }
        (stage / "manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    return result
