"""Domestic electricity withdrawal of the province of Torino against Italy (ARERA, context only).

Reader: the expert and Enercade. EPAH Handbook 1 (table 5, Facilities/Housing)
lists "energy consumption (electricity + heating) per capita / national energy
consumption per capita". ARERA publishes, for domestic customers, the average
monthly electricity withdrawal per customer (kWh) by region and by province,
with filters for residence, power class and market. This command reads those
ZIP files in streaming, keeps resident customers only and computes, for the
province (Città metropolitana) of Torino and for Italy, the yearly withdrawal
per resident customer as the sum of the 12 monthly averages (a method to be
confirmed by the working group), then the Torino/Italy ratio.

It is a provincial CONTEXT value, not a municipal one: every one of the 27
Comuni gets the same item, whose note says so. Electricity only, no heating;
per customer (supply point), not per capita. The national value is taken from
an explicit "Italia" row or, only when the file gives the number of customers,
as a customer-weighted mean over all regions (or provinces); otherwise it stays
missing. The real file layout is not verified from this sandbox: columns are
matched through explicit aliases and anything ambiguous stops the run with a
`BLOCKED:` message that lists what was found. Candidate preview only.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import hashlib
import http.client
import io
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen
import zipfile

from . import fonti_output_v0_5 as out
from .review_workflow_v0_4 import ROOT

HELP = "consumo elettrico domestico medio provincia di Torino / Italia (ARERA, contesto) (online)"
PREFIX = "consumi-elettrici"
TABLE = "consumi_elettrici_per_comune.csv"
PAGE = "https://www.arera.it/dati-e-statistiche/dettaglio/analisi-dei-consumi-dei-clienti-domestici"
BASE = "https://www.arera.it/fileadmin/allegati/dati/monitoraggioretail/"
# File names as listed on the ARERA page (checked 2026-12-07). Provincial files are split in parts.
URLS = {
    2021: {"regione": ["2021reg.zip"], "provincia": ["2021prov.zip"]},
    2022: {"regione": ["2022reg.zip"], "provincia": ["2022prov.zip"]},
    2023: {"regione": ["Dati_regione_2023.zip"], "provincia": ["Dati_provincia_2023.zip"]},
    2024: {"regione": ["Dati_regione_2024.zip"],
           "provincia": [f"Dati_provincia_2024_-_Parte_{p}.zip" for p in ("I", "II", "III", "IV")]},
    2025: {"regione": ["Dati_regione_2025.zip"],
           "provincia": [f"Dati_provincia_2025_-_Parte_{p}.zip" for p in ("I", "II", "III", "IV", "V", "VI")]},
}
MAX_BYTES = 800 * 1024 * 1024
CACHE = ROOT / "work" / "download" / "arera-consumi-elettrici"
ITEM_ID = "consumo_elettrico_provincia"
LABEL = "Consumo elettrico domestico medio della provincia di Torino"
LEVEL_NOTE = "Valore della Città metropolitana di Torino, non del Comune; non include il riscaldamento."
METHOD = ("somma dei 12 prelievi medi mensili per cliente domestico residente, solo per anni completi "
          "(scelta da confermare dal gruppo di lavoro)")
MIN_TERRITORIES = {"regione": 20, "provincia": 107}

# Column aliases on normalised headers (lower case, no accents, "_" for any other character).
YEAR = ("anno", "year", "anno_riferimento", "anno_competenza")
MONTH = ("mese", "month", "mese_riferimento", "mese_competenza", "num_mese", "numero_mese")
PERIOD = ("periodo", "anno_mese", "mese_anno", "data", "competenza", "data_riferimento")
PROVINCE = ("provincia", "cod_provincia", "codice_provincia", "cod_prov", "codice_istat_provincia",
            "sigla_provincia", "sigla", "descrizione_provincia", "nome_provincia", "des_provincia",
            "provincia_fornitura")
REGION = ("regione", "cod_regione", "codice_regione", "descrizione_regione", "nome_regione",
          "des_regione", "regione_fornitura")
RESIDENCE = ("residenza", "residente", "residenti", "tipo_residenza", "residenza_cliente",
             "flag_residente", "flag_residenza", "cliente_residente", "tipologia_cliente", "tipo_cliente")
POWER = ("classe_potenza", "classe_di_potenza", "potenza", "potenza_impegnata", "fascia_potenza",
         "classe_potenza_impegnata")
MARKET = ("mercato", "tipo_mercato", "mercato_di_riferimento", "regime", "servizio")
VALUE = ("prelievo_medio_mensile", "prelievo_medio_mensile_kwh", "prelievo_medio", "prelievo_medio_kwh",
         "consumo_medio_mensile", "consumo_medio_mensile_kwh", "consumo_medio", "kwh_medi")
WEIGHT = ("numero_clienti", "n_clienti", "num_clienti", "nr_clienti", "clienti", "numero_pod", "n_pod",
          "num_pod", "pod", "numero_punti_prelievo")

RESIDENT = {"RESIDENTE", "RESIDENTI", "DOMESTICO RESIDENTE", "DOMESTICI RESIDENTI", "CLIENTI RESIDENTI",
            "CLIENTE RESIDENTE", "R", "SI", "S", "Y", "YES", "1", "TRUE"}
NON_RESIDENT = {"NON RESIDENTE", "NON RESIDENTI", "DOMESTICO NON RESIDENTE", "DOMESTICI NON RESIDENTI",
                "CLIENTI NON RESIDENTI", "CLIENTE NON RESIDENTE", "NR", "NO", "N", "0", "FALSE"}
TOTAL = {"TOTALE", "TOTALI", "TUTTE", "TUTTI", "TOT", "ALL", "TOTALE COMPLESSIVO", "QUALSIASI"}
ITALY = {"ITALIA", "TOTALE ITALIA", "NAZIONALE", "TOTALE NAZIONALE", "ITALY", "IT"}
TORINO = {"TORINO", "TO", "CITTA METROPOLITANA DI TORINO", "CITTA' METROPOLITANA DI TORINO",
          "PROVINCIA DI TORINO", "1", "001", "201"}


class Blocked(Exception):
    """The source cannot be read without guessing."""


def _norm_header(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _norm_value(text) -> str:
    text = unicodedata.normalize("NFKD", str(text if text is not None else "")).encode("ascii", "ignore")
    text = " ".join(text.decode("ascii").upper().replace("_", " ").split())
    return text[:-2] if re.fullmatch(r"\d+\.0", text) else text


def number(text) -> float | None:
    """Italian or plain decimal: '1.234,5' and '1234.5' both give 1234.5; blank gives None."""
    if isinstance(text, (int, float)):
        return float(text)
    text = (text or "").strip().replace(" ", "")
    if not text or text in {"-", "n.d.", "nd", "NA"}:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _pick(header: list[str], aliases: tuple[str, ...], *, required: str | None = None) -> str | None:
    found = [name for name in aliases if name in header]
    if not found and required == "value":
        found = [h for h in header if ("prelievo" in h or "consumo" in h) and "medio" in h
                 and not any(word in h for word in ("orario", "fascia", "f1", "f2", "f3", "perc"))]
        if len(found) > 1:
            raise Blocked(f"più colonne candidate per il prelievo medio mensile: {found}")
    return found[0] if found else None


def _period(row: dict, columns: dict) -> tuple[int, int] | None:
    if columns["year"] and columns["month"]:
        year, month = number(row.get(columns["year"])), number(row.get(columns["month"]))
        if year is None or month is None:
            return None
        return int(year), int(month)
    text = str(row.get(columns["period"]) or "").strip()
    match = (re.fullmatch(r"(\d{4})[-/]?(\d{1,2})(?:[-/]\d{1,2})?(?:[ T].*)?", text)
             or re.fullmatch(r"(\d{1,2})[-/](\d{4})", text))
    if not match:
        return None
    a, b = match.groups()
    return (int(a), int(b)) if len(a) == 4 else (int(b), int(a))


class Accumulator:
    """Monthly values for Torino and Italy, read row by row (no file is held in memory)."""

    def __init__(self) -> None:
        self.direct: dict[tuple, set[float]] = defaultdict(set)      # (scope, year, month) -> values
        self.weighted: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0.0])  # -> [sum v*w, sum w]
        self.territories: dict[tuple, set[str]] = defaultdict(set)
        self.files: list[dict] = []
        self.residence_values: set[str] = set()
        self.torino_labels: set[str] = set()
        self.rows_read = 0
        self.rows_resident = 0

    @property
    def used_members(self) -> int:
        return sum("level" in m for f in self.files for m in f["members"])

    @property
    def has_torino(self) -> bool:
        return any(key[0] == "torino" for key in (*self.direct, *self.weighted))

    def add_table(self, rows, header_row: list, name: str) -> None:
        header = [_norm_header(str(h or "")) for h in header_row]
        columns = {"year": _pick(header, YEAR), "month": _pick(header, MONTH), "period": _pick(header, PERIOD),
                   "province": [h for h in PROVINCE if h in header], "region": [h for h in REGION if h in header],
                   "residence": _pick(header, RESIDENCE), "power": _pick(header, POWER),
                   "market": _pick(header, MARKET), "value": _pick(header, VALUE, required="value"),
                   "weight": _pick(header, WEIGHT)}
        if not columns["value"]:
            self.files[-1]["members"].append({"member": name, "ignored": "nessuna colonna di prelievo medio",
                                              "columns": header})
            return
        missing = [label for label, ok in (
            ("anno e mese (o periodo)", (columns["year"] and columns["month"]) or columns["period"]),
            ("territorio (provincia o regione)", columns["province"] or columns["region"]),
            ("residenza del cliente", columns["residence"]), ("prelievo medio mensile", columns["value"]))
            if not ok]
        if missing:
            raise Blocked(f"{name}: colonne non riconosciute per {', '.join(missing)}. "
                          f"Colonne trovate: {header}")
        level = "provincia" if columns["province"] else "regione"
        self.files[-1]["members"].append({"member": name, "level": level,
                                          "columns": {k: v for k, v in columns.items() if v}})
        for values in rows:
            row = dict(zip(header, values))
            self.rows_read += 1
            residence = _norm_value(row.get(columns["residence"]))
            self.residence_values.add(residence)
            if residence not in RESIDENT:
                continue
            period, value = _period(row, columns), number(row.get(columns["value"]))
            if period is None or value is None:
                continue
            self.rows_resident += 1
            self._add(row, columns, level, period, value)

    def _add(self, row: dict, columns: dict, level: str, period: tuple[int, int], value: float) -> None:
        territory = [_norm_value(row.get(c)) for c in columns["province"] or columns["region"]]
        totals = [_norm_value(row.get(columns[c])) in TOTAL for c in ("power", "market") if columns[c]]
        kind = "total" if all(totals) else "detail" if not any(totals) else None
        if kind is None:
            return
        weight = number(row.get(columns["weight"])) if columns["weight"] else None
        scopes = []
        if any(t in ITALY for t in territory):
            scopes.append("italia")
        elif any(t in TOTAL for t in territory) or not any(territory):
            return
        else:
            if level == "provincia" and any(t in TORINO for t in territory):
                scopes.append("torino")
                self.torino_labels.update(territory)
            scopes.append(f"nazionale_da_{level}")
            self.territories[(f"nazionale_da_{level}", kind, *period)].add(" | ".join(territory))
        for scope in scopes:
            if kind == "total" and not scope.startswith("nazionale_da_"):
                self.direct[(scope, *period)].add(round(value, 6))
            if weight and weight > 0:
                bucket = self.weighted[(scope, kind, *period)]
                bucket[0] += value * weight
                bucket[1] += weight

    def monthly(self, scope: str, year: int) -> tuple[dict[int, float], str]:
        """{month: kWh} and how it was obtained; Blocked if a month has conflicting rows."""
        months, how = {}, set()
        for month in range(1, 13):
            direct = self.direct.get((scope, year, month))
            if direct:
                if len(direct) > 1:
                    raise Blocked(f"{scope} {year}-{month:02d}: più righe 'totale' con valori diversi "
                                  f"{sorted(direct)}; filtro da chiarire")
                months[month] = next(iter(direct))
                how.add("riga totale della fonte")
                continue
            for kind in ("total", "detail"):
                total = self.weighted.get((scope, kind, year, month))
                if total and total[1] > 0 and self._enough(scope, kind, year, month):
                    months[month] = total[0] / total[1]
                    how.add(f"media pesata sul numero di clienti ({'righe totale' if kind == 'total' else 'classi e mercati'})")
                    break
        return months, "; ".join(sorted(how))

    def _enough(self, scope: str, kind: str, year: int, month: int) -> bool:
        if not scope.startswith("nazionale_da_"):
            return True
        level = scope.rsplit("_", 1)[1]
        return len(self.territories[(scope, kind, year, month)]) >= MIN_TERRITORIES[level]

    def years(self, scope: str) -> list[int]:
        return sorted({key[-2] for key in (*self.direct, *self.weighted) if key[0] == scope})


def _decode_probe(raw: bytes) -> str:
    try:
        raw.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError as exc:
        if exc.start > len(raw) - 4:  # a multibyte character cut by the probe window
            return "utf-8-sig"
        return "cp1252"


def _read_csv(stream, name: str, acc: Accumulator) -> None:
    probe = stream.read(1 << 20)
    encoding = _decode_probe(probe)
    first = probe.split(b"\n", 1)[0].decode(encoding, "replace")
    delimiter = max(";,\t|", key=first.count)
    text = io.TextIOWrapper(io.BufferedReader(_Chain(probe, stream)), encoding=encoding, newline="")
    reader = csv.reader(text, delimiter=delimiter)
    header = next(reader, None)
    if not header:
        raise Blocked(f"{name}: file vuoto")
    acc.files[-1].setdefault("formats", []).append({"member": name, "encoding": encoding, "delimiter": delimiter})
    acc.add_table(reader, header, name)


class _Chain(io.RawIOBase):
    """The probed bytes followed by the rest of the stream."""

    def __init__(self, head: bytes, rest) -> None:
        self.head, self.rest = head, rest

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        if self.head:
            size = min(len(buffer), len(self.head))
            buffer[:size], self.head = self.head[:size], self.head[size:]
            return size
        data = self.rest.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)


def _read_xlsx(stream, name: str, acc: Accumulator) -> None:
    from openpyxl import load_workbook
    book = load_workbook(stream, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            if header and any(header):
                acc.add_table(rows, list(header), f"{name}#{sheet.title}")
    finally:
        book.close()


def read_zip(path_or_stream, acc: Accumulator, name: str) -> None:
    with zipfile.ZipFile(path_or_stream) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        used = 0
        for member in members:
            suffix = Path(member.filename).suffix.lower()
            with archive.open(member) as stream:
                if suffix in {".csv", ".txt"}:
                    _read_csv(stream, f"{name}/{member.filename}", acc)
                elif suffix == ".xlsx":
                    _read_xlsx(stream, f"{name}/{member.filename}", acc)
                elif suffix == ".zip":
                    read_zip(stream, acc, f"{name}/{member.filename}")
                else:
                    continue
            used += 1
        if not used:
            raise Blocked(f"{name}: nessun file CSV, TXT o XLSX nell'archivio; contenuto: "
                          f"{[m.filename for m in members][:20]}")


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_file(path: Path, acc: Accumulator, url: str | None = None) -> None:
    acc.files.append({"name": path.name, "bytes": path.stat().st_size, "sha256": _sha_file(path),
                      **({"url": url} if url else {}), "members": []})
    try:
        read_zip(path, acc, path.name)
    except zipfile.BadZipFile as exc:
        raise Blocked(f"{path.name} non è un archivio ZIP leggibile: {exc}") from exc


def download(url: str, target: Path, *, opener=urlopen, timeout: int = 300) -> Path:
    """Stream ``url`` to ``target`` (kept as a cache), refusing anything above MAX_BYTES."""
    if target.is_file() and target.stat().st_size > 0:
        print(f"Già scaricato: {target}", flush=True)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".parziale")
    print(f"Scarico {url}", flush=True)
    request = Request(url, headers={"User-Agent": "EPAH-diagnosis/0.5"})
    with opener(request, timeout=timeout) as response:
        declared = (getattr(response, "headers", None) or {}).get("Content-Length")
        if declared and int(declared) > MAX_BYTES:
            raise Blocked(f"{url}: file dichiarato di {int(declared)} byte, oltre il limite di {MAX_BYTES}")
        size = 0
        try:
            with partial.open("wb") as stream:
                for chunk in iter(lambda: response.read(1 << 20), b""):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise Blocked(f"{url}: scaricamento oltre {MAX_BYTES} byte, interrotto")
                    stream.write(chunk)
        except BaseException:
            # Interrupted download (IncompleteRead, network error, Ctrl+C): no half file left behind.
            partial.unlink(missing_ok=True)
            raise
    partial.replace(target)
    return target


def _kwh(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def _ratio(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def compute(acc: Accumulator, year: int | None) -> dict:
    if not acc.used_members:
        found = [m.get("columns") for f in acc.files for m in f["members"]][:5]
        raise Blocked(f"nessun file con una colonna di prelievo medio mensile riconosciuta. Colonne trovate: {found}")
    if not acc.has_torino:
        raise Blocked("nessuna riga di clienti residenti per la provincia di Torino. Valori di residenza "
                      f"trovati: {sorted(acc.residence_values)[:20]}. Serve il file provinciale che contiene Torino.")
    years = acc.years("torino")
    if year is None:
        complete = [y for y in years if len(acc.monthly("torino", y)[0]) == 12]
        if not complete:
            raise Blocked(f"nessun anno completo (12 mesi) per Torino; anni presenti: {years}")
        year = complete[-1]
    torino, torino_how = acc.monthly("torino", year)
    if len(torino) != 12:
        raise Blocked(f"anno {year} incompleto per Torino: mesi presenti {sorted(torino)}; anni presenti "
                      f"{years}. Il valore annuo si calcola solo su 12 mesi.")
    national, national_how, national_scope = {}, "", ""
    for scope in ("italia", "nazionale_da_regione", "nazionale_da_provincia"):
        national, national_how = acc.monthly(scope, year)
        if len(national) == 12:
            national_scope = scope
            break
    torino_year = sum(torino.values())
    italy_year = sum(national.values()) if national_scope else None
    return {"year": year, "torino_kwh": torino_year, "italia_kwh": italy_year,
            "ratio": torino_year / italy_year if italy_year else None,
            "torino_monthly": {f"{m:02d}": round(v, 3) for m, v in sorted(torino.items())},
            "italia_monthly": {f"{m:02d}": round(v, 3) for m, v in sorted(national.items())} if national_scope else {},
            "torino_method": torino_how, "italia_method": (
                {"italia": "riga 'Italia' della fonte", "nazionale_da_regione": "calcolato da tutte le regioni",
                 "nazionale_da_provincia": "calcolato da tutte le province"}[national_scope] + f" ({national_how})"
                if national_scope else "mancante: nessuna riga Italia e nessun numero di clienti per calcolarlo")}


def preview_item(result: dict) -> dict:
    year = str(result["year"])
    note = (f"{LEVEL_NOTE} Fonte ARERA, {METHOD}. Per cliente domestico (punto di prelievo), non pro capite "
            "né per famiglia. Descrive il contesto provinciale dell'indicatore EPAH 'consumo di energia pro "
            "capite / nazionale' (Handbook EPAH 1, tab. 5), solo per la parte elettrica: non lo misura.")
    if result["ratio"] is None:
        detail = (f"Rapporto con l'Italia non calcolabile: il dato nazionale manca nel file e non ci sono i "
                  f"numeri di clienti per calcolarlo; anno {year}")
        return out.item(f"{_kwh(result['torino_kwh'])} kWh/anno per cliente residente", detail, year,
                        note + " Dato nazionale mancante.", flag=True)
    detail = (f"Rapporto Torino/Italia {_ratio(result['ratio'])} (Italia {_kwh(result['italia_kwh'])} "
              f"kWh/anno per cliente residente); anno {year}")
    return out.item(f"{_kwh(result['torino_kwh'])} kWh/anno per cliente residente", detail, year, note)


def _download_year(year: int, *, opener, cache: Path, timeout: int) -> Accumulator:
    """Regional files, then provincial parts until Torino is found, for one known year."""
    acc = Accumulator()
    for name in URLS[year]["regione"]:
        read_file(download(BASE + name, cache / name, opener=opener, timeout=timeout), acc, BASE + name)
    for name in URLS[year]["provincia"]:
        read_file(download(BASE + name, cache / name, opener=opener, timeout=timeout), acc, BASE + name)
        if acc.has_torino:
            break
    return acc


def build(out_dir: Path, *, files: list[Path] | None = None, year: int | None = None,
          municipalities: dict[str, str] | None = None, opener=urlopen, cache: Path = CACHE,
          timeout: int = 300) -> dict:
    acc = Accumulator()
    fallback_from = None
    if files:
        for path in files:
            read_file(path, acc)
        origin = "file_locale"
    else:
        wanted = year or max(URLS)
        if wanted not in URLS:
            raise Blocked(f"anno {wanted} non tra i file noti ({sorted(URLS)}): scaricalo a mano e usa --file")
        acc = _download_year(wanted, opener=opener, cache=cache, timeout=timeout)
        months = sorted(acc.monthly("torino", wanted)[0]) if acc.has_torino else None
        if year is None and months is not None and len(months) != 12 and wanted - 1 in URLS:
            # "Ultimo anno completo": one step back only, said on screen and in the manifest.
            print(f"Anno {wanted} incompleto per Torino (mesi presenti: {months or 'nessuno'}): "
                  f"provo l'anno precedente {wanted - 1}.", flush=True)
            fallback_from, wanted = wanted, wanted - 1
            acc = _download_year(wanted, opener=opener, cache=cache, timeout=timeout)
        origin = "download"
        year = wanted
    result = compute(acc, year)
    municipalities = municipalities or out.registry()
    cell = preview_item(result)
    extra = {"kwh_anno_cliente_residente_provincia_torino": f"{result['torino_kwh']:.1f}",
             "kwh_anno_cliente_residente_italia": f"{result['italia_kwh']:.1f}" if result["italia_kwh"] else "",
             "rapporto_torino_italia": f"{result['ratio']:.4f}" if result["ratio"] else "",
             "livello_territoriale": "provincia (Città metropolitana di Torino)"}
    manifest = {
        "schema_version": "0.5-consumi-elettrici-1", "origin": origin, "source_page": PAGE,
        "epah_indicator": ("Handbook EPAH 1, tab. 5 (Facilities/Housing): energy consumption (electricity + "
                           "heating) per capita / national; qui solo elettricità domestica, livello provinciale, "
                           "per cliente residente: contesto, non valore comunale"),
        "territorial_level": "provincia (Città metropolitana di Torino); stesso valore per i 27 Comuni",
        "method": METHOD, "method_to_confirm": True, "input_files": acc.files,
        "year_fallback_from": fallback_from,
        "torino_labels_matched": sorted(acc.torino_labels),
        "residence_values_seen": sorted(acc.residence_values)[:30],
        "rows_read": acc.rows_read, "rows_resident_used": acc.rows_resident,
        "result": result, "raw_note": "Gli ZIP ARERA non sono copiati in raw/ (dimensione): SHA-256 in input_files.",
    }
    return out.write_preview(
        out_dir, prefix=PREFIX, table=TABLE, source="ARERA, consumi dei clienti domestici (provincia di Torino)",
        year=str(result["year"]), items=[{"id": ITEM_ID, "label": LABEL, "note": LEVEL_NOTE}],
        values={code: {ITEM_ID: cell} for code in municipalities}, municipalities=municipalities,
        extra_columns={code: extra for code in municipalities}, manifest=manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti consumi-elettrici", description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, nargs="+",
                        help="ZIP ARERA già scaricati (provinciale con Torino; aggiungi il regionale per l'Italia)")
    parser.add_argument("--anno", type=int, help="anno da calcolare (predefinito: ultimo anno completo)")
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, files=args.file, year=args.anno)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica gli ZIP "
                       f"a mano da {PAGE} e usa --file\n")
    except (Blocked, ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    result = manifest["result"]
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Provincia di Torino {result['year']}: {_kwh(result['torino_kwh'])} kWh/anno per cliente residente "
          "(valore provinciale, uguale per i 27 Comuni; solo elettricità).")
    if result["ratio"] is None:
        print("Dato nazionale mancante: rapporto con l'Italia non calcolato.")
    else:
        print(f"Italia {_kwh(result['italia_kwh'])} kWh/anno; rapporto Torino/Italia {_ratio(result['ratio'])} "
              f"({result['italia_method']}).")
    return 0
