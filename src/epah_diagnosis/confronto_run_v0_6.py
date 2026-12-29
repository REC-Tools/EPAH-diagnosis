"""`epah runs confronta`: what changed between two runs of the atlas (v0.6.1), read-only.

Reader: whoever wrote a report on an earlier run. When data are refreshed the
report can fall behind without anyone noticing. This lists values that changed,
appeared or went missing, indicators that came in or went out, and changes of
name, period, unit, source, nature or caution. A change is something to check,
not an error, so the exit code is 0 whatever is found.
"""
from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from .segnali_questionario_v0_5 import _safe_cell
from .sheet_text_v0_6 import CATEGORY, display_source, format_value
from .valori_citabili_v0_6 import read_run

HEADER = ("tipo", "indicatore_id", "indicatore", "codice_istat", "comune", "prima", "dopo")
MISSING = "dato mancante"
# Column of the observations, label, and how to read it.
METADATA = (("indicator_name", "nome", str), ("unit", "unità", str),
            ("source", "fonte", display_source),  # without the preview folder, new at every download
            ("data_nature", "natura del dato", str), ("spatial_detail", "dettaglio territoriale", str))


def _index(rows: list[dict]) -> dict[str, dict[str, dict]]:
    """{indicator: {code: row}}, leaving out the indicators the run did not acquire."""
    result: dict[str, dict[str, dict]] = {}
    for row in rows:
        if row["missing_reason"] != "not_acquired":
            result.setdefault(row["indicator_id"], {})[row["municipality_code"]] = row
    return result


def _shown(row: dict) -> str:
    if row["missing_reason"]:
        return MISSING
    return row["value"] if row["unit"] == CATEGORY else format_value(row["value"], row["unit"])


def _same(first: dict, second: dict) -> bool:
    if first["missing_reason"] or second["missing_reason"]:
        return bool(first["missing_reason"]) == bool(second["missing_reason"])
    if CATEGORY in (first["unit"], second["unit"]):
        return first["value"] == second["value"]
    return Decimal(first["value"]) == Decimal(second["value"])


def _caution(row: dict) -> str:
    return row.get("note", "") if row.get("note_flag") == "true" else ""


def compare(before: list[dict], after: list[dict]) -> list[dict]:
    """Differences in the order of the new run; every item has the keys of ``HEADER``."""
    old, new = _index(before), _index(after)
    changes: list[dict] = []

    def add(kind: str, row: dict, was: str, now: str, *, town: bool = True) -> None:
        changes.append(dict(zip(HEADER, (
            kind, row["indicator_id"], row["indicator_name"], row["municipality_code"] if town else "",
            row["municipality"] if town else "", was, now), strict=True)))

    for iid, rows in old.items():
        if iid not in new:
            add("indicatore uscito", next(iter(rows.values())), "presente", "assente", town=False)
    for iid, rows in new.items():
        sample = next(iter(rows.values()))
        if iid not in old:
            add("indicatore entrato", sample, "assente", "presente", town=False)
            continue
        previous = next(iter(old[iid].values()))
        for column, label, read in METADATA:
            # An older run may not have the column: nothing to compare.
            was, now = (read(r.get(column) or "") for r in (previous, sample))
            if was and now and was != now:
                add(f"{label} cambiato" if label in ("nome", "dettaglio territoriale") else f"{label} cambiata",
                    sample, was, now, town=False)
        was, now = (", ".join(sorted({r["reference_period"] for r in table.values() if r["reference_period"]}))
                    for table in (old[iid], rows))
        if was != now:
            add("periodo cambiato", sample, was or "nessuno", now or "nessuno", town=False)
        for code, row in sorted(rows.items()):
            earlier = old[iid].get(code)
            if earlier is None:
                add("valore comparso", row, "Comune assente", _shown(row))
                continue
            if not _same(earlier, row):
                kind = ("valore mancante" if row["missing_reason"]
                        else "valore comparso" if earlier["missing_reason"] else "valore cambiato")
                was, now = _shown(earlier), _shown(row)
                if was == now:  # visible only in the files, not in a report
                    kind, was, now = "valore cambiato nei decimali non mostrati", earlier["value"], row["value"]
                add(kind, row, was, now)
            if "note_flag" in earlier and _caution(earlier) != _caution(row):
                add("avvertenza cambiata", row, _caution(earlier) or "nessuna", _caution(row) or "nessuna")
        for code in sorted(set(old[iid]) - set(rows)):
            add("valore mancante", old[iid][code], _shown(old[iid][code]), "Comune assente")
    return changes


def render(changes: list[dict], before: str, after: str) -> str:
    lines = [f"Confronto fra la run {before} (prima) e la run {after} (dopo)."]
    if not changes:
        return "\n".join([*lines, "Nessuna differenza nei valori, nei periodi, nelle unità e nelle fonti."])
    counts: dict[str, int] = {}
    for item in changes:
        counts[item["tipo"]] = counts.get(item["tipo"], 0) + 1
    lines += [f"  {kind}: {count}" for kind, count in counts.items()]
    current = None
    for item in changes:
        if item["indicatore_id"] != current:
            current = item["indicatore_id"]
            lines += ["", f"{item['indicatore']} ({current})"]
        place = f"{item['comune']}: " if item["comune"] else ""
        if item["tipo"] in ("indicatore entrato", "indicatore uscito"):
            lines.append(f"  {item['tipo']}")
        else:
            lines.append(f"  {item['tipo']} | {place}{item['prima']} -> {item['dopo']}")
    lines += ["", "Una differenza è un avviso da verificare, non un errore. Per un report già scritto: "
              "epah report controlla FILE.docx"]
    return "\n".join(lines)


def write_csv(changes: list[dict], path: Path) -> None:
    """Same list for Excel (`;`, UTF-8 with BOM); an existing file is never overwritten."""
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";", lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows([_safe_cell(item[key]) for key in HEADER] for item in changes)


def pick(first: Path | None, second: Path | None, base: Path) -> tuple[Path, Path]:
    """The two runs to compare: given ones, else the latest successful as "after" and the one before it."""
    from .local_runs_v0_5 import SUCCESS, is_synthetic, newest_first
    if first is not None and second is not None:
        return first, second
    good = [path for path, receipt in newest_first(base)
            if receipt.get("status") in SUCCESS and not is_synthetic(path)]
    if first is not None:
        good = [path for path in good if path.name != first.name]
        if good:
            return first, good[0]
    elif len(good) >= 2:
        return good[1], good[0]
    raise ValueError(f"Servono due run riuscite in {base}: vedi 'epah runs elenco'")


def run(first: Path | None, second: Path | None, base: Path, csv_out: Path | None = None) -> str:
    paths = []
    for path in pick(first, second, base):
        # A bare name is a run of the usual folder.
        path = path if path.is_dir() else base / path
        if not (path / "review" / "observations.csv").is_file():
            raise ValueError(f"{path} non è una run riuscita dell'atlante")
        paths.append(path)
    changes = compare(*(read_run(path)[0] for path in paths))
    if csv_out is not None:
        write_csv(changes, csv_out)
    return render(changes, *(path.name for path in paths))
