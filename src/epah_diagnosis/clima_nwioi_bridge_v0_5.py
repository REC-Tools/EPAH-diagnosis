"""H03 (HDD) and H04 (CDD) technical previews from the ARPA Piemonte NWIOI grids.

Reader: the expert and Enercade, who need the H03/H04 atlas slots filled
without calling the extraction scripts by hand. This bridge only chains parts
that already exist and stay unchanged: `scripts/extract_nwioi_hdd_2025_v0_3.py`
(NetCDF -> daily Tmin/Tmax per Comune -> H03) and
`scripts/prepare_cdd_eurostat_2025_v0_3.py` (same daily file -> H04).

The official ARPA 0/1 regional mask is mandatory and no direct URL for it has
been verified, so it is always supplied with `--maschera`. Boundaries come from
`data/geography/municipalities_2026.geojson` (never written here) or, if that is
missing and valid, from the pilot bundle. An incomplete year or any failed
check stops the run with BLOCKED: no value is invented. Technical draft only.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import urllib.request

from .directory_publication import staged_directory
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
TMIN_URL = "https://www.arpa.piemonte.it/static/data/NWIOItminDAY.nc"
TMAX_URL = "https://www.arpa.piemonte.it/static/data/NWIOItmaxDAY.nc"
DATASET_PAGE = "https://www.arpa.piemonte.it/scheda-informativa/dataset-griglia-nwioi"
GEOJSON_COMMAND = "uv run --locked python scripts/acquire_municipality_boundaries.py"
SCRIPTS = ROOT / "scripts"


class Blocked(ValueError):
    """A prerequisite is missing or a check failed; the message is user-facing Italian."""


def _load(name: str):
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path) -> Path:
    """Stream ``url`` to ``target``; a truncated transfer is never kept."""
    part = target.with_name(target.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as out:
            expected = response.headers.get("Content-Length")
            shutil.copyfileobj(response, out, 1 << 20)
        size = part.stat().st_size
        if size == 0 or (expected and int(expected) != size):
            raise Blocked(f"Download incompleto di {url}: {size} byte ricevuti, attesi {expected}")
        part.replace(target)
    except OSError as exc:
        raise Blocked(f"Download di {url} non riuscito ({type(exc).__name__}: {exc}). "
                      "Scaricare i file a mano e usare --tmin FILE --tmax FILE.") from exc
    finally:
        part.unlink(missing_ok=True)
    return target


def resolve_boundaries(explicit: Path | None, root: Path = ROOT, dati_dir: Path | None = None) -> tuple[Path, dict[str, str]]:
    """First usable municipal polygon file; BLOCKED with the exact command if none."""
    extractor = _load("extract_nwioi_hdd_2025_v0_3")
    registry = _load("prepare_hdd_eurostat_2025_v0_3").read_registry(root / "data/municipalities.csv")
    dati_dir = dati_dir or root / "work" / "dati-reali"
    candidates = [explicit] if explicit else [root / "data/geography/municipalities_2026.geojson",
                                              dati_dir / "pilota" / "municipality_profile.geojson"]
    problems = []
    for path in candidates:
        if not path.is_file():
            problems.append(f"{path} assente")
            continue
        try:
            extractor._validate_geometries(path, registry)
            return path, registry
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            problems.append(f"{path} non utilizzabile ({exc})")
    raise Blocked("Poligoni comunali ISTAT 2026 non disponibili: " + "; ".join(problems)
                  + f". Generarli con: {GEOJSON_COMMAND}")


def build(out_dir: Path, *, year: int = 2025, tmin: Path | None = None, tmax: Path | None = None,
          mask: Path | None = None, boundaries: Path | None = None, root: Path = ROOT,
          dati_dir: Path | None = None, fetch=download, now: datetime | None = None) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    if mask is None:
        raise Blocked("Manca la maschera regionale NWIOI 0/1 di ARPA Piemonte, input obbligatorio: senza "
                      "di essa le celle fuori dal Piemonte (interpolazioni non attendibili) non sono "
                      f"escluse. Nessun URL diretto verificato: scaricarla a mano dalla pagina {DATASET_PAGE} "
                      "(sezione dei file del dataset) e rilanciare con --maschera FILE.")
    for label, path in (("maschera", mask), ("tmin", tmin), ("tmax", tmax)):
        if path is not None and not Path(path).is_file():
            raise Blocked(f"File {label} non trovato: {path}")
    geojson, _ = resolve_boundaries(boundaries, root, dati_dir)
    registry_path = root / "data/municipalities.csv"
    if tmin is None or tmax is None:
        fetched = out_dir.parent / f"{out_dir.name}-originali"
        fetched.mkdir(parents=True, exist_ok=True)
        if tmin is None:
            print(f"Download {TMIN_URL}", flush=True)
            tmin = fetch(TMIN_URL, fetched / "NWIOItminDAY.nc")
        if tmax is None:
            print(f"Download {TMAX_URL}", flush=True)
            tmax = fetch(TMAX_URL, fetched / "NWIOItmaxDAY.nc")
    extractor = _load("extract_nwioi_hdd_2025_v0_3")
    cdd = _load("prepare_cdd_eurostat_2025_v0_3")
    with staged_directory(out_dir) as stage:
        argv = ["--tmin-netcdf", str(tmin), "--tmax-netcdf", str(tmax), "--mask-netcdf", str(mask),
                "--boundaries-geojson", str(geojson), "--registry", str(registry_path),
                "--reference-year", str(year), "--out-dir", str(stage / "estrazione")]
        _run(extractor.main, argv, "Estrazione H03")
        _run(cdd.main, ["--normalized-daily-csv", str(stage / "estrazione" / extractor.OUTPUT_CSV),
                        "--original-tmin-netcdf", str(tmin), "--original-tmax-netcdf", str(tmax),
                        "--registry", str(registry_path), "--reference-year", str(year),
                        "--out-dir", str(stage / "h04")], "Calcolo H04")
        shutil.copytree(stage / "estrazione" / "h03_preview", stage / "h03")
        shutil.rmtree(stage / "estrazione" / "h03_preview")
        summary = {
            "status": STATUS, "result": "h03_h04_preview_ready", "reference_year": year,
            "sources": {"tmin": TMIN_URL, "tmax": TMAX_URL, "dataset_page": DATASET_PAGE,
                        "license_reported": "CC BY 2.5 Italia"},
            "originals_sha256": {"tmin_netcdf": sha256(tmin), "tmax_netcdf": sha256(tmax),
                                 "mask_netcdf": sha256(mask)},
            "original_file_names": {"tmin_netcdf": Path(tmin).name, "tmax_netcdf": Path(tmax).name,
                                    "mask_netcdf": Path(mask).name},
            "boundaries_sha256": sha256(geojson),
            "note": "Una cella NWIOI 0,125 gradi per Comune, senza media areale né correzione di quota; "
                    "H03/H04 non sono i gradi-giorno normativi DPR 412.",
            "mapping_verified": False, "scientific_approval": False, "publication_allowed": False,
        }
        (stage / "riepilogo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")
    return summary


def _run(main, argv: list[str], label: str) -> None:
    """Call a script main; its argparse exits and printouts become BLOCKED errors."""
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stderr(buffer):
            code = main(argv)
    except SystemExit as stop:
        raise Blocked(f"{label} fermata: {buffer.getvalue().strip() or stop.code}") from None
    if code not in (0, None):
        raise Blocked(f"{label} fermata (codice {code})")


def install(package: Path, dati_dir: Path) -> list[Path]:
    """Copy h03/ and h04/ into empty data-folder slots; never overwrite, all or nothing."""
    slots = [dati_dir / "h03", dati_dir / "h04"]
    for slot in slots:
        if not slot.is_dir():
            raise FileNotFoundError(f"Cartella {slot} assente: creare la cartella dati con 'epah dati init'")
        if any(p for p in slot.iterdir() if not p.name.startswith(".")):
            raise FileExistsError(f"{slot} non è vuota: svuotarla a mano prima di installare nuovi H03/H04")
    for slot in slots:
        for item in (package / slot.name).iterdir():
            shutil.copy2(item, slot / item.name)
    return slots


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"clima-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti clima", description=__doc__.splitlines()[0])
    parser.add_argument("--anno", type=int, default=2025, help="Anno civile completo (predefinito 2025)")
    parser.add_argument("--maschera", type=Path, help="Maschera regionale NWIOI 0/1 di ARPA (obbligatoria)")
    parser.add_argument("--tmin", type=Path, help="NWIOItminDAY.nc già scaricato")
    parser.add_argument("--tmax", type=Path, help="NWIOItmaxDAY.nc già scaricato")
    parser.add_argument("--confini", type=Path, help="GeoJSON dei Comuni (predefinito data/geography)")
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/clima-<data>")
    parser.add_argument("--installa", action="store_true",
                        help="Copia i pacchetti in work/dati-reali/h03 e h04 se le cartelle sono vuote")
    parser.add_argument("--dati-dir", type=Path, default=ROOT / "work" / "dati-reali")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        summary = build(out_dir, year=args.anno, tmin=args.tmin, tmax=args.tmax, mask=args.maschera,
                        boundaries=args.confini, dati_dir=args.dati_dir)
        print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir}/h03 e {out_dir}/h04 (anno {summary['reference_year']})")
        if args.anno != 2025:
            print("ATTENZIONE: l'atlante v0.4 accetta H03/H04 solo per il 2025.")
        if args.installa:
            for slot in install(out_dir, args.dati_dir):
                print(f"Installato in {slot}")
    except Blocked as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    return 0
