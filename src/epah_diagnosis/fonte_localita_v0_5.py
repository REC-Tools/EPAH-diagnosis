"""Share of residents living outside the main settlements, per Comune (ISTAT, census 2021).

Reader: the expert and the working group planning how to reach households. ISTAT
assigns every census section to a type of locality: 1 centre ("centro abitato"),
2 hamlet ("nucleo abitato"), 3 productive locality, 4 scattered houses ("case
sparse"). `fuori_centro` is the share of residents in types 2, 3 and 4.

It describes how scattered the population is, not energy poverty: context only.
The archive is the one already used by `epah fonti fermate-1km` (R01_21.zip): the
copy kept by that command is reused when present, otherwise it is downloaded.
Candidate preview only: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import io
from pathlib import Path
import re
import tempfile
from urllib.request import Request
import zipfile

from . import fonti_output_v0_5 as out
from .bus_stops_1km_v0_5 import MAX_ZIP_BYTES, SECTIONS_URL, SECTIONS_YEAR
from .download import save
from .https_open import urlopen
from .pochi_casi_v0_6 import THRESHOLD
from .provenance import sha256_file
from .review_workflow_v0_4 import ROOT

HELP = "residenti fuori dai centri abitati: nuclei e case sparse (ISTAT, censimento 2021, online)"
PREFIX = "localita"
TABLE = "localita_per_comune.csv"
SOURCE = "ISTAT, Basi territoriali 2021, sezioni di censimento Piemonte (R01_21.zip)"
PAGE = "https://www.istat.it/notizia/basi-territoriali-e-variabili-censuarie/"
CODES_PAGE = "https://www.istat.it/wp-content/uploads/2024/07/Descrizione-dei-dati-Basi-territoriali.pdf"
LICENCE = "CC BY 4.0 (ISTAT)"
ITEM_ID = "fuori_centro"
ITEMS = [{"id": ITEM_ID, "label": "Residenti fuori dai centri abitati (censimento 2021)",
          "note": "Residenti in nuclei abitati, case sparse e località produttive. Descrive quanto è dispersa la "
                  "popolazione: non misura la povertà energetica."}]
TYPES = {"1": "residenti_centri", "2": "residenti_nuclei", "3": "residenti_localita_produttive",
         "4": "residenti_case_sparse"}
MEMBER = re.compile(r"(^|/)SEZ_R01_21\.csv$", re.IGNORECASE)
NEEDED = ("PRO_COM", "SEZ21_ID", "TIPO_LOC", "POP21")
SMALL_POPULATION = THRESHOLD


def read_sections(archive: Path, municipalities: dict[str, str]) -> tuple[dict[str, dict[str, int]], bytes]:
    """Residents by type of locality for each Comune, and the section rows used (CSV)."""
    with zipfile.ZipFile(archive) as bundle:
        names = [n for n in bundle.namelist() if MEMBER.search(n)]
        if len(names) != 1:
            raise ValueError(f"atteso un solo file SEZ_R01_21.csv nello ZIP ISTAT, trovati {len(names)}")
        with bundle.open(names[0]) as raw:
            reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-16", newline=""), delimiter="\t")
            missing = [name for name in NEEDED if name not in (reader.fieldnames or [])]
            if missing:
                raise ValueError(f"colonne assenti nel file ISTAT: {', '.join(missing)}")
            rows = [{name: (row[name] or "").strip() for name in NEEDED} for row in reader
                    if (row["PRO_COM"] or "").strip().zfill(6) in municipalities]
    totals: dict[str, dict[str, int]] = {}
    seen = set()
    for row in rows:
        code, section = row["PRO_COM"].zfill(6), row["SEZ21_ID"]
        if not section or section in seen:
            raise ValueError(f"sezione vuota o ripetuta nel Comune {code}: {section!r}")
        seen.add(section)
        if row["TIPO_LOC"] not in TYPES or not row["POP21"].isdecimal():
            raise ValueError(f"sezione {section}: TIPO_LOC {row['TIPO_LOC']!r} o POP21 {row['POP21']!r} non validi")
        bucket = totals.setdefault(code, dict.fromkeys(TYPES.values(), 0))
        bucket[TYPES[row["TIPO_LOC"]]] += int(row["POP21"])
    kept = io.StringIO()
    writer = csv.DictWriter(kept, fieldnames=NEEDED, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return totals, kept.getvalue().encode("utf-8")


def preview_values(totals: dict[str, dict[str, int]]):
    values, extra = {}, {}
    for code, counts in sorted(totals.items()):
        population = sum(counts.values())
        if not population:
            continue  # no residents: missing, never zero
        outside = population - counts["residenti_centri"]
        small = population < SMALL_POPULATION
        note = f"meno di {SMALL_POPULATION} residenti: la quota cambia molto con poche persone" if small else ""
        values[code] = {ITEM_ID: out.item(
            f"{100 * outside / population:.1f} %".replace(".", ","),
            f"{outside} su {population} residenti: {counts['residenti_nuclei']} in nuclei, "
            f"{counts['residenti_case_sparse']} in case sparse, "
            f"{counts['residenti_localita_produttive']} in località produttive",
            SECTIONS_YEAR, note, small)}
        extra[code] = {**{k: str(v) for k, v in counts.items()}, "residenti_fuori_centro": str(outside),
                       "residenti_totali": str(population)}
    return values, extra


def kept_archive(fonti_dir: Path) -> Path | None:
    """The newest readable R01_21.zip kept by `epah fonti fermate-1km`."""
    paths = sorted(fonti_dir.glob("distanza-fermate-*/R01_21.zip"), reverse=True)
    return next((p for p in paths if zipfile.is_zipfile(p)), None)


def run(out_dir: Path, *, file: Path | None = None, fonti_dir: Path = ROOT / "work" / "fonti",
        municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 900) -> dict:
    municipalities = municipalities or out.registry()
    with tempfile.TemporaryDirectory() as scratch:
        archive, origin = file or kept_archive(fonti_dir), "file_locale"
        if archive is None:
            archive, origin = Path(scratch) / "R01_21.zip", "download_istat"
            print("Download ISTAT basi territoriali 2021 (77 MB, può richiedere alcuni minuti)", flush=True)
            with opener(Request(SECTIONS_URL, headers={"User-Agent": "EPAH-diagnosis/0.6"}), timeout=timeout) as response:
                save(response, archive, SECTIONS_URL, MAX_ZIP_BYTES)
        else:
            print(f"Uso il file ISTAT già scaricato: {archive}", flush=True)
        totals, kept = read_sections(archive, municipalities)
        digest = sha256_file(archive)
    values, extra = preview_values(totals)
    manifest = {
        "origin": origin, "source_url": SECTIONS_URL, "source_page": PAGE, "codes_page": CODES_PAGE,
        "licence": LICENCE, "archive_sha256": digest, "census_year": SECTIONS_YEAR,
        "definition": "residenti (POP21) nelle sezioni con TIPO_LOC 2, 3 o 4 / residenti di tutte le sezioni",
        "locality_types": {"1": "centro abitato", "2": "nucleo abitato", "3": "località produttiva", "4": "case sparse"},
        "not_measured": "povertà energetica, distanza dai servizi, qualità delle abitazioni",
        "overlaps": "H27 (residenti oltre 1 km da una fermata)",
        "missing_codes": sorted(set(municipalities) - set(values)),
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=SECTIONS_YEAR, items=ITEMS,
                             values=values, municipalities=municipalities, extra_columns=extra, manifest=manifest,
                             raw_files={"sezioni_usate.csv": kept})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti localita", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="R01_21.zip già scaricato (offline)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/localita-<data>")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = run(out_dir, file=args.file)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({exc}): riprova, oppure scarica R01_21.zip a mano da {PAGE} "
                       "e usa --file\n")
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"ISTAT censimento {SECTIONS_YEAR}, copertura {manifest['coverage']}")
    return 0
