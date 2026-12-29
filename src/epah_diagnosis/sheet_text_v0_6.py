"""Reading text of the municipal sheets: rounding, comparison with the other
municipalities and plain labels.

Display only: CSV and data files keep the original values. No rank, score or
weighting; the median is the middle value among municipalities, unweighted.
The drawing code and the PDF audit both take their strings from here.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
import re
from statistics import median

VALUE_ROWS = 14
SOURCE_ROWS = 28
CATEGORY = "categoria"
THEMES = {
    "Demografia": "Persone e redditi", "Economia": "Persone e redditi",
    "Edifici": "Casa ed energia", "Abitazione": "Casa ed energia",
    "Clima": "Clima",
    "Territorio": "Territorio e servizi", "Servizi": "Territorio e servizi",
}
THEME_ORDER = ("Persone e redditi", "Casa ed energia", "Clima", "Territorio e servizi")
WHOLE_UNITS = {"min", "m", "GG", "°C·giorno"}


def pages_per_sheet(indicators: int) -> int:
    """Value pages plus source pages."""
    if indicators < 1:
        raise ValueError("Una scheda comunale richiede almeno un indicatore")
    return -(-indicators // VALUE_ROWS) + -(-indicators // SOURCE_ROWS)


def _italian(number: Decimal, decimals: int) -> str:
    step = Decimal(1).scaleb(-decimals)
    if 0 < number < step / 2:
        return "<" + _italian(step, decimals)
    shown = f"{number.quantize(step, rounding=ROUND_HALF_UP):,.{decimals}f}"
    return shown.translate(str.maketrans(",.", ".,"))


def format_number(value: str, unit: str) -> str:
    return _italian(Decimal(value), 0 if unit in WHOLE_UNITS else 1)


def _suffix(unit: str) -> tuple[str, str]:
    """Short unit printed beside the value and the qualifier printed under the name."""
    if unit.startswith("%"):
        return "%", unit[1:].strip()
    match = re.fullmatch(r"(.*?)\s*\((.*)\)", unit)
    return (match[1], match[2]) if match else (unit, "")


def format_value(value: str, unit: str) -> str:
    short = _suffix(unit)[0]
    return format_number(value, unit) + (" " + short if short else "")


def shown_value(row: dict) -> str:
    if row["missing_reason"] == "not_acquired":
        return "Non acquisito"
    if row["missing_reason"]:
        return "Dato mancante"
    if row["unit"] == CATEGORY:
        return row["value"]
    return format_value(row["value"], row["unit"])


def format_counts(numerator: str, denominator: str) -> str:
    if not numerator:
        return ""
    pair = (Decimal(numerator), Decimal(denominator))
    shown = " su ".join(_italian(number.quantize(Decimal(1), rounding=ROUND_HALF_UP), 0)
                        for number in pair)
    if all(number == number.to_integral_value() for number in pair):
        return shown
    return f"circa {shown} (stima)"


def display_source(source: str) -> str:
    """Drop commands, preview folders and pilot labels; they stay in the evidence ledger."""
    parts = []
    for part in source.split(" · "):
        part = re.sub(r"\s*tramite epah\b.*", "", part).strip()
        if part and not re.match(r"(epah|anteprima|pilota)\b", part):
            parts.append(part)
    return " · ".join(parts)


def comparisons(per_code: dict[str, list[dict]]) -> dict[str, dict]:
    values: dict[str, list[str]] = {}
    units: dict[str, str] = {}
    for records in per_code.values():
        for row in records:
            units[row["indicator_id"]] = row["unit"]
            found = values.setdefault(row["indicator_id"], [])
            if not row["missing_reason"]:
                found.append(row["value"])
    return {key: {"unit": units[key], "values": found, "towns": len(per_code)}
            for key, found in values.items()}


def comparison_text(row: dict, summary: dict) -> str:
    values, unit = summary["values"], summary["unit"]
    if len(values) < 2 or (unit == CATEGORY and row["missing_reason"]):
        return "confronto non disponibile"
    if unit == CATEGORY:
        return f"stessa classe: {Counter(values)[row['value']]} su {len(values)}"
    numbers = [Decimal(value) for value in values]
    shown = " · ".join(format_number(str(number), unit)
                       for number in (min(numbers), median(numbers), max(numbers)))
    if len(values) < summary["towns"]:
        shown += f" ({len(values)} Comuni)"
    return shown


def ordered(records: list[dict]) -> list[tuple[str, dict]]:
    """Rows grouped by theme; a group unknown here keeps its own name."""
    themes = list(THEME_ORDER)
    for row in records:
        theme = THEMES.get(row["family"], row["family"])
        if theme not in themes:
            themes.append(theme)
    return [(theme, row) for theme in themes for row in records
            if THEMES.get(row["family"], row["family"]) == theme]


def detail_text(row: dict) -> str:
    parts = [row["reference_period"] or "Periodo non acquisito"]
    qualifier = _suffix(row["unit"])[1]
    if qualifier:
        parts.append(qualifier)
    counts = format_counts(row["numerator"], row["denominator"])
    if counts:
        parts.append(counts)
    return " · ".join(parts)


def caution_text(row: dict) -> str:
    """Printed caution of a value flagged by its source; other notes stay in the CSV and the atlas."""
    if row.get("note_flag") != "true":
        return ""
    # The PDF font has no typographic minus sign.
    note = (row.get("note") or "valore da leggere con cautela.").replace("\u2212", "-")
    return "Attenzione: " + note


def value_pages(records: list[dict], summaries: dict[str, dict]) -> list[list[tuple[str, str, str, str, str, str]]]:
    """Per page, rows of (theme heading or '', name, detail, caution or '', value, comparison)."""
    rows = ordered(records)
    pages = []
    for start in range(0, len(rows), VALUE_ROWS):
        previous, page = None, []
        for theme, row in rows[start:start + VALUE_ROWS]:
            page.append(("" if theme == previous else theme, row["indicator_name"], detail_text(row), caution_text(row),
                         shown_value(row), comparison_text(row, summaries[row["indicator_id"]])))
            previous = theme
        pages.append(page)
    return pages


def nature_text(row: dict, summary: dict | None = None) -> str:
    """'stima, cella di griglia (9 valori diversi per 27 Comuni)'; '' for older observations."""
    if not row.get("data_nature"):
        return ""
    text = f"{row['data_nature']}, {row['spatial_detail']}"
    values = (summary or {}).get("values", [])
    # Comuni in the same cell share one number: their difference cannot be seen in the source.
    if row["spatial_detail"] == "cella di griglia" and values:
        text += f" ({len(set(values))} valori diversi per {len(values)} Comuni)"
    return text


def source_pages(records: list[dict], universes: dict[str, str],
                 summaries: dict[str, dict] | None = None) -> list[list[tuple[str, str]]]:
    """Per page, (name, universe, nature and source) in the same order as the value pages."""
    entries = []
    for _, row in ordered(records):
        universe = universes.get(row["indicator_id"], "")
        # "Fonte aperta" is the editorial placeholder for an undeclared universe.
        parts = [f"Universo: {universe}."] if universe and universe != "Fonte aperta" else []
        nature = nature_text(row, (summaries or {}).get(row["indicator_id"]))
        if nature:
            parts.append(f"Dato: {nature}.")
        source = display_source(row["source"])
        period = row["reference_period"] or "periodo non acquisito"
        parts.append(f"Fonte: {source}" + ("" if period in source else f", {period}"))
        entries.append((row["indicator_name"], " ".join(parts)))
    return [entries[start:start + SOURCE_ROWS] for start in range(0, len(entries), SOURCE_ROWS)]
