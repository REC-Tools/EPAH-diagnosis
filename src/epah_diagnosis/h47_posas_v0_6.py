"""H47 (residents aged 0-11) review ZIP from the ISTAT POSAS file, built locally.

Reader: the maintainer and Enercade, who need the ZIP that the atlas reads from
`work/dati-reali/h47/`. It replaces the retired GitHub workflow and runs the same
three scripts: source check, 27-Comune preview, independent audit. The original
ISTAT ZIP is kept next to the result, because ISTAT overwrites the file at the
same address. The SHA-256 of the source must match the reviewed one in
`config/sources.json`: a republished file stops the command until it is reviewed.
Candidate preview only, no approval.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import zipfile
from urllib.request import Request

from .ape_fg_bridge_v0_5 import install
from .directory_publication import staged_directory
from .download import save
from .https_open import urlopen
from .review_workflow_v0_4 import ROOT

SOURCE_ID = "istat_posas"
SOURCE_NAME = "POSAS_2026_it_Comuni.zip"
REVIEW_NAME = "posas-2026-h47-technical-review.zip"
REFERENCE_DATE = "2026-01-01"
MAX_ZIP_BYTES = 100 * 1024 * 1024
MEMBERS = ("source_observation.json", "h47_independent_reproduction_audit.json",
           "h47_preview/population_0_11_preview.csv", "h47_preview/qa.json", "h47_preview/manifest.json")


def reviewed_source(registry: Path = ROOT / "config/sources.json") -> dict:
    """The POSAS entry of the source registry, with the SHA-256 of the reviewed file."""
    for source in json.loads(registry.read_text(encoding="utf-8"))["sources"]:
        if source["id"] == SOURCE_ID:
            return source
    raise ValueError(f"Fonte {SOURCE_ID} assente da {registry}")


def _script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(out_dir: Path, *, file: Path | None = None, source: dict | None = None,
          registry: Path = ROOT / "data/municipalities.csv", opener=urlopen, timeout: int = 300) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when every check passes."""
    source = source or reviewed_source()
    with staged_directory(out_dir) as stage:
        original = stage / SOURCE_NAME
        if file is not None:
            shutil.copyfile(file, original)
        else:
            url = source["data_url"]
            with opener(Request(url, headers={"User-Agent": "EPAH-diagnosis/0.6"}), timeout=timeout) as response:
                save(response, original, url, MAX_ZIP_BYTES)
        found = hashlib.sha256(original.read_bytes()).hexdigest()
        if found != source["sha256"]:
            raise ValueError(
                f"il file ISTAT non è quello verificato: SHA-256 {found}, atteso {source['sha256']}. "
                "ISTAT può averlo ripubblicato: confrontare i valori e aggiornare config/sources.json "
                "con una PR prima di usarlo")
        observation = _script("check_posas_2026_source_v0_3").check_source(original)
        (stage / MEMBERS[0]).write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")
        prepare = _script("prepare_population_0_11_v0_3")
        text, member, member_sha = prepare.read_csv_from_zip(original)
        rows = prepare.compute_child_shares(text, prepare.read_registry(registry), require_sex_columns=True)
        prepare.write_outputs(stage / "h47_preview", rows, original, registry, member, member_sha,
                              REFERENCE_DATE, sex_totals_verified=True)
        audit = _script("audit_posas_h47_reproduction_v0_3").audit(
            original, stage, registry, expected_source_sha256=source["sha256"])
        (stage / MEMBERS[1]).write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")
        package = stage / "h47"
        package.mkdir()
        with zipfile.ZipFile(package / REVIEW_NAME, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name in MEMBERS:
                bundle.write(stage / name, name)
    return audit


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"residenti-0-11-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti residenti-0-11", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/residenti-0-11-<data>")
    parser.add_argument("--file", type=Path, help=f"{SOURCE_NAME} già scaricato")
    parser.add_argument("--installa", action="store_true",
                        help="Copia lo ZIP di revisione in work/dati-reali/h47 se la cartella è vuota")
    parser.add_argument("--dati-dir", type=Path, default=ROOT / "work" / "dati-reali")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        audit = build(out_dir, file=args.file)
        print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'h47' / REVIEW_NAME}")
        print(f"H47 residenti 0-11 anni: {audit['municipality_coverage']} Comuni, quota complessiva "
              f"{audit['weighted_share_0_11_pct']}%")
        if args.installa:
            print(f"Installato in {install(out_dir / 'h47', args.dati_dir / 'h47')}")
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    return 0
