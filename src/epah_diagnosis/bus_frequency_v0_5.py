"""Bus trips per municipality on a representative weekday from GTFS (EPAH H28, candidate preview).

Reader: the expert and Enercade. EPAH H28 asks how often public transport
serves the population. This first, descriptive step counts, from the official
open GTFS feed(s), the distinct bus trips that can be boarded inside each of the
27 municipalities on one representative weekday between 06:00 and 20:00: a bus
calling at four stops of a Comune is one trip (maintainer decision, 2026-12-22;
until then every departure from every stop was counted). Departures, distinct
routes and served stops stay in the table. Numerator (trips) and denominator
(hours of the window) are both kept.

Candidate definition, to be confirmed by the working group: weekday = first
Wednesday of the feed validity outside national holidays, Christmas, Easter and
summer break (override with ``--giorno``); both directions counted; no
destination or transfer logic. It is a descriptive accessibility indicator: it
does not measure energy poverty, walking distance or the population served.
Candidate preview only, no ranking, no composite score.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.request import Request
import zipfile

from .bus_stops_1km_v0_5 import point_in_rings
from .directory_publication import staged_directory
from .download import IncompleteDownload, read_all, save
from .https_open import urlopen
from .review_workflow_v0_4 import ROOT

STATUS = "technical_draft_do_not_publish"
LABEL = "Indicatore descrittivo di accessibilità, non misura la povertà energetica"
PREFIX = "frequenza-bus"
TABLE = "frequenza_bus_per_comune.csv"
# Displayed value (maintainer decisions, 2026-12-14 and 2026-12-22): distinct trips per hour in the 06:00-20:00 window
# of the representative weekday. A Comune without departures in the feed is a missing value, never
# zero: the regional feed may not include the contract that serves it.
PREVIEW_ITEM = {"id": "H28", "label": "Corse di autobus all'ora in un giorno feriale (06:00-20:00)",
                "note": "Indicatore descrittivo di accessibilità, non misura la povertà energetica. Un solo "
                        "giorno feriale tipo, orario programmato, entrambi i sensi di marcia. Un autobus con più fermate "
                        "nel Comune conta una volta."}
H28_MISSING = {"nessuna_fermata_nel_feed": "Nessuna fermata nel feed: non dimostra l'assenza di servizio.",
               "fermate_senza_corse_nel_giorno": "Fermate presenti ma nessuna partenza nel giorno tipo.",
               "corse_senza_orario": "La fonte indica corse di passaggio ma senza orario: non è assenza di servizio."}
FEED_TABLE = "frequenza_bus_per_feed.csv"
RAW_NAME = "gtfs_regione_piemonte_autobus.zip"

REGIONAL_FEED = {
    "name": "Regione Piemonte, Servizio programmato del TPL - GTFS Autobus (CSI Piemonte, dati.gov.it)",
    # The "download/.../all" endpoint returns a 2-line CSV naming the ZIP, not
    # the ZIP: the file is an OData binary attachment, resolved at run time.
    "api": "https://api.smartdatanet.it/api/Servizioprogrammatodeltrasportopubblicoregionepiemonteautobus_22942",
    "url": "https://api.smartdatanet.it/api/Servizioprogrammatodeltrasportopubblicoregionepiemonteautobus_22942/attachment/22941/1/GTFS_BUS_IT_PIE.zip",
    "licence": "CC BY 4.0",
    "note": "Esclude il servizio urbano di Torino e alcuni contratti minori; il file non è pensato per l'infomobilità.",
}
DEFAULT_BOUNDARIES = Path("work/dati-reali/pilota/municipality_profile.geojson")
WINDOW_START_S = 6 * 3600
WINDOW_END_S = 20 * 3600          # exclusive
WINDOW_HOURS = (WINDOW_END_S - WINDOW_START_S) // 3600
MAX_API_BYTES = 20 * 1024 * 1024
MAX_FEED_BYTES = 1024 * 1024 * 1024
MAX_NESTED_BYTES = 1024 * 1024 * 1024
REQUIRED = ("stops.txt", "routes.txt", "trips.txt", "stop_times.txt")
FIXED_HOLIDAYS = {(1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15), (11, 1), (12, 8), (12, 25), (12, 26)}


# ------------------------------------------------------------------ calendar

def easter(year: int) -> date:
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def holiday_reason(day: date) -> str | None:
    """Why ``day`` is not a representative school weekday, or None.

    The regional school calendar is not encoded: summer break is approximated as
    10 June - 12 September and the Christmas break as 23 December - 6 January.
    """
    if (day.month, day.day) in FIXED_HOLIDAYS:
        return "festivo nazionale"
    pasqua = easter(day.year)
    if pasqua - timedelta(days=3) <= day <= pasqua + timedelta(days=2):
        return "settimana di Pasqua"
    if (day.month, day.day) >= (12, 23) or (day.month, day.day) <= (1, 6):
        return "vacanze di Natale"
    if (6, 10) <= (day.month, day.day) <= (9, 12):
        return "pausa estiva (approssimata)"
    return None


def parse_date(text: str) -> date:
    text = (text or "").strip()
    if not re.fullmatch(r"\d{8}", text):
        raise ValueError(f"Data GTFS non valida: {text!r}")
    return date(int(text[:4]), int(text[4:6]), int(text[6:]))


def pick_day(start: date, end: date, usable=lambda d: True) -> tuple[date, list[dict]]:
    """First Wednesday in [start, end] that is not a holiday and for which ``usable`` is true."""
    skipped = []
    day = start + timedelta(days=(2 - start.weekday()) % 7)
    while day <= end:
        reason = holiday_reason(day) or (None if usable(day) else "nessuna corsa nel feed")
        if reason is None:
            return day, skipped
        skipped.append({"giorno": day.isoformat(), "motivo": reason})
        day += timedelta(days=7)
    raise ValueError("Nessun mercoledì utile nel periodo di validità dei feed: indicare --giorno")


# ---------------------------------------------------------------------- GTFS

def _clock(text: str) -> int | None:
    match = re.fullmatch(r"\s*(\d{1,3}):([0-5]\d):([0-5]\d)\s*", text or "")
    return None if match is None else int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3])


def is_bus(route_type: str) -> bool:
    try:
        value = int(route_type)
    except (TypeError, ValueError):
        return False
    return value in (3, 11, 800) or 200 <= value < 300 or 700 <= value < 800


class Feed:
    """One GTFS zip, read lazily with the standard library only."""

    def __init__(self, path: Path, label: str):
        self.path, self.label = path, label
        self.zip = zipfile.ZipFile(path)
        self.members: dict[str, zipfile.ZipInfo] = {}
        for info in self.zip.infolist():
            if info.is_dir():
                continue
            base = Path(info.filename).name.lower()
            if base in self.members:
                raise ValueError(f"{label}: file GTFS duplicato nello ZIP: {base}")
            self.members[base] = info
        missing = [name for name in REQUIRED if name not in self.members]
        if missing:
            raise ValueError(f"{label}: file GTFS obbligatori mancanti: {', '.join(missing)}")
        if "calendar.txt" not in self.members and "calendar_dates.txt" not in self.members:
            raise ValueError(f"{label}: né calendar.txt né calendar_dates.txt nello ZIP")

    def rows(self, name: str):
        if name not in self.members:
            return
        with self.zip.open(self.members[name]) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))

    def info(self) -> dict:
        rows = list(self.rows("feed_info.txt"))
        row = rows[0] if rows else {}
        return {key: (row.get(key) or "").strip() for key in
                ("feed_publisher_name", "feed_version", "feed_start_date", "feed_end_date")}

    def validity(self) -> tuple[date, date]:
        info = self.info()
        if info["feed_start_date"] and info["feed_end_date"]:
            return parse_date(info["feed_start_date"]), parse_date(info["feed_end_date"])
        days = []
        for row in self.rows("calendar.txt"):
            days += [parse_date(row["start_date"]), parse_date(row["end_date"])]
        for row in self.rows("calendar_dates.txt"):
            days.append(parse_date(row["date"]))
        if not days:
            raise ValueError(f"{self.label}: periodo di validità non determinabile: usare --giorno")
        return min(days), max(days)

    def active_services(self, day: date) -> set[str]:
        flags = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        stamp = day.strftime("%Y%m%d")
        active = set()
        for row in self.rows("calendar.txt"):
            if (row["start_date"].strip() <= stamp <= row["end_date"].strip()
                    and row[flags[day.weekday()]].strip() == "1"):
                active.add(row["service_id"])
        for row in self.rows("calendar_dates.txt"):
            if row["date"].strip() != stamp:
                continue
            kind = row["exception_type"].strip()
            if kind == "1":
                active.add(row["service_id"])
            elif kind == "2":
                active.discard(row["service_id"])
            else:
                raise ValueError(f"{self.label}: exception_type non valido: {kind!r}")
        return active

    def active_trips(self, day: date) -> tuple[dict[str, tuple[str, str, set[int]]], dict]:
        """trip_id -> (route_id, direction_id, offsets) for bus trips running on ``day``.

        Offset 0 is a trip of ``day``; offset 1 a trip of the previous service day
        whose after-midnight times (>= 24:00:00) fall on ``day``.
        """
        buses, other = {}, 0
        for row in self.rows("routes.txt"):
            if is_bus(row.get("route_type", "")):
                buses[row["route_id"]] = row
            else:
                other += 1
        services = {0: self.active_services(day), 1: self.active_services(day - timedelta(days=1))}
        trips: dict[str, tuple[str, str, set[int]]] = {}
        for row in self.rows("trips.txt"):
            if row["route_id"] not in buses:
                continue
            offsets = {o for o, ids in services.items() if row["service_id"] in ids}
            if offsets:
                trips[row["trip_id"]] = (row["route_id"], (row.get("direction_id") or "").strip(), offsets)
        return trips, {"linee_bus_nel_feed": len(buses), "linee_non_bus_escluse": other}

    def stop_locations(self, locate) -> tuple[dict[str, str], dict]:
        """stop_id -> municipality code for stops inside the 27 municipalities."""
        located, total, without_coordinates = {}, 0, 0
        for row in self.rows("stops.txt"):
            if (row.get("location_type") or "0").strip() not in ("", "0"):
                continue
            total += 1
            try:
                lat, lon = float(row["stop_lat"]), float(row["stop_lon"])
            except (KeyError, ValueError, TypeError):
                without_coordinates += 1
                continue
            if (lat, lon) == (0.0, 0.0):
                without_coordinates += 1
                continue
            code = locate(lon, lat)
            if code is not None:
                located[row["stop_id"]] = code
        return located, {"fermate_nel_feed": total, "fermate_senza_coordinate": without_coordinates,
                         "fermate_nei_27_comuni": len(located)}


def _runs_on_day(trips: dict) -> bool:
    return any(0 in offsets for _, _, offsets in trips.values())


def count_trips(feed: Feed, day: date, located: dict[str, str], trips: dict) -> dict:
    """Distinct trips and departures per municipality.

    A trip counts once in each Comune where it can be boarded in the window; its last stop and
    the no-boarding stops are not departures. Trips published twice (same route, direction,
    stops and times in the Comune) count once.
    """
    last: dict[str, int] = {}
    candidates = []
    missing_time = defaultdict(int)
    for row in feed.rows("stop_times.txt"):
        trip = row["trip_id"]
        if trip not in trips:
            continue
        try:
            seq = int(row["stop_sequence"])
        except (KeyError, ValueError):
            raise ValueError(f"{feed.label}: stop_sequence non valido per la corsa {trip}") from None
        if seq > last.get(trip, -1):
            last[trip] = seq
        stop = row["stop_id"]
        if stop not in located:
            continue
        seconds = _clock(row.get("departure_time", ""))
        if seconds is None:
            seconds = _clock(row.get("arrival_time", ""))
        if seconds is None:
            missing_time[located[stop]] += 1
            continue
        if (row.get("pickup_type") or "0").strip() == "1":
            continue
        candidates.append((trip, seq, stop, seconds))
    per = defaultdict(lambda: {"corse": set(), "partenze": 0, "stops": set(), "routes": set()})
    seen, duplicates = set(), 0
    calls = defaultdict(set)  # (Comune, trip, offset) -> {(stop, time)}
    for trip, seq, stop, seconds in candidates:
        if seq == last[trip]:
            continue  # arrival only
        route, direction, offsets = trips[trip]
        for offset in sorted(offsets):
            effective = seconds - 86400 * offset
            if not WINDOW_START_S <= effective < WINDOW_END_S:
                continue
            calls[located[stop], trip, offset].add((stop, effective))
            key = (route, direction, stop, effective)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            bucket = per[located[stop]]
            bucket["partenze"] += 1
            bucket["stops"].add(stop)
            bucket["routes"].add(route)
    for (code, trip, _), where in calls.items():
        route, direction, _ = trips[trip]
        per[code]["corse"].add((route, direction, frozenset(where)))
    return {"per": per, "duplicati_scartati": duplicates, "orari_mancanti": dict(missing_time),
            "corse_attive_nel_giorno": len(trips)}


# ---------------------------------------------------------------- boundaries

def load_boundaries(path: Path, registry: dict[str, str]):
    """Return ``locate(lon, lat) -> code | None`` from a WGS84 GeoJSON of the 27 municipalities."""
    data = json.loads(path.read_text(encoding="utf-8"))
    polygons: dict[str, list] = {}
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        raw = str(props.get("municipality_code") or props.get("istat_code") or "").strip()
        code = re.sub(r"\D", "", raw[:-2] if raw.endswith(".0") else raw).zfill(6)[-6:]
        geometry = feature.get("geometry") or {}
        if geometry.get("type") == "Polygon":
            parts = [geometry["coordinates"]]
        elif geometry.get("type") == "MultiPolygon":
            parts = geometry["coordinates"]
        else:
            raise ValueError(f"Geometria non poligonale per il Comune {code}")
        rings = [[(float(x), float(y)) for x, y in (pt[:2] for pt in ring)] for part in parts for ring in part]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        polygons.setdefault(code, []).append((min(xs), min(ys), max(xs), max(ys), rings))
    missing = sorted(set(registry) - set(polygons))
    if missing:
        raise ValueError(f"Confini mancanti per i Comuni: {missing}")
    if not all(-180 <= p[0] <= 180 and -90 <= p[1] <= 90
               for items in polygons.values() for item in items for p in item[4][0]):
        raise ValueError("I confini devono essere in coordinate geografiche WGS84 (CRS84)")

    def locate(lon: float, lat: float) -> str | None:
        for code in sorted(polygons):
            if code not in registry:
                continue
            for x0, y0, x1, y1, rings in polygons[code]:
                if x0 <= lon <= x1 and y0 <= lat <= y1 and point_in_rings(lon, lat, rings):
                    return code
        return None

    return locate


# ------------------------------------------------------------------- package

def _registry(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["istat_code"].strip(): row["municipality"].strip() for row in csv.DictReader(stream)}


def _file_sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _decimal(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def h28_cells(esito: str, corse: int, partenze: int, linee: int, servite: int, fermate: int, day: date,
              double: bool) -> dict[str, str]:
    """Display cells `H28_valore`, `_dettaglio`, `_anno`, `_nota`, `_segnala` for one Comune.

    Distinct trips per hour in the window, e.g. "3,57 corse/ora". Without departures in the feed
    the value is empty (missing, never zero) and flagged.
    """
    note = PREVIEW_ITEM["note"]
    if esito != "servizio_nel_feed":
        return {"H28_valore": "", "H28_dettaglio": f"{fermate} fermate nel feed, nessuna partenza 06:00-20:00",
                "H28_anno": day.isoformat(), "H28_nota": f"{H28_MISSING[esito]} Dato mancante: non vale zero. {note}",
                "H28_segnala": "True"}
    extra = "Più feed con corse: possibile doppio conteggio. " if double else ""
    return {"H28_valore": f"{_decimal(corse / WINDOW_HOURS)} corse/ora",
            "H28_dettaglio": f"{corse} corse in {WINDOW_HOURS} ore ({partenze} partenze dalle fermate); {linee} linee; {servite} fermate servite "
                             f"su {fermate}; giorno {day.isoformat()}",
            "H28_anno": day.isoformat(), "H28_nota": extra + note, "H28_segnala": str(double)}


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def unwrap_nested(path: Path, scratch: Path) -> tuple[Path, str | None]:
    """If the download is a ZIP that only contains GTFS ZIPs, extract the full one (not '_PARTIAL')."""
    with zipfile.ZipFile(path) as bundle:
        names = [i.filename for i in bundle.infolist() if not i.is_dir()]
        if any(Path(n).name.lower() == "stops.txt" for n in names):
            return path, None
        inner = [i for i in bundle.infolist() if i.filename.lower().endswith(".zip")]
        full = [i for i in inner if "partial" not in i.filename.lower()]
        if len(full) != 1:
            raise ValueError("ZIP senza file GTFS e senza un unico ZIP interno completo: "
                             f"contenuto {sorted(names)[:20]}")
        if full[0].file_size > MAX_NESTED_BYTES:
            raise ValueError("ZIP interno oltre il limite previsto")
        target = scratch / Path(full[0].filename).name
        with bundle.open(full[0]) as source, target.open("wb") as stream:
            shutil.copyfileobj(source, stream)
    return target, full[0].filename


def resolve_regional_url(opener=urlopen, timeout: int = 60) -> str:
    """Find the current GTFS ZIP attachment through the smartdatanet OData API."""
    def get_json(url):
        with opener(Request(url, headers={"User-Agent": "EPAH-diagnosis/0.5"}), timeout=timeout) as response:
            return json.loads(read_all(response, url, MAX_API_BYTES).decode("utf-8"))
    api = REGIONAL_FEED["api"]
    entities = get_json(api + "/DataEntities?$format=json")["d"]["results"]
    if len(entities) != 1:
        raise ValueError(f"Il dataset GTFS regionale ha {len(entities)} record invece di 1")
    binaries = get_json(entities[0]["__metadata"]["uri"] + "/Binaries?$format=json")["d"]["results"]
    zips = [b for b in binaries if str(b.get("filenameBinary", "")).lower().endswith(".zip")]
    if len(zips) != 1 or not str(zips[0].get("urlDownloadBinary", "")).startswith("/api/"):
        raise ValueError("Allegato ZIP del feed GTFS regionale non trovato")
    return "https://api.smartdatanet.it" + zips[0]["urlDownloadBinary"]


def download_regional(target: Path, opener=urlopen, timeout: int = 600,
                      attempts: int = 5, wait_s: float = 3.0, sleep=time.sleep) -> str:
    """The attachment server sometimes answers an HTML 401 page with status 200, or drops: retry."""
    try:
        url = resolve_regional_url(opener)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Indirizzo del feed non risolto via API ({exc}); uso l'indirizzo noto", flush=True)
        url = REGIONAL_FEED["url"]
    for attempt in range(1, attempts + 1):
        try:
            download(url, target, opener, timeout)
            return url
        except (ValueError, IncompleteDownload) as exc:
            retry = isinstance(exc, IncompleteDownload) or "non è uno ZIP" in str(exc)
            if not retry or attempt == attempts:
                raise
            print(f"Risposta non valida dal server (tentativo {attempt}/{attempts}), riprovo…", flush=True)
            sleep(wait_s)
    raise AssertionError("unreachable")


def download(url: str, target: Path, opener=urlopen, timeout: int = 600) -> None:
    request = Request(url, headers={"User-Agent": "EPAH-diagnosis/0.5"})
    with opener(request, timeout=timeout) as response:
        save(response, target, url, MAX_FEED_BYTES)
    if not zipfile.is_zipfile(target):
        raise ValueError("Il download non è uno ZIP: controllare l'URL del feed")


def previous_feed(run: Path) -> tuple[Path, dict]:
    """Regional feed kept by an earlier run and its origin, checked against that run's manifest."""
    meta = json.loads((run / "manifest.json").read_text(encoding="utf-8"))["feeds"][0]
    path = run / "raw" / RAW_NAME
    if not path.is_file() or _file_sha(path) != meta["sha256"]:
        raise ValueError(f"{run}: feed regionale assente o diverso da quello del suo manifest")
    return path, {**{k: meta[k] for k in ("origine", "licenza", "nota_fonte")}, "riuso_da": run.name}


def build(out_dir: Path, *, gtfs: list[Path] | None = None, run: Path | None = None, day: date | None = None,
          boundaries: Path | None = None, registry: Path = ROOT / "data/municipalities.csv",
          opener=urlopen, timeout: int = 600, now: datetime | None = None) -> dict:
    """Write the package in a hidden stage; ``out_dir`` appears only when complete."""
    with staged_directory(out_dir) as stage:
        return _fill(stage, gtfs=gtfs, run=run, day=day, boundaries=boundaries or ROOT / DEFAULT_BOUNDARIES,
                     registry=registry, opener=opener, timeout=timeout, now=now)


def _fill(out_dir: Path, *, gtfs, run, day, boundaries, registry, opener, timeout, now) -> dict:
    names = _registry(registry)
    if not boundaries.is_file():
        raise ValueError("Confini dei 27 Comuni non trovati: copiare il bundle pilota in work/dati-reali/pilota "
                         "(municipality_profile.geojson) o indicare --confini")
    locate = load_boundaries(boundaries, names)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir()
    sources = []  # (label, path in stage or local, origin dict)
    if gtfs:
        for path in gtfs:
            sources.append((path.name, path, {"origine": "file_locale", "file": path.name}))
    elif run is not None:
        path, origin = previous_feed(run)
        shutil.copyfile(path, raw_dir / RAW_NAME)
        sources.append((REGIONAL_FEED["name"], raw_dir / RAW_NAME, origin))
    else:
        target = raw_dir / RAW_NAME
        print("Download del feed GTFS autobus della Regione Piemonte (può richiedere alcuni minuti)", flush=True)
        url = download_regional(target, opener, timeout)
        sources.append((REGIONAL_FEED["name"], target,
                        {"origine": url, "licenza": REGIONAL_FEED["licence"],
                         "nota_fonte": REGIONAL_FEED["note"]}))
    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name)
        feeds, feed_meta = [], []
        for index, (label, path, origin) in enumerate(sources):
            (scratch / str(index)).mkdir()
            real, nested = unwrap_nested(path, scratch / str(index))
            feed = Feed(real, label)
            feeds.append(feed)
            feed_meta.append({**origin, "sha256": _file_sha(path), "bytes": path.stat().st_size,
                              "zip_interno": nested, "feed_info": feed.info()})
        validity = [feed.validity() for feed in feeds]
        for meta, (start, end) in zip(feed_meta, validity):
            meta["validita"] = [start.isoformat(), end.isoformat()]
        located = [feed.stop_locations(locate) for feed in feeds]
        skipped: list[dict] = []
        if day is None:
            start, end = max(v[0] for v in validity), min(v[1] for v in validity)
            if start > end:
                raise ValueError("I periodi di validità dei feed non si sovrappongono: indicare --giorno")
            chosen, skipped = pick_day(start, end, lambda d: all(_runs_on_day(f.active_trips(d)[0]) for f in feeds))
            how = "primo mercoledì utile nel periodo di validità comune"
        else:
            chosen, how = day, "indicato con --giorno"
            for meta, (start, end) in zip(feed_meta, validity):
                if not start <= day <= end:
                    raise ValueError(f"{day} fuori dalla validità del feed ({start} - {end}): "
                                     "i conteggi sarebbero zeri non veri")
        warnings = []
        if holiday_reason(chosen):
            warnings.append(f"Il giorno scelto è atipico: {holiday_reason(chosen)}")
        if chosen.weekday() >= 5:
            warnings.append("Il giorno scelto non è feriale")
        if any(end < (now or datetime.now(timezone.utc)).date() for _, end in validity):
            warnings.append("Almeno un feed è già scaduto: il servizio descritto può non essere più in vigore")
        results = []
        for index, feed in enumerate(feeds):
            trips, route_info = feed.active_trips(chosen)
            if not _runs_on_day(trips):
                raise ValueError(f"{feed.label}: nessuna corsa autobus attiva il {chosen}")
            result = count_trips(feed, chosen, located[index][0], trips)
            results.append({**result, **route_info})
        for feed in feeds:
            feed.zip.close()
    table, detail = [], []
    for code, name in sorted(names.items()):
        corse, partenze, stops, routes, flags_feed, missing_time, in_municipality = 0, 0, set(), set(), 0, 0, 0
        for index, (res, (loc, _)) in enumerate(zip(results, located)):
            bucket = res["per"].get(code)
            stops_here = sum(1 for c in loc.values() if c == code)
            in_municipality += stops_here
            missing_time += res["orari_mancanti"].get(code, 0)
            if bucket:
                corse += len(bucket["corse"])
                partenze += bucket["partenze"]
                stops |= {(index, s) for s in bucket["stops"]}
                routes |= {(index, r) for r in bucket["routes"]}
                flags_feed += 1
            detail.append({"codice_istat": code, "comune": name, "feed": index + 1,
                           "fermate_nel_comune": stops_here,
                           "corse_giorno": len(bucket["corse"]) if bucket else 0,
                           "partenze_giorno": bucket["partenze"] if bucket else 0,
                           "linee": len(bucket["routes"]) if bucket else 0,
                           "fermate_servite": len(bucket["stops"]) if bucket else 0})
        if corse:
            esito = "servizio_nel_feed"
        elif missing_time:
            esito = "corse_senza_orario"
        elif in_municipality:
            esito = "fermate_senza_corse_nel_giorno"
        else:
            esito = "nessuna_fermata_nel_feed"
        table.append({"codice_istat": code, "comune": name,
                      **h28_cells(esito, corse, partenze, len(routes), len(stops), in_municipality, chosen, flags_feed > 1),
                      "fermate_nel_comune": in_municipality,
                      "fermate_servite": len(stops), "linee": len(routes), "corse_giorno": corse,
                      "partenze_giorno": partenze,
                      "ore_fascia": WINDOW_HOURS, "corse_per_ora_fascia": f"{corse / WINDOW_HOURS:.2f}",
                      "orari_mancanti": missing_time, "feed_con_corse": flags_feed,
                      "possibile_doppio_conteggio": flags_feed > 1, "giorno": chosen.isoformat(),
                      "fascia": "06:00-20:00", "esito": esito, "stato": STATUS})
    _write_csv(out_dir / TABLE, table)
    _write_csv(out_dir / FEED_TABLE, detail)
    for meta, (loc, stop_info), res in zip(feed_meta, located, results):
        meta.update(stop_info)
        meta.update({k: res[k] for k in ("corse_attive_nel_giorno", "linee_bus_nel_feed",
                                         "linee_non_bus_escluse", "duplicati_scartati")})
        meta["comuni_con_fermate"] = len(set(loc.values()))
    manifest = {
        "schema_version": "0.5-bus-frequency-2", "status": STATUS,
        "epah_indicator": "H28 (candidata, da confermare con il gruppo di lavoro): corse di autobus in un "
                          "giorno feriale tipo, per Comune",
        "label": LABEL,
        "definizione": {
            "giorno": chosen.isoformat(), "scelta_del_giorno": how, "giorni_scartati": skipped,
            "fascia_oraria": "06:00 incluso - 20:00 escluso", "ore_fascia": WINDOW_HOURS,
            "corsa": "trip_id distinto su cui si può salire in almeno una fermata dentro il Comune nella fascia; "
                     "più fermate della stessa corsa contano una volta; l'ultima fermata di una corsa e le fermate "
                     "senza salita (pickup_type=1) non contano; entrambi i sensi di marcia",
            "partenze": "partenze da ogni fermata del Comune (conteggio usato fino al 2026-12-14)",
            "linee": "route_id distinti con almeno una partenza nella fascia",
            "fermate_servite": "stop_id distinti con almeno una partenza nella fascia",
            "mezzi": "route_type autobus (3, 11, 200-299, 700-799, 800); altri mezzi esclusi",
            "assegnazione_fermate": "punto in poligono sui confini comunali (GeoJSON del bundle pilota)",
            "calendario": "calendar.txt più calendar_dates.txt (aggiunte e rimozioni); corse oltre le 24:00 "
                          "del giorno precedente incluse",
            "duplicati": "corse con stessa linea, senso, fermate e orari nel Comune contate una sola volta",
        },
        "feeds": feed_meta, "confini_sha256": _file_sha(boundaries), "coverage": f"{len(table)}/{len(names)}",
        "avvisi": warnings, "zero_meaning": (
            "Uno zero è un vero zero solo se il feed copre l'area. 'nessuna_fermata_nel_feed' e "
            "'fermate_senza_corse_nel_giorno' non dimostrano l'assenza di servizio: il feed potrebbe non "
            "includere il contratto che serve il Comune (il feed regionale esclude il servizio urbano di Torino "
            "e alcuni contratti minori). Verificare la copertura con il gestore."),
        "esiti": {e: sum(1 for r in table if r["esito"] == e) for e in
                  ("servizio_nel_feed", "corse_senza_orario", "fermate_senza_corse_nel_giorno",
                             "nessuna_fermata_nel_feed")},
        "limits": ["un solo giorno tipo: non rappresenta sabato, festivi né periodo non scolastico",
                   "calendario scolastico non codificato: vacanze approssimate",
                   "conta le corse, non la regolarità né la distanza dalle abitazioni né la popolazione servita",
                   "fermate vicine al confine possono cadere nel Comune accanto (confini generalizzati)",
                   "il feed elenca per molte corse solo alcune fermate: un autobus che attraversa il Comune senza una "
                   "fermata elencata non è contato",
                   "orari non valorizzati nelle fermate intermedie non sono interpolati (colonna orari_mancanti)",
                   "più feed possono duplicare lo stesso servizio (possibile_doppio_conteggio)",
                   "il feed programmato non è il servizio effettuato"],
        "created_at_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "tabella_sha256": hashlib.sha256((out_dir / TABLE).read_bytes()).hexdigest(),
        "scientific_approval": False, "publication_allowed": False, "no_ranking": True,
        # Same block as the `fonte_*` commands: Dashboard per Comune, `epah decisioni` and the atlas
        # read H28 from the `H28_*` columns without code specific to this source.
        "preview": {"prefix": PREFIX, "table": TABLE, "year": str(chosen.year), "complete": True,
                    "source": "; ".join(label for label, _, _ in sources), "items": [PREVIEW_ITEM]}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def default_out_dir(now: datetime | None = None, *, root: Path = ROOT) -> Path:
    return root / "work" / "fonti" / f"frequenza-bus-{(now or datetime.now()):%Y%m%d-%H%M%S}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti frequenza-bus", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--gtfs", type=Path, nargs="+", help="Feed GTFS (ZIP) già scaricati, uno o più (offline)")
    source.add_argument("--run", type=Path, metavar="CARTELLA",
                        help="Ricalcola sul feed regionale già scaricato in una cartella frequenza-bus-* (offline)")
    parser.add_argument("--giorno", type=date.fromisoformat, metavar="AAAA-MM-GG",
                        help="Giorno tipo (predefinito: primo mercoledì utile nella validità del feed)")
    parser.add_argument("--confini", type=Path,
                        help=f"GeoJSON WGS84 dei 27 Comuni (predefinito: {DEFAULT_BOUNDARIES.as_posix()})")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or default_out_dir()
    try:
        manifest = build(out_dir, gtfs=args.gtfs, run=args.run, day=args.giorno, boundaries=args.confini)
    except (ValueError, OSError, RuntimeError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {type(exc).__name__}: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Giorno tipo {manifest['definizione']['giorno']}, fascia 06:00-20:00. Esiti: {manifest['esiti']}. "
          f"{LABEL}.")
    return 0
