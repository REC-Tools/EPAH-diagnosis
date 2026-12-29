"""Household size by municipality from the ISTAT permanent census (EPAH H32, partial).

Reader: the expert and Enercade, who need a first public, no-agreement source
on vulnerable household structures for the 27 municipalities (EPAH Handbook 1,
indicator "vulnerable persons or households"). This intake covers only what
the dataflow publishes: one-person households and households of five or more
members. It does not identify elderly people living alone or lone parents.

Two requests at most (structure, data), no retries, no other network access.
Categories are recognised from the official Italian labels in the structure;
if they are not unambiguous the run stops with a codebook instead of guessing.
Output is a technical candidate preview: never canonical data, never a ranking.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request
import xml.etree.ElementTree as ET

from .download import save
from .https_open import urlopen
from .pochi_casi_v0_6 import THRESHOLD
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
SCHEMA_VERSION = "0.5-istat-household-size-1"
FLOW = "DF_DCSS_FAMIGLIE_TV_1"
FLOW_VERSION = "1.0"
BASE = "https://esploradati.istat.it/SDMXWS/rest"
METADATA_URL = f"{BASE}/dataflow/IT1/{FLOW}/{FLOW_VERSION}/?detail=Full&references=Descendants"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
SMALL_DENOMINATOR = THRESHOLD  # households; values are shown but flagged for caution
_TOTAL = re.compile(r"^\s*(totale|total|tutte|all)\b", re.I)
_SIZE = re.compile(r"^\s*(\d+)\s*(component\w*|person\w*|members?)?\s*(e\s+pi[uù]|o\s+pi[uù]|e\s+oltre|and\s+more|or\s+more|\+)?", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def registry(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    entries = {}
    for row in rows:
        code, name = (row.get("istat_code") or "").strip(), (row.get("municipality") or "").strip()
        if not re.fullmatch(r"\d{6}", code) or not name or code in entries:
            raise ValueError(f"Riga non valida nel registro dei Comuni: {row}")
        entries[code] = name
    if len(entries) != 27:
        raise ValueError(f"Attesi 27 Comuni, trovati {len(entries)}")
    return entries


def parse_structure(raw: bytes) -> tuple[list[str], dict[str, dict[str, str]]]:
    """Dimension order (without time) and Italian labels per dimension."""
    root = ET.fromstring(raw)
    structures = []
    for node in root.iter():
        if _local(node.tag) != "DataStructure":
            continue
        dims, links = [], {}
        for dim in node.iter():
            if _local(dim.tag) == "Dimension" and dim.get("id") and (dim.get("position") or "").isdigit():
                dims.append((int(dim.get("position")), dim.get("id")))
                for ref in dim.iter():
                    if _local(ref.tag) == "Ref" and ref.get("class") == "Codelist" and ref.get("id"):
                        links[dim.get("id")] = ref.get("id")
        if dims:
            structures.append((sorted(dims), links))
    if len(structures) != 1:
        raise ValueError("La struttura ISTAT non contiene esattamente una DataStructure")
    dims, links = structures[0]
    names = [name for _, name in dims]
    if not {"FREQ", "REF_AREA"} <= set(names):
        raise ValueError(f"Struttura senza FREQ/REF_AREA: {names}")
    labels: dict[str, dict[str, str]] = {}
    for codelist in root.iter():
        if _local(codelist.tag) != "Codelist" or codelist.get("id") not in links.values():
            continue
        found = {}
        for code in codelist:
            if _local(code.tag) != "Code" or not code.get("id"):
                continue
            texts = {(n.get(XML_LANG) or "")[:2].lower(): (n.text or "").strip()
                     for n in code if _local(n.tag) == "Name"}
            found[code.get("id")] = texts.get("it") or texts.get("en") or next(iter(texts.values()), "")
        for dim, ref in links.items():
            if ref == codelist.get("id"):
                labels[dim] = found
    return names, labels


def data_url(dimensions: list[str], codes: list[str]) -> str:
    key = ["" for _ in dimensions]
    key[dimensions.index("FREQ")] = "A"
    key[dimensions.index("REF_AREA")] = "+".join(sorted(codes))
    return f"{BASE}/data/IT1,{FLOW},{FLOW_VERSION}/{quote('.'.join(key), safe='.+')}"


def _classify(label: str, code: str) -> tuple[str, int | None]:
    if _TOTAL.match(label) or code.upper() in {"TOTAL", "T", "TOT"}:
        return "total", None
    match = _SIZE.match(label)
    if match:
        return ("open" if match.group(3) else "exact"), int(match.group(1))
    return "unknown", None


def find_size_dimension(rows: list[dict], labels: dict[str, dict[str, str]],
                        fixed: set[str]) -> tuple[str, dict[str, tuple[str, int | None]]]:
    """The one varying dimension whose labels are household sizes plus a total."""
    varying = {}
    for column in rows[0]:
        if column in fixed or column in {"OBS_VALUE", "TIME_PERIOD", "DATAFLOW"} or column.startswith(("OBS_", "NOTE_", "UNIT_")):
            continue
        values = {row[column] for row in rows}
        if len(values) > 1:
            varying[column] = values
    candidates = []
    for column, values in varying.items():
        classes = {v: _classify(labels.get(column, {}).get(v, ""), v) for v in values}
        kinds = [kind for kind, _ in classes.values()]
        if kinds.count("total") == 1 and "unknown" not in kinds and any(k == "exact" for k in kinds):
            candidates.append((column, classes))
    others = [c for c in varying if c not in {name for name, _ in candidates}]
    if len(candidates) != 1 or others:
        raise ValueError("Non riesco a riconoscere senza ambiguità la dimensione 'numero di componenti' "
                         f"(candidate: {[c for c, _ in candidates]}; altre dimensioni variabili: {others}). "
                         "Vedere codebook.json: serve una mappatura rivista a mano.")
    return candidates[0]


def build_table(raw_csv: Path, municipalities: dict[str, str],
                labels: dict[str, dict[str, str]]) -> tuple[list[dict], dict]:
    with raw_csv.open(encoding="utf-8-sig", newline="") as stream:
        rows = [r for r in csv.DictReader(stream)]
    if not rows or not {"REF_AREA", "TIME_PERIOD", "OBS_VALUE"} <= set(rows[0]):
        raise ValueError("La risposta ISTAT non è un SDMX-CSV con REF_AREA, TIME_PERIOD, OBS_VALUE")
    rows = [r for r in rows if r["REF_AREA"].strip() in municipalities and r.get("FREQ", "A") == "A"]
    years = defaultdict(set)
    for r in rows:
        years[r["TIME_PERIOD"].strip()].add(r["REF_AREA"].strip())
    complete = sorted(y for y, codes in years.items() if len(codes) == 27)
    if not complete:
        raise ValueError(f"Nessun anno con tutti i 27 Comuni; anni presenti: {sorted(years)}")
    year = complete[-1]
    rows = [r for r in rows if r["TIME_PERIOD"].strip() == year]
    dimension, classes = find_size_dimension(rows, labels, {"FREQ", "REF_AREA"})
    total_code = next(c for c, (k, _) in classes.items() if k == "total")
    one = [c for c, (k, n) in classes.items() if k == "exact" and n == 1]
    large = [c for c, (k, n) in classes.items() if n is not None and n >= 5]
    if len(one) != 1 or not large:
        raise ValueError("Mancano le categorie '1 componente' o '5 e più' nelle etichette ISTAT")
    opens = sorted(n for k, n in classes.values() if k == "open")
    if len(opens) > 1 or (opens and any(k == "exact" and n >= opens[0] for k, n in classes.values())):
        raise ValueError("Categorie aperte sovrapposte (es. '5' e '5 e più'): mappatura da rivedere")
    values: dict[str, dict[str, float]] = defaultdict(dict)
    for r in rows:
        text = r["OBS_VALUE"].strip()
        if text == "":
            continue
        code = r[dimension]
        if code in values[r["REF_AREA"].strip()]:
            raise ValueError(f"Osservazione duplicata per {r['REF_AREA']} / {code}")
        values[r["REF_AREA"].strip()][code] = float(text)
    # ISTAT omits rows for empty cells. When the size classes form a partition
    # (1..m exact plus one "m+1 e più") and the published classes already add up
    # exactly to the total, every absent class can only be zero.
    sizes = {c: (k, n) for c, (k, n) in classes.items() if k != "total"}
    exact = sorted(n for k, n in sizes.values() if k == "exact")
    open_sizes = [n for k, n in sizes.values() if k == "open"]
    partition = (exact == list(range(1, len(exact) + 1)) and open_sizes == [len(exact) + 1])
    table = []
    for istat, name in sorted(municipalities.items()):
        got = dict(values.get(istat, {}))
        total = got.get(total_code)
        rebuilt = []
        absent = [c for c in sorted(sizes) if c not in got]
        if partition and total is not None and absent:
            published = sum(got[c] for c in sizes if c in got)
            if abs(published - total) < 0.5:
                rebuilt = absent
                got.update({c: 0.0 for c in absent})
        singles = got.get(one[0])
        big = sum(got[c] for c in large) if all(c in got for c in large) else None
        row = {"codice_istat": istat, "comune": name, "anno": year,
               "famiglie_totali": _int(total), "famiglie_1_componente": _int(singles),
               "famiglie_5_e_piu_componenti": _int(big),
               "quota_1_componente_pct": _pct(singles, total),
               "quota_5_e_piu_pct": _pct(big, total),
               "denominatore_piccolo": bool(total is not None and total < SMALL_DENOMINATOR),
               "zeri_ricostruiti": " ".join(rebuilt),
               "stato": STATUS}
        table.append(row)
    missing = [r["codice_istat"] for r in table if r["famiglie_totali"] is None]
    codebook = {"dimension": dimension, "year": year, "years_complete_27": complete,
                "codes": {c: {"label": labels.get(dimension, {}).get(c, ""), "class": k, "size": n}
                          for c, (k, n) in sorted(classes.items())},
                "total_code": total_code, "one_member_code": one[0], "five_plus_codes": sorted(large),
                "municipalities_without_total": missing,
                "absent_rows_rule": ("absent size classes set to 0 only when the published classes "
                                     "sum exactly to the total" if partition else
                                     "size classes are not a partition: absent rows stay empty"),
                "zero_cells_rebuilt": {r["codice_istat"]: r["zeri_ricostruiti"].split()
                                       for r in table if r["zeri_ricostruiti"]}}
    return table, codebook


def _int(value):
    return None if value is None else int(round(value))


def _pct(part, total):
    return None if part is None or not total else round(100 * part / total, 1)


def _fetch(url: str, target: Path, accept: str, timeout: int, opener=urlopen) -> None:
    request = Request(url, headers={"Accept": accept, "User-Agent": "EPAH-diagnosis-H32/0.5"})
    try:
        with opener(request, timeout=timeout) as response:
            save(response, target, url, MAX_BYTES)
    except HTTPError as exc:
        raise RuntimeError(f"ISTAT HTTP {exc.code}: {exc.read(300).decode('utf-8', 'replace')}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Errore di rete verso ISTAT: {exc}") from exc
    if target.stat().st_size < 20:
        raise RuntimeError(f"Risposta vuota da {url}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


PREFIX = "istat-famiglie"
MAX_BYTES = 200 * 1024 * 1024
TABLE = "famiglie_per_comune.csv"
# Preview items (same block as the `fonte_*` commands). H32_1 enters the atlas as context
# (maintainer decision, 2026-12-14); H32_5 stays a Dashboard per Comune preview.
PREVIEW_ITEMS = [
    {"id": "H32_1", "label": "Famiglie di una sola persona",
     "note": "Non indica l'età: non sono necessariamente anziani soli."},
    {"id": "H32_5", "label": "Famiglie di 5 o più componenti", "note": ""},
]


def _decimal_pct(text: str) -> str:
    return f"{float(text):.1f}".replace(".", ",") + " %"


def preview_cells(row: dict) -> dict[str, str]:
    """`H32_1_*` and `H32_5_*` display cells; a missing share stays empty (never zero)."""
    small = "Meno di 100 famiglie: percentuale fragile. " if row["denominatore_piccolo"] else ""
    rebuilt = f"Zeri ricostruiti da ISTAT: {row['zeri_ricostruiti']}. " if row["zeri_ricostruiti"] else ""
    cells = {}
    for iid, share, count, extra in (("H32_1", "quota_1_componente_pct", "famiglie_1_componente",
                                      "Non indica l'età: non sono necessariamente anziani soli."),
                                     ("H32_5", "quota_5_e_piu_pct", "famiglie_5_e_piu_componenti", rebuilt)):
        present = row[share] not in (None, "")
        cells.update({
            f"{iid}_valore": _decimal_pct(row[share]) if present else "",
            f"{iid}_dettaglio": f"{row[count]} su {row['famiglie_totali']} famiglie" if present else "",
            f"{iid}_anno": str(row["anno"] or ""),
            f"{iid}_nota": (small + extra) if present else "Dato mancante nella fonte: non vale zero.",
            f"{iid}_segnala": str(bool(small) or not present)})
    return cells


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"istat-famiglie-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def acquire(out_dir: Path, *, registry_path: Path = ROOT / "data/municipalities.csv",
            structure_file: Path | None = None, data_file: Path | None = None,
            timeout: int = 180, opener=urlopen) -> dict:
    """Write a new evidence folder; offline when both local files are given."""
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError(f"Destinazione già esistente: {out_dir}")
    if (structure_file is None) != (data_file is None):
        raise ValueError("Per la modalità offline servono sia --structure-file sia --data-file")
    municipalities = registry(registry_path)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".epah-h32-", dir=out_dir.parent) as temporary:
        work = Path(temporary) / "intake"
        work.mkdir()
        structure = work / "ISTAT_struttura_famiglie.xml"
        raw = work / "ISTAT_famiglie_originale.csv"
        if structure_file is not None:
            shutil.copyfile(structure_file, structure)
            shutil.copyfile(data_file, raw)
            origin, url = "file_locali_forniti", None
        else:
            print("Richiesta 1/2: struttura del dataflow ISTAT", flush=True)
            _fetch(METADATA_URL, structure, "application/vnd.sdmx.structure+xml;version=2.1", timeout, opener)
        dimensions, labels = parse_structure(structure.read_bytes())
        if data_file is None:
            url = data_url(dimensions, list(municipalities))
            print("Richiesta 2/2: dati per i 27 Comuni", flush=True)
            _fetch(url, raw, "application/vnd.sdmx.data+csv;version=1.0.0", timeout, opener)
            origin = "api_istat_sdmx"
        try:
            table, codebook = build_table(raw, municipalities, labels)
        except ValueError:
            # Keep the evidence and a codebook of what ISTAT returned, then stop.
            _json(work / "codebook.json", {"status": "mapping_needed", "dimensions": dimensions,
                                           "labels": labels})
            _publish(work, out_dir)
            raise
        table = [{"codice_istat": r["codice_istat"], "comune": r["comune"], **preview_cells(r), **r}
                 for r in table]
        fields = list(table[0])
        with (work / TABLE).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
        _json(work / "codebook.json", {"status": "mapped_from_istat_labels", **codebook})
        coverage = sum(r["famiglie_totali"] is not None for r in table)
        manifest = {"schema_version": SCHEMA_VERSION, "status": STATUS,
                    "epah_indicator": "H32 (parziale): famiglie di 1 componente e di 5 o più",
                    "not_measured": "anziani soli, monogenitori, reddito o povertà energetica",
                    "source_flow": FLOW, "origin": origin, "api_data_url": url,
                    "api_metadata_url": METADATA_URL if origin == "api_istat_sdmx" else None,
                    "reference_year": codebook["year"], "coverage": f"{coverage}/27",
                    "acquired_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "registry_sha256": _sha(registry_path),
                    "files_sha256": {p.name: _sha(p) for p in sorted(work.iterdir())},
                    "scientific_approval": False, "publication_allowed": False,
                    "canonical_data_modified": False, "no_ranking": True,
                    "preview": {"prefix": PREFIX, "table": TABLE, "year": str(codebook["year"]),
                                "source": "ISTAT, Censimento permanente (famiglie per numero di componenti)",
                                "complete": coverage == len(table), "items": PREVIEW_ITEMS}}
        _json(work / "manifest.json", manifest)
        _publish(work, out_dir)
    return manifest


def _json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _publish(work: Path, out_dir: Path) -> None:
    from .directory_publication import publish_directory
    try:
        publish_directory(work, out_dir)
    except FileExistsError as exc:
        raise FileExistsError("Destinazione creata nel frattempo; nessuna sovrascrittura") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti istat-famiglie", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/istat-famiglie-<data>")
    parser.add_argument("--structure-file", type=Path, help="Struttura SDMX già scaricata (offline)")
    parser.add_argument("--data-file", type=Path, help="SDMX-CSV già scaricato (offline)")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        manifest = acquire(out_dir, structure_file=args.structure_file,
                           data_file=args.data_file, timeout=args.timeout)
    except (ValueError, OSError, RuntimeError, ET.ParseError, csv.Error) as exc:
        hint = f" Le prove sono in {out_dir}." if out_dir.exists() else ""
        parser.exit(2, f"BLOCKED: {exc}{hint}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'famiglie_per_comune.csv'}")
    print(f"Anno {manifest['reference_year']}, copertura {manifest['coverage']}; "
          "controllare codebook.json prima di usare i valori.")
    return 0 if manifest["coverage"] == "27/27" else 2
