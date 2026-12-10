"""Public register of the working group's validations (`docs/v0_5_convalide_enti.json`).

Reader: reviewers of the site who need to know which body validated what and
when. Only validations the bodies agreed to cite in public go in the register;
the written evidence stays in the project's internal documentation. A
validation never changes the status of the outputs: they stay
`technical_draft_do_not_publish`, without scientific approval.
"""
from __future__ import annotations

from datetime import date
import html
import json
from pathlib import Path

REGISTER_PATH = Path(__file__).resolve().parents[2] / "docs" / "v0_5_convalide_enti.json"
REGISTER_LABEL = "docs/v0_5_convalide_enti.json"
SCHEMA_VERSION = "0.5-convalide-enti-1"
_MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre")


def load(path: Path = REGISTER_PATH) -> list[dict]:
    """Return the validations, newest first; [] when the register is missing. Invalid entries raise ValueError."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"{REGISTER_LABEL}: schema_version diverso da {SCHEMA_VERSION}")
    entries = []
    for entry in payload.get("convalide", []):
        oggetto = entry.get("oggetto")
        if not (isinstance(entry.get("ente"), str) and entry["ente"].strip() and isinstance(oggetto, list)
                and oggetto and all(isinstance(o, str) and o.strip() for o in oggetto)):
            raise ValueError(f"{REGISTER_LABEL}: voce incompleta (servono ente e oggetto)")
        date.fromisoformat(str(entry.get("data")))
        entries.append(entry)
    return sorted(entries, key=lambda e: e["data"], reverse=True)


def italian_date(value: str) -> str:
    day = date.fromisoformat(value)
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def html_block(entries: list[dict]) -> str:
    """A short panel listing the validations; empty string when there are none."""
    if not entries:
        return ""
    items = "".join(
        f"<li><strong>{html.escape(e['ente'])}</strong>, {html.escape(italian_date(e['data']))}: "
        f"{html.escape('; '.join(e['oggetto']))}.</li>" for e in entries)
    return ('<section class="panel" id="convalide"><h2>Convalide degli enti</h2>'
            f"<ul>{items}</ul><p class=\"meta\">Registro: {html.escape(REGISTER_LABEL)}. Le convalide non "
            "cambiano lo stato delle uscite: restano bozze tecniche, senza approvazione scientifica.</p></section>")
