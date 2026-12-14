"""Share of residents within 1 km of a bus stop, per municipality (EPAH H27, second step).

Reader: the expert and Enercade. EPAH Handbook 1 lists "persons living more
than 1 km from the nearest public transport station" among the most used local
indicators. This step answers the complementary question: which share of the
resident population lives in a census section whose representative point is at
most 1 000 m, in a straight line, from a stop of the regional TPL registry.

Inputs: (1) the GML pages of a complete ``epah fonti fermate`` run (all stops of
the region, so stops just across a municipal border count); (2) the ISTAT 2021
census-section shapefile of Piemonte (``R01_21.zip``, EPSG:32632), whose
attributes include the resident population ``POP21``.

Method: one point per section (the area centroid; if it falls outside the
section, a point inside it), distance to the nearest stop in EPSG:32632,
numerator and denominator kept per municipality. It is a descriptive
accessibility indicator: it does not measure energy poverty, walking distance,
service frequency or the population actually served. Candidate preview only,
no ranking.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from urllib.request import Request, urlopen

from .directory_publication import staged_directory
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
SECTIONS_URL = "https://www.istat.it/storage/cartografia/basi_territoriali/2021/R01_21.zip"
SECTIONS_YEAR = "2021"
TARGET_EPSG = 32632
THRESHOLD_M = 1000.0
MAX_SEARCH_KM = 50
MAX_ZIP_BYTES = 800 * 1024 * 1024
MAX_MEMBER_BYTES = 1024 * 1024 * 1024
STOP_LAYER = "FermateGomma"
TABLE = "fermate_entro_1km_per_comune.csv"
PREFIX = "distanza-fermate"
# Displayed value (maintainer decision, 2026-12-14): share of residents BEYOND 1 km, as the EPAH
# handbook formula ("persons living more than 1 km from the nearest station"); reading direction higher.
PREVIEW_ITEM = {"id": "H27", "label": "Residenti oltre 1 km da una fermata autobus",
                "note": "Indicatore descrittivo di accessibilità, non misura la povertà energetica. Distanza in "
                        "linea retta dal punto della sezione, non a piedi; le fermate non indicano la frequenza "
                        "del servizio."}


def h27_cells(p: int, p_in: int, s: int, s_in: int) -> dict[str, str]:
    """`H27_*` display cells: share of residents beyond 1 km; no population = missing, never zero."""
    note = PREVIEW_ITEM["note"]
    if not p:
        return {"H27_valore": "", "H27_dettaglio": f"{s} sezioni senza residenti nel censimento",
                "H27_anno": SECTIONS_YEAR, "H27_nota": "Dato mancante: non vale zero. " + note,
                "H27_segnala": "True"}
    beyond = f"{100 * (p - p_in) / p:.1f}".replace(".", ",")
    return {"H27_valore": f"{beyond} %",
            "H27_dettaglio": f"{p - p_in} su {p} residenti oltre 1 km; {s - s_in} su {s} sezioni",
            "H27_anno": SECTIONS_YEAR, "H27_nota": note, "H27_segnala": "False"}
SECTION_TABLE = "sezioni_distanza_fermate.csv"


# ---------------------------------------------------------------- geometry

def _ring_area_centroid(ring: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Signed area (shoelace) and centroid of one ring; closing point optional."""
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area /= 2.0
    if abs(area) < 1e-9:
        return 0.0, sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    return area, cx / (6.0 * area), cy / (6.0 * area)


def _open_ring(ring: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring


def split_rings(points, parts) -> list[list[tuple[float, float]]]:
    starts = list(parts) + [len(points)]
    rings = [_open_ring([(float(p[0]), float(p[1])) for p in points[a:b]])
             for a, b in zip(starts, starts[1:])]
    return [r for r in rings if len(r) >= 3]


def area_centroid(rings: list[list[tuple[float, float]]]) -> tuple[float, float, float]:
    """Centroid of a multipolygon with holes: signed areas make holes subtract."""
    total = sx = sy = 0.0
    for ring in rings:
        area, cx, cy = _ring_area_centroid(ring)
        total += area
        sx += area * cx
        sy += area * cy
    if abs(total) < 1e-9:
        raise ValueError("Poligono di area nulla")
    return abs(total), sx / total, sy / total


def point_in_rings(x: float, y: float, rings) -> bool:
    """Even-odd rule over all rings, so holes are outside the polygon."""
    inside = False
    for ring in rings:
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


def interior_point(rings, cx: float, cy: float) -> tuple[float, float, bool]:
    """Centroid if inside; else the middle of the widest inside stretch of the horizontal
    line through the centroid. The flag is True when the centroid itself was used."""
    if point_in_rings(cx, cy, rings):
        return cx, cy, True
    xs = []
    for ring in rings:
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            if (y0 > cy) != (y1 > cy):
                xs.append(x0 + (cy - y0) * (x1 - x0) / (y1 - y0))
    xs.sort()
    spans = list(zip(xs[0::2], xs[1::2]))
    if not spans:
        raise ValueError("Nessun punto interno trovabile per la sezione")
    a, b = max(spans, key=lambda s: s[1] - s[0])
    return (a + b) / 2.0, cy, False


# ------------------------------------------------------------ nearest stop

class StopIndex:
    """Square-grid index of stops; nearest-stop search expands ring by ring."""

    def __init__(self, stops: list[tuple[float, float]], cell: float = THRESHOLD_M):
        if not stops:
            raise ValueError("Nessuna fermata con coordinate")
        self.cell = cell
        self.grid: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for x, y in stops:
            self.grid.setdefault((math.floor(x / cell), math.floor(y / cell)), []).append((x, y))

    def nearest(self, x: float, y: float, max_rings: int = MAX_SEARCH_KM) -> float | None:
        """Distance in metres to the nearest stop, or None beyond ``max_rings`` cells."""
        gx, gy = math.floor(x / self.cell), math.floor(y / self.cell)
        best = math.inf
        for ring in range(max_rings + 1):
            if best <= (ring - 1) * self.cell:
                break
            for i in range(gx - ring, gx + ring + 1):
                for j in range(gy - ring, gy + ring + 1):
                    if max(abs(i - gx), abs(j - gy)) != ring:
                        continue
                    for sx, sy in self.grid.get((i, j), ()):
                        best = min(best, math.hypot(sx - x, sy - y))
        return None if best is math.inf or best > max_rings * self.cell else best


# ------------------------------------------------------------------- stops

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _transformer(srs: str):
    from pyproj import CRS, Transformer
    crs = CRS.from_user_input(srs)
    if crs.to_epsg() == TARGET_EPSG:
        return None
    return Transformer.from_crs(crs, CRS.from_epsg(TARGET_EPSG), always_xy=False)


def parse_stop_points(raw: bytes, assume_srs: str | None = None) -> tuple[list[tuple[float, float]], int]:
    """(x, y) in EPSG:32632 of the FermateGomma features of one GML page, and the number of
    features without usable coordinates. The CRS comes from ``srsName`` (axis order of the
    declared CRS is honoured); if it is missing the run stops unless ``assume_srs`` is given."""
    root = ET.fromstring(raw)
    if _local(root.tag) == "ExceptionReport":
        raise RuntimeError("Pagina WFS con errore, non coordinate")
    points, missing = [], 0
    transformers: dict[str, object] = {}
    for node in root.iter():
        if _local(node.tag) != STOP_LAYER:
            continue
        found = None
        for point in node.iter():
            if _local(point.tag) == "Point":
                pos = next((c for c in point.iter() if _local(c.tag) == "pos"), None)
                if pos is not None and pos.text:
                    found = (point.get("srsName") or assume_srs, pos.text.split())
                break
        if found is None or len(found[1]) < 2:
            missing += 1
            continue
        srs, parts = found
        if not srs:
            raise ValueError("Le fermate non dichiarano il sistema di riferimento (srsName): "
                             "usare --crs-fermate per indicarlo")
        try:
            a, b = float(parts[0]), float(parts[1])
        except ValueError:
            missing += 1
            continue
        if not (math.isfinite(a) and math.isfinite(b)):
            missing += 1
            continue
        if srs not in transformers:
            transformers[srs] = _transformer(srs)
        transform = transformers[srs]
        points.append((a, b) if transform is None else transform.transform(a, b))
    return points, missing


# ---------------------------------------------------------------- sections

def _identifier(value, width: int | None = None) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip() if value is not None else ""
    if not re.fullmatch(r"[0-9]+", text) or (width and len(text) > width):
        raise ValueError(f"Identificativo non valido: {value!r}")
    return text.zfill(width) if width else text


def _field(names: list[str], *wanted: str) -> str | None:
    lower = {n.lower(): n for n in names}
    return next((lower[w] for w in wanted if w in lower), None)


def extract_shapefile(archive: Path, target_dir: Path) -> Path:
    """Extract the single .shp with its .shx/.dbf/.prj; names are flattened, sizes capped."""
    with zipfile.ZipFile(archive) as bundle:
        by_ext: dict[str, list[zipfile.ZipInfo]] = {}
        for info in bundle.infolist():
            if not info.is_dir():
                by_ext.setdefault(Path(info.filename).suffix.lower(), []).append(info)
        shapes = by_ext.get(".shp", [])
        if len(shapes) != 1:
            names = ", ".join(sorted(i.filename for i in bundle.infolist())[:40])
            raise ValueError(f"Atteso un solo .shp nello ZIP delle sezioni, trovati {len(shapes)}. "
                             f"Contenuto: {names}")
        stem = Path(shapes[0].filename).with_suffix("")
        target = target_dir / "sezioni"
        for ext in (".shp", ".shx", ".dbf", ".prj"):
            match = [i for i in by_ext.get(ext, []) if Path(i.filename).with_suffix("") == stem]
            if len(match) != 1:
                if ext == ".prj":
                    continue
                raise ValueError(f"File {ext} delle sezioni mancante nello ZIP")
            if match[0].file_size > MAX_MEMBER_BYTES:
                raise ValueError(f"File {ext} anomalo: oltre il limite previsto")
            with bundle.open(match[0]) as source, target.with_suffix(ext).open("wb") as stream:
                shutil.copyfileobj(source, stream)
    return target.with_suffix(".shp")


def _section_transformer(shp: Path):
    """(transformer or None, description) from the .prj; no .prj means ISTAT's EPSG:32632."""
    prj = shp.with_suffix(".prj")
    if not prj.is_file():
        return None, "assunto EPSG:32632 (file .prj assente)"
    from pyproj import CRS, Transformer
    crs = CRS.from_wkt(prj.read_text(encoding="utf-8", errors="replace"))
    epsg = crs.to_epsg(min_confidence=70)
    if epsg == TARGET_EPSG:
        return None, "EPSG:32632 dal file .prj"
    return (Transformer.from_crs(crs, CRS.from_epsg(TARGET_EPSG), always_xy=True),
            f"{epsg or crs.name} dal file .prj, riproiettato in EPSG:32632")


def read_sections(shp: Path, registry: dict[str, str]) -> tuple[list[dict], dict]:
    """One representative point and the resident population per section of the registry."""
    import shapefile
    transformer, crs_note = _section_transformer(shp)
    sections, seen = [], set()
    info = {"crs_sezioni": crs_note, "sezioni_nel_file": 0, "sezioni_senza_geometria": 0,
            "centroidi_fuori_sezione": 0}
    reader = shapefile.Reader(str(shp), encoding="utf-8")
    try:
        names = [f[0] for f in reader.fields[1:]]
        code_f = _field(names, "pro_com", "procom", "pro_com_t")
        id_f = _field(names, "sez21_id", "sez21")
        pop_f = _field(names, "pop21")
        if not (code_f and id_f and pop_f):
            raise ValueError("Campi PRO_COM, SEZ21_ID e POP21 attesi nello shapefile delle sezioni; "
                             f"trovati: {names}")
        info.update(campo_comune=code_f, campo_sezione=id_f, campo_popolazione=pop_f)
        for item in reader.iterShapeRecords():
            info["sezioni_nel_file"] += 1
            record = item.record.as_dict()
            try:
                code = _identifier(record[code_f], 6)
            except ValueError:
                continue
            if code not in registry:
                continue
            section = _identifier(record[id_f])
            if (code, section) in seen:
                raise ValueError(f"Sezione ripetuta {code}/{section}")
            seen.add((code, section))
            population = record[pop_f]
            if isinstance(population, float) and population.is_integer():
                population = int(population)
            if type(population) is not int or population < 0:
                raise ValueError(f"POP21 non è un intero valido per {code}/{section}: {population!r}")
            shape = item.shape
            if shape.shapeType == 0 or not shape.points:
                info["sezioni_senza_geometria"] += 1
                if population:
                    raise ValueError(f"Sezione {code}/{section} con {population} residenti ma senza geometria")
                continue
            rings = split_rings(shape.points, shape.parts)
            if transformer is not None:
                rings = [[tuple(transformer.transform(x, y)) for x, y in ring] for ring in rings]
            try:
                area, cx, cy = area_centroid(rings)
            except ValueError:
                info["sezioni_senza_geometria"] += 1
                if population:
                    raise ValueError(f"Sezione {code}/{section} con {population} residenti ma area nulla")
                continue
            x, y, was_inside = interior_point(rings, cx, cy)
            info["centroidi_fuori_sezione"] += 0 if was_inside else 1
            sections.append({"codice_istat": code, "sezione": section, "popolazione": population,
                             "area_m2": area, "x": x, "y": y, "centroide_interno": was_inside})
    finally:
        reader.close()
    missing = sorted(set(registry) - {s["codice_istat"] for s in sections})
    if missing:
        raise ValueError(f"Comuni senza sezioni con geometria nello shapefile: {missing}")
    return sections, info


# --------------------------------------------------------------- aggregate

def evaluate(sections: list[dict], index: StopIndex, registry: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """Add the nearest-stop distance to every section and aggregate per municipality."""
    per = {code: {"s": 0, "s_in": 0, "p": 0, "p_in": 0} for code in registry}
    detail = []
    for section in sections:
        distance = index.nearest(section["x"], section["y"])
        inside = distance is not None and distance <= THRESHOLD_M
        bucket = per[section["codice_istat"]]
        bucket["s"] += 1
        bucket["p"] += section["popolazione"]
        if inside:
            bucket["s_in"] += 1
            bucket["p_in"] += section["popolazione"]
        detail.append({"codice_istat": section["codice_istat"], "sezione": section["sezione"],
                       "popolazione": section["popolazione"], "x_utm32n": f"{section['x']:.1f}",
                       "y_utm32n": f"{section['y']:.1f}",
                       "punto": "centroide" if section["centroide_interno"] else "punto_interno",
                       "distanza_fermata_m": "" if distance is None else f"{distance:.0f}",
                       "entro_1km": inside})
    table = []
    for code, b in sorted(per.items()):
        table.append({
            "codice_istat": code, "comune": registry[code], **h27_cells(b["p"], b["p_in"], b["s"], b["s_in"]),
            "sezioni": b["s"],
            "sezioni_entro_1km": b["s_in"], "popolazione": b["p"], "popolazione_entro_1km": b["p_in"],
            "quota_popolazione_entro_1km_pct": f"{100 * b['p_in'] / b['p']:.1f}" if b["p"] else "",
            "quota_sezioni_entro_1km_pct": f"{100 * b['s_in'] / b['s']:.1f}",
            "anno_popolazione": SECTIONS_YEAR, "stato": STATUS})
    return table, detail


# ----------------------------------------------------------------- package

def _registry(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["istat_code"].strip(): row["municipality"].strip() for row in csv.DictReader(stream)}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def latest_stops_run(fonti_dir: Path) -> Path | None:
    """Newest complete ``fermate-*`` run with its raw GML pages."""
    for folder in sorted(fonti_dir.glob("fermate-*"), reverse=True):
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (manifest.get("status") == STATUS and manifest.get("coverage")
                and any((folder / "raw").glob("*.gml"))):
            return folder
    return None


def _stop_pages(run: Path | None, pages: list[Path] | None) -> tuple[list[tuple[str, bytes]], dict]:
    if pages is not None:
        return [(p.name, p.read_bytes()) for p in pages], {"origine_fermate": "file_locali"}
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    expected = [r.get("sha256") for r in manifest.get("requests", [])]
    files = sorted((run / "raw").glob("*.gml"))
    data = [(f.name, f.read_bytes()) for f in files]
    if [_sha(d) for _, d in data] != expected:
        raise ValueError(f"Le pagine GML in {run.name}/raw non coincidono con il manifest: "
                         "rifare 'epah fonti fermate'")
    return data, {"origine_fermate": run.name, "fermate_run_created_at_utc": manifest.get("created_at_utc"),
                  "fermate_run_pagine_sha256": expected}


def build(out_dir: Path, *, stops_run: Path | None = None, pages: list[Path] | None = None,
          archive: Path | None = None, registry: Path = ROOT / "data/municipalities.csv",
          assume_srs: str | None = None, opener=urlopen, timeout: int = 900,
          now: datetime | None = None) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    with staged_directory(out_dir) as stage:
        return _fill(stage, stops_run=stops_run, pages=pages, archive=archive, registry=registry,
                     assume_srs=assume_srs, opener=opener, timeout=timeout, now=now)


def _fill(out_dir: Path, *, stops_run, pages, archive, registry, assume_srs, opener, timeout, now) -> dict:
    names = _registry(registry)
    page_data, stops_info = _stop_pages(stops_run, pages)
    stops, without_geometry = [], 0
    for _, raw in page_data:
        points, missing = parse_stop_points(raw, assume_srs)
        stops.extend(points)
        without_geometry += missing
    origin = "file_locale"
    if archive is None:
        archive = out_dir / "R01_21.zip"
        print("Download ISTAT basi territoriali 2021, sezioni Piemonte (può richiedere alcuni minuti)", flush=True)
        request = Request(SECTIONS_URL, headers={"User-Agent": "EPAH-diagnosis/0.5"})
        with opener(request, timeout=timeout) as response, archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if archive.stat().st_size > MAX_ZIP_BYTES:
            raise ValueError("ZIP ISTAT oltre il limite previsto")
        origin = SECTIONS_URL
    with tempfile.TemporaryDirectory() as scratch:
        shp = extract_shapefile(archive, Path(scratch))
        sections, section_info = read_sections(shp, names)
    index = StopIndex(stops)
    table, detail = evaluate(sections, index, names)
    _write_csv(out_dir / TABLE, table)
    _write_csv(out_dir / SECTION_TABLE, detail)
    population = sum(r["popolazione"] for r in table)
    inside = sum(r["popolazione_entro_1km"] for r in table)
    manifest = {
        "schema_version": "0.5-bus-stops-1km-1", "status": STATUS,
        "epah_indicator": "H27 (secondo passo): residenti entro 1 km in linea retta da una fermata autobus",
        "label": "Indicatore descrittivo di accessibilità, non misura la povertà energetica",
        "sources": {"fermate": "Regione Piemonte, Anagrafica Fermate TPL, layer ms:FermateGomma",
                    "sezioni": "ISTAT, Basi territoriali 2021, sezioni di censimento Piemonte (R01_21.zip), "
                               "attributo POP21 (popolazione residente al censimento 2021)"},
        "origin_sezioni": origin, "sezioni_zip_sha256": _file_sha(archive),
        **stops_info, "reference_year_population": SECTIONS_YEAR, "soglia_m": THRESHOLD_M,
        "criterio": "distanza in linea retta <= 1000 m dal punto rappresentativo della sezione",
        "crs_calcolo": f"EPSG:{TARGET_EPSG}", "fermate_usate": len(stops),
        "fermate_senza_coordinate": without_geometry, **section_info,
        "sezioni_usate": len(sections), "popolazione_totale": population,
        "popolazione_entro_1km": inside, "coverage": f"{len(table)}/{len(names)}",
        "limits": ["punto della sezione = centroide di area (punto interno se il centroide cade fuori); "
                   "non è un baricentro della popolazione",
                   "distanza in linea retta, non a piedi né su rete stradale",
                   "le fermate non indicano frequenza, orari né se il servizio è attivo",
                   "fermate oltre il confine regionale non sono nel registro: effetto di bordo possibile"],
        "created_at_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "tabella_sha256": _sha((out_dir / TABLE).read_bytes()),
        "scientific_approval": False, "publication_allowed": False, "no_ranking": True,
        "preview": {"prefix": PREFIX, "table": TABLE, "year": SECTIONS_YEAR, "complete": len(table) == len(names),
                    "source": "Regione Piemonte (fermate TPL) e ISTAT (sezioni di censimento 2021)",
                    "items": [PREVIEW_ITEM]}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"distanza-fermate-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti fermate-1km", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--fermate-run", type=Path,
                        help="Cartella 'fermate-*' già prodotta (default: l'ultima completa in work/fonti)")
    parser.add_argument("--pagine", type=Path, nargs="+", help="Pagine GML delle fermate (offline)")
    parser.add_argument("--zip", type=Path, help="R01_21.zip delle sezioni già scaricato")
    parser.add_argument("--crs-fermate", help="Sistema di riferimento se le fermate non lo dichiarano")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        run = None
        if args.pagine is None:
            run = args.fermate_run or latest_stops_run(ROOT / "work" / "fonti")
            if run is None:
                raise ValueError("Nessuna run 'fermate-*' completa in work/fonti: eseguire prima "
                                 "'epah fonti fermate' (o indicare --fermate-run / --pagine)")
        manifest = build(out_dir, stops_run=run, pages=args.pagine, archive=args.zip,
                         assume_srs=args.crs_fermate)
    except (ValueError, OSError, RuntimeError, ET.ParseError, zipfile.BadZipFile, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Residenti entro 1 km in linea retta da una fermata: {manifest['popolazione_entro_1km']} su "
          f"{manifest['popolazione_totale']} (censimento 2021). Indicatore descrittivo di accessibilità, "
          "non misura la povertà energetica.")
    return 0
