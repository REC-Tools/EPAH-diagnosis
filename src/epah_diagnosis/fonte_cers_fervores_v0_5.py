"""Which of the 27 Comuni are founding members of the energy community CERS Fervores.

Reader: whoever looks for what each Comune has already joined. Source: the list "I soci
fondatori" on the public page of the foundation. It says who founded it, not who joined
later nor what the community does about energy poverty. No ranking, no score.
"""
from __future__ import annotations

import argparse
from datetime import date
import html
import http.client
from pathlib import Path
import re
import unicodedata

from . import fonti_output_v0_5 as out
from .download import fetch
from .https_open import urlopen

HELP = "Comuni soci fondatori della comunità energetica CERS Fervores (fervores.it, online)"
PREFIX = "cers-fervores"
TABLE = "cers_fervores_per_comune.csv"
SOURCE = "Fondazione CERS Fervores, elenco dei soci fondatori"
PAGE_URL = "https://fervores.it/chi-siamo"
USER_AGENT = "EPAH-diagnosis/0.6 (bot)"  # without "bot" the site sends a page without text
FOUNDED = "20/12/2024"
MAX_BYTES = 5 * 1024 * 1024
ITEM_ID = "cers_fervores"
NOTE = ("Dice chi ha fondato la comunità energetica: un Comune può avere aderito successivamente o partecipare "
        "tramite la propria Unione Montana. Non misura la povertà energetica né i benefici per le famiglie.")
ITEMS = [{"id": ITEM_ID, "label": "Adesione alla comunità energetica CERS Fervores", "note": NOTE}]


def _norm(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def founders(data: bytes, municipalities: dict[str, str]) -> set[str]:
    """ISTAT codes listed after the title "I soci fondatori"; an unexpected page is an error."""
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", data.decode("utf-8", errors="replace"))
    text = _norm(html.unescape(re.sub(r"<[^>]+>", " ", page)))
    _, title, section = text.partition("i soci fondatori")
    if not title:
        raise ValueError(f"{PAGE_URL}: sezione 'I soci fondatori' non trovata, la pagina è cambiata")
    listed = len(re.findall(r"\bcomune di\b", section))
    if not listed:
        raise ValueError(f"{PAGE_URL}: nessun Comune tra i soci fondatori, la pagina è cambiata")
    found = {code for code, name in municipalities.items()
             if re.search(rf"\bcomune di {re.escape(_norm(name))}\b", section)}
    if len(found) != listed:
        raise ValueError(f"{PAGE_URL}: elencati {listed} Comuni ma {len(found)} riconosciuti tra i 27: "
                         "controllare la pagina")
    return found


def run(out_dir: Path, *, file: Path | None = None, municipalities: dict[str, str] | None = None,
        today: date | None = None, timeout: int = 60, opener=urlopen) -> dict:
    municipalities = municipalities or out.registry()
    today = today or date.today()
    data = file.read_bytes() if file else fetch(PAGE_URL, source="CERS Fervores",
                                                headers={"User-Agent": USER_AGENT},
                                                max_bytes=MAX_BYTES, timeout=timeout, opener=opener)
    found = founders(data, municipalities)
    read = f"fondazione costituita il {FOUNDED}; elenco letto il {today:%d/%m/%Y}"
    values = {code: {ITEM_ID: out.item("Socio fondatore" if code in found else "Non tra i fondatori",
                                       read, str(today.year))} for code in municipalities}
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=str(today.year),
                             items=ITEMS, values=values, municipalities=municipalities,
                             manifest={"schema_version": "0.5-cers-fervores-1", "source_url": PAGE_URL,
                                       "origin": "file_locale" if file else "online",
                                       "founding_comuni": len(found),
                                       "not_founding_codes": sorted(set(municipalities) - found)},
                             raw_files={"fervores_chi_siamo.html": data})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti cers-fervores", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="Pagina 'Chi siamo' già salvata in HTML")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/cers-fervores-<data>")
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file, timeout=args.timeout)
    except (ValueError, OSError, RuntimeError, http.client.HTTPException) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Comuni soci fondatori: {manifest['founding_comuni']}/27; "
          f"non tra i fondatori: {', '.join(manifest['not_founding_codes']) or 'nessuno'}")
    return 0
