"""ADD-HOUSING-01 preview (dwellings not occupied by residents) from ISTAT 2023 sections.

Reader: the expert and Enercade, who need the housing atlas slot filled from
the public ISTAT section release instead of hand-written normalised files.
Fields from the official layout: A2 dwellings occupied by residents, A3 empty
or occupied only by non-residents, A8 total dwellings. Sections are summed per
municipality; the run stops unless A2 + A3 equals A8 for every municipality, so
no category is assumed. "Not occupied by residents" is not vacancy and not
second homes. The existing prepare_v0_3_housing_candidates.py builds the
package; reference date 2023-12-31. Candidate preview only, no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import zipfile
from urllib.request import Request

from .ape_fg_bridge_v0_5 import _prepare_module, install
from .directory_publication import staged_directory
from .download import save
from .excel_reading_v0_7 import open_workbook
from .https_open import urlopen
from .istat_section_source_review_v0_5 import _identifier
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
ZIP_URL = "https://esploradati.istat.it/databrowser/DWL/PERMPOP/SUBCOM/Dati_regionali_2023.zip"
REFERENCE_DATE = "2023-12-31"
MEMBER = re.compile(r"(^|/)R01[^/]*2023[^/]*\.xlsx$", re.I)
MAX_ZIP_BYTES = 600 * 1024 * 1024


def _registry(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["istat_code"].strip(): row["municipality"].strip() for row in csv.DictReader(stream)}


def extract_piemonte(archive: Path, target_dir: Path) -> Path:
    with zipfile.ZipFile(archive) as bundle:
        names = [n for n in bundle.namelist() if MEMBER.search(n)]
        if len(names) != 1:
            listed = ", ".join(sorted(bundle.namelist())[:40])
            raise ValueError(f"Atteso un solo file Piemonte R01 2023 .xlsx nello ZIP, trovati {len(names)}. "
                             f"Contenuto: {listed}")
        info = bundle.getinfo(names[0])
        if info.file_size > 300 * 1024 * 1024:
            raise ValueError("File regionale anomalo: oltre 300 MB")
        target = target_dir / Path(names[0]).name
        with bundle.open(info) as source, target.open("wb") as stream:
            shutil.copyfileobj(source, stream)
    return target


def municipal_totals(workbook: Path, registry: dict[str, str]) -> dict[str, dict[str, int]]:
    book = open_workbook(workbook, workbook.name)
    try:
        if not book.worksheets:
            raise ValueError(f"{workbook.name}: nessun foglio nel file Excel")
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        header = next(sheet.iter_rows(values_only=True), ())
        need = ("PROCOM", "SEZ21_ID", "A2", "A3", "A8")
        if not set(need) <= set(header) or len(set(header)) != len(header):
            raise ValueError(f"Colonne attese {need} assenti o duplicate nel file ISTAT")
        index = {name: header.index(name) for name in need}
        totals: dict[str, dict[str, int]] = {}
        seen = set()
        for row in sheet.iter_rows(min_row=2, values_only=True):
            if all(v is None for v in row):
                continue
            code = _identifier(row[index["PROCOM"]], 6)
            if code not in registry:
                continue
            section = _identifier(row[index["SEZ21_ID"]])
            if (code, section) in seen:
                raise ValueError(f"Sezione ripetuta {code}/{section}")
            seen.add((code, section))
            bucket = totals.setdefault(code, {"A2": 0, "A3": 0, "A8": 0, "sections": 0})
            for field in ("A2", "A3", "A8"):
                value = row[index[field]]
                if isinstance(value, str) and re.fullmatch(r"\d+", value.strip()):
                    value = int(value.strip())
                if type(value) is not int or value < 0:
                    raise ValueError(f"Valore non intero in {field} per {code}/{section}: {value!r}")
                bucket[field] += value
            bucket["sections"] += 1
    finally:
        book.close()
    missing = sorted(set(registry) - set(totals))
    if missing:
        raise ValueError(f"Comuni senza sezioni nel file: {missing}")
    wrong = {c: t for c, t in totals.items() if t["A2"] + t["A3"] != t["A8"]}
    if wrong:
        raise ValueError(f"A2 + A3 diverso da A8 per {sorted(wrong)}: categorie da rivedere a mano")
    return totals


def build(out_dir: Path, *, archive: Path | None = None, workbook: Path | None = None,
          registry: Path = ROOT / "data/municipalities.csv", opener=urlopen, timeout: int = 600) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    with staged_directory(out_dir) as stage:
        return _fill(stage, archive=archive, workbook=workbook, registry=registry, opener=opener,
                     timeout=timeout)


def _fill(out_dir: Path, *, archive: Path | None, workbook: Path | None, registry: Path, opener,
          timeout: int) -> dict:
    origin = "file_locale"
    if workbook is None:
        if archive is None:
            archive = out_dir / "Dati_regionali_2023.zip"
            print("Download ISTAT dati per sezione 2023 (ZIP regionale, può richiedere alcuni minuti)", flush=True)
            request = Request(ZIP_URL, headers={"User-Agent": "EPAH-diagnosis/0.5"})
            with opener(request, timeout=timeout) as response:
                save(response, archive, ZIP_URL, MAX_ZIP_BYTES)
            origin = ZIP_URL
        workbook = extract_piemonte(archive, out_dir)
    names = _registry(registry)
    totals = municipal_totals(workbook, names)
    normalised = out_dir / "abitazioni_normalizzate.csv"
    with normalised.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, lineterminator="\n", fieldnames=(
            "municipality_code", "municipality", "reference_date", "data_scope", "group", "count"))
        writer.writeheader()
        for code, t in sorted(totals.items()):
            for group, count in (("occupied_by_residents", t["A2"]),
                                 ("not_occupied_by_residents", t["A3"]), ("total", t["A8"])):
                writer.writerow({"municipality_code": code, "municipality": names[code],
                                 "reference_date": REFERENCE_DATE, "data_scope": "all_census_dwellings",
                                 "group": group, "count": count})
    code = _prepare_module().main(["--indicator", "dwellings_not_occupied_by_residents",
                                   "--normalized-csv", str(normalised), "--original-export", str(workbook),
                                   "--registry", str(registry), "--out-dir", str(out_dir / "abitazioni")])
    if code != 0:
        raise RuntimeError("Lo script delle abitazioni non ha prodotto l'anteprima")
    qa = json.loads((out_dir / "abitazioni" / "qa.json").read_text(encoding="utf-8"))["qa"]
    summary = {"status": STATUS, "origin": origin, "workbook": workbook.name,
               "reference_date": REFERENCE_DATE, "fields": {"A2": "occupate da residenti",
               "A3": "vuote o occupate solo da non residenti", "A8": "totale abitazioni"},
               "sections_used": sum(t["sections"] for t in totals.values()),
               "weighted_share_pct": qa["weighted_share_pct"], "total_dwellings": qa["total_denominator"],
               "not_vacancy": "Non occupate da residenti non significa sfitte né seconde case",
               "scientific_approval": False, "publication_allowed": False}
    (out_dir / "riepilogo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    return summary


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"abitazioni-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti abitazioni", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--zip", type=Path, help="ZIP Dati_regionali_2023 già scaricato")
    source.add_argument("--xlsx", type=Path, help="File R01 Piemonte 2023 già estratto")
    parser.add_argument("--installa", action="store_true",
                        help="Copia il pacchetto in work/dati-reali/abitazioni se la cartella è vuota")
    parser.add_argument("--dati-dir", type=Path, default=ROOT / "work" / "dati-reali")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        summary = build(out_dir, archive=args.zip, workbook=args.xlsx)
        print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'abitazioni'}")
        print(f"Abitazioni 31/12/2023: {summary['total_dwellings']}, non occupate da residenti "
              f"{summary['weighted_share_pct']}% (non significa sfitte)")
        if args.installa:
            print(f"Installato in {install(out_dir / 'abitazioni', args.dati_dir / 'abitazioni')}")
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    return 0
