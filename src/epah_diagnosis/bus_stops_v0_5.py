"""Bus stops per municipality from the Regione Piemonte TPL stop registry (EPAH H27, first step).

Reader: the expert and Enercade. EPAH Handbook 1 lists "persons living more
than 1 km from the nearest public transport station" among the most used local
indicators; the 2026 EPAH report adds forced car ownership in rural areas.
This first step counts the bus stops ("Fermate gomma") that the regional
registry places in each municipality; the 1 km population distance needs
census sections and comes later.

Source: WFS `wfs_tpl_fermate`, layer `ms:FermateGomma`, GML 3.2, paged. Every
page is kept; the run stops if paging does not end cleanly. A zero means no
stop in the regional registry for that municipality, not the absence of any
transport service. Candidate preview only, no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlencode
from urllib.request import Request
import xml.etree.ElementTree as ET

from .directory_publication import staged_directory
from .download import read_all
from .https_open import urlopen
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
WFS = "https://geoservices.csi.it/ms/wfs/fermatetpl/rp-01/fermatetplwfs/wfs_tpl_fermate"
LAYER = "ms:FermateGomma"
# The WFS answers HTTP 400 to pages of 5000 features (seen on 2026-12-14); 1000 works.
# 200 pages keep the same ceiling as before (200 000 features) for the whole region.
PAGE = 1000
MAX_PAGES = 200
MAX_PAGE_BYTES = 200 * 1024 * 1024


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def page_url(start: int) -> str:
    return WFS + "?" + urlencode({"service": "WFS", "version": "2.0.0", "request": "GetFeature",
                                  "typeNames": LAYER, "count": PAGE, "startIndex": start})


def parse_page(raw: bytes) -> list[dict[str, str]]:
    """Attribute dictionaries of the FermateGomma features in one GML page."""
    root = ET.fromstring(raw)
    if _local(root.tag) == "ExceptionReport":
        text = " ".join((e.text or "").strip() for e in root.iter() if _local(e.tag) == "ExceptionText")
        raise RuntimeError(f"Il WFS regionale ha risposto con un errore: {text[:300]}")
    features = []
    for node in root.iter():
        if _local(node.tag) != LAYER.split(":")[1]:
            continue
        attributes = {}
        for child in node:
            if len(child) == 0:
                attributes[_local(child.tag)] = (child.text or "").strip()
        features.append(attributes)
    return features


def _code_field(features: list[dict]) -> str:
    candidates = [k for k in features[0] if "istat" in k.lower() and "comune" in k.lower()]
    if len(candidates) != 1:
        raise ValueError(f"Campo del codice ISTAT del Comune non identificabile: {sorted(features[0])}")
    return candidates[0]


def _normal_code(text: str) -> str | None:
    text = (text or "").strip()
    return text.zfill(6) if re.fullmatch(r"\d{1,6}", text) else None


def summarise(features: list[dict], registry: dict[str, str]) -> tuple[list[dict], dict]:
    if not features:
        raise ValueError("Il WFS non ha restituito fermate")
    field = _code_field(features)
    nodes_field = next((k for k in features[0] if k.lower() == "codice_nodo"), None)
    company_field = next((k for k in features[0] if k.lower() == "nome_azienda"), None)
    stop_field = next((k for k in features[0] if k.lower() == "codice_fermata"), None)
    per: dict[str, dict] = {code: {"stops": set(), "nodes": set(), "companies": set(), "rows": 0}
                            for code in registry}
    invalid = 0
    for index, feature in enumerate(features):
        code = _normal_code(feature.get(field, ""))
        if code is None:
            invalid += 1
            continue
        if code not in per:
            continue
        bucket = per[code]
        bucket["rows"] += 1
        bucket["stops"].add(feature.get(stop_field) or f"row-{index}")
        if nodes_field and feature.get(nodes_field):
            bucket["nodes"].add(feature[nodes_field])
        if company_field and feature.get(company_field):
            bucket["companies"].add(feature[company_field])
    table = [{"codice_istat": code, "comune": registry[code],
              "fermate_gomma": len(b["stops"]), "nodi_fermata": len(b["nodes"]),
              "righe_fonte": b["rows"], "aziende": " | ".join(sorted(b["companies"])),
              "zero_nel_registro_regionale": len(b["stops"]) == 0, "stato": STATUS}
             for code, b in sorted(per.items())]
    info = {"code_field": field, "features_downloaded": len(features),
            "features_without_valid_code": invalid,
            "features_in_27_municipalities": sum(r["righe_fonte"] for r in table)}
    return table, info


def _registry(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["istat_code"].strip(): row["municipality"].strip() for row in csv.DictReader(stream)}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(out_dir: Path, *, pages: list[Path] | None = None, registry: Path = ROOT / "data/municipalities.csv",
          opener=urlopen, timeout: int = 180, now: datetime | None = None) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    with staged_directory(out_dir) as stage:
        return _fill(stage, pages=pages, registry=registry, opener=opener, timeout=timeout, now=now)


def _fill(out_dir: Path, *, pages: list[Path] | None, registry: Path, opener, timeout: int,
          now: datetime | None) -> dict:
    raw_dir = out_dir / "raw"
    raw_dir.mkdir()
    features, requests = [], []
    if pages is not None:
        for index, path in enumerate(pages):
            data = path.read_bytes()
            (raw_dir / f"{index:04d}.gml").write_bytes(data)
            requests.append({"source": path.name, "sha256": _sha(data)})
            features.extend(parse_page(data))
        origin = "file_locali"
    else:
        origin = WFS
        for index in range(MAX_PAGES):
            url = page_url(index * PAGE)
            print(f"Pagina {index + 1}: fermate gomma Regione Piemonte", flush=True)
            request = Request(url, headers={"User-Agent": "EPAH-diagnosis/0.5"})
            with opener(request, timeout=timeout) as response:
                data = read_all(response, url, MAX_PAGE_BYTES)
            (raw_dir / f"{index:04d}.gml").write_bytes(data)
            requests.append({"url": url, "sha256": _sha(data), "bytes": len(data)})
            batch = parse_page(data)
            features.extend(batch)
            if len(batch) < PAGE:
                break
        else:
            raise RuntimeError(f"Paginazione non conclusa dopo {MAX_PAGES} pagine: dati incompleti")
    table, info = summarise(features, _registry(registry))
    target = out_dir / "fermate_per_comune.csv"
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    manifest = {"schema_version": "0.5-bus-stops-1", "status": STATUS,
                "epah_indicator": "H27 (primo passo): fermate autobus per Comune, senza distanze",
                "source": "Regione Piemonte, Anagrafica Fermate TPL, layer " + LAYER,
                "origin": origin, "requests": requests, **info, "coverage": "27/27",
                "zero_meaning": "Nessuna fermata nel registro regionale, non assenza di ogni servizio",
                "created_at_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                "fermate_per_comune_sha256": _sha(target.read_bytes()),
                "scientific_approval": False, "publication_allowed": False, "no_ranking": True}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"fermate-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti fermate", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--pagine", type=Path, nargs="+", help="Pagine GML già scaricate (offline)")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        manifest = build(out_dir, pages=args.pagine)
    except (ValueError, OSError, RuntimeError, ET.ParseError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / 'fermate_per_comune.csv'}")
    print(f"{manifest['features_downloaded']} fermate scaricate, {manifest['features_in_27_municipalities']} "
          "nei 27 Comuni; distanza di 1 km non ancora calcolata.")
    return 0
