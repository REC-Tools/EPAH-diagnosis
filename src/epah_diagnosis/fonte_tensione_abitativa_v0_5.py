"""Regional housing-tension classifications (ATA 2003, ADA 2019) for the 27 Comuni.

Reader: the expert and Enercade. EPAH Handbook 1 (table 5, policy and
regulatory framework) lists "Existing rent regulation". Regione Piemonte
publishes two administrative lists on its page "Classificazione dei comuni
piemontesi - edilizia sociale": the Comuni ad alta tensione abitativa (ATA,
Delibera CIPE n. 87 del 13/11/2003), where specific rules on agreed rents and
tax relief apply, and the Comuni classified by housing hardship (ADA, DGR n.
21-8447 del 22/02/2019). The lists DESCRIBE part of the rent-regulation context;
they do not measure rents, regulation or energy poverty.

The real file formats were not readable from the development sandbox: the
reader accepts PDF (pypdf), XLSX (openpyxl), CSV or plain text, matches the 27
Comuni by normalised name (or by ISTAT code when a code column exists), keeps
the ADA class as written in the source and stops with ``BLOCKED`` on ambiguous
names or unreadable files. Candidate preview only: no ranking, no score.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
from html.parser import HTMLParser
import http.client
import io
from pathlib import Path
import re
import unicodedata
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from . import fonti_output_v0_5 as out

HELP = "Comuni ad alta tensione abitativa (CIPE 2003) e classi di disagio abitativo (DGR 2019), Regione Piemonte (online)"
PREFIX = "tensione-abitativa"
TABLE = "tensione_abitativa_per_comune.csv"
PAGE_URL = ("https://www.regione.piemonte.it/web/temi/diritti-politiche-sociali/casa/"
            "classificazione-dei-comuni-piemontesi-edilizia-sociale")
# Links read from PAGE_URL on 2026-12-07 ("Elenco dei Comuni ATA", "Elenco Comuni ADA Piemonte").
ATA_URL = "https://www.regione.piemonte.it/web/media/42447/download"
ADA_URL = "https://www.regione.piemonte.it/web/media/42448/download"
ATA_ACT, ATA_YEAR = "Delibera CIPE n. 87 del 13/11/2003", "2003"
ADA_ACT, ADA_YEAR = "DGR n. 21-8447 del 22/02/2019", "2019"
SOURCE = "Regione Piemonte, Classificazione dei comuni piemontesi - edilizia sociale (elenchi ATA e ADA)"
USER_AGENT = "EPAH-diagnosis/0.5"
MAX_BYTES = 30 * 1024 * 1024
SANITY_ATA = "TORINO"  # Torino is in the CIPE 2003 list: if absent, the file is not the ATA list.

NAME_COLUMNS = ("comune", "comuni", "denominazione", "denominazione comune", "nome comune", "descrizione comune")
CLASS_COLUMNS = ("classe", "classe di disagio", "classe disagio", "classe disagio abitativo", "classe ada",
                 "disagio abitativo", "disagio", "fascia", "categoria", "classificazione")
CODE_COLUMNS = ("codice istat", "istat", "cod istat", "codice comune", "procom", "pro com", "cod comune")
PROVINCE_COLUMNS = ("provincia", "prov", "sigla provincia", "sigla prov")
# A class written in the source: "Alto/Medio/Basso disagio abitativo", "ADA/MDA/BDA", "alta tensione abitativa".
# Matched on normalised text, where "(ADA)" has become " ADA".
CLASS_RE = re.compile(r"\b(?:(?:ALTO|ALTA|MEDIO|MEDIA|BASSO|BASSA)\s+(?:DISAGIO|RISCHIO|TENSIONE)\s+ABITATIV[OA]"
                      r"(?:\s+(?:ADA|MDA|BDA|ATA))?|ADA|MDA|BDA|ATA)\b")

ITEMS = [
    {"id": "ATA", "label": "Comune ad alta tensione abitativa (CIPE 2003)",
     "note": ("Classificazione amministrativa regionale: descrive in parte l'indicatore EPAH \"Existing rent "
              "regulation\" (Handbook 1, tab. 5), perché nei Comuni ATA valgono regole specifiche su canone "
              "concordato e agevolazioni; non misura la povertà energetica né il livello degli affitti. "
              "Livello comunale. Verificare se l'elenco è stato aggiornato dopo l'atto.")},
    {"id": "ADA", "label": "Classe di disagio abitativo (DGR 2019)",
     "note": ("Classe come scritta nella fonte regionale: descrive il contesto abitativo legato all'indicatore "
              "EPAH \"Existing rent regulation\" (Handbook 1, tab. 5), non lo misura; non misura la povertà "
              "energetica né il livello degli affitti. Livello comunale. Verificare se l'elenco è stato "
              "aggiornato dopo l'atto.")},
]


class Blocked(ValueError):
    """Stop with a clear message: the source cannot be read without a human decision."""


def normal(text: str) -> str:
    """Upper case, no accents, apostrophes/hyphens/dots as spaces: "Cuorgnè" == "CUORGNE'"."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).upper()
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", text).split())


def variants(name: str) -> set[str]:
    base = normal(name)
    found = {base}
    if base.startswith("SAN "):
        found.add("S " + base[4:])
    return found


def _contains(line: str, phrase: str) -> bool:
    return f" {phrase} " in f" {line} "


# ---------------------------------------------------------------- file reading

def kind(data: bytes) -> str:
    head = data[:8]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK"):
        return "xlsx"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "xls"
    if data.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html")):
        return "html"
    return "text"


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def rows_from_bytes(data: bytes, name: str) -> list[list[str]]:
    """Rows of cells; a PDF or a text file gives one cell per line."""
    found = kind(data)
    if found == "pdf":
        from pypdf import PdfReader
        try:
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        except Exception as exc:  # pypdf raises several unrelated types on damaged files
            raise Blocked(f"{name}: PDF non leggibile ({type(exc).__name__}). Esportare l'elenco in CSV "
                          "(vedi docs/v0_5_fonte_tensione_abitativa.md)") from exc
        rows = [[line] for line in text.splitlines() if line.strip()]
        if not rows:
            raise Blocked(f"{name}: il PDF non contiene testo estraibile (forse è una scansione). "
                          "Esportare l'elenco in CSV con le colonne comune;classe")
        return rows
    if found == "xlsx":
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise Blocked(f"{name}: file Excel non leggibile ({type(exc).__name__})") from exc
        rows = []
        for sheet in book.worksheets:
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if cell is None else str(cell).strip() for cell in row]
                if any(cells):
                    rows.append(cells)
        book.close()
        return rows
    if found == "xls":
        raise Blocked(f"{name}: formato Excel 97-2003 (.xls) non leggibile senza nuove librerie. "
                      "Aprirlo con Excel e salvarlo come .xlsx o CSV")
    if found == "html":
        raise Blocked(f"{name}: il server ha risposto con una pagina web, non con l'elenco. "
                      "Scaricare il file dal browser e usare --file-ata/--file-ada")
    text = _decode(data)
    lines = [line for line in text.splitlines() if line.strip()]
    sample = "\n".join(lines[:20])
    if any(sep in sample for sep in (";", "\t", ",")):
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";\t,")
            return [[cell.strip() for cell in row] for row in csv.reader(lines, dialect) if any(row)]
        except csv.Error:
            pass
    return [[line.strip()] for line in lines]


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    """Index of the first row that names a Comune column, with the known columns found in it."""
    for index, row in enumerate(rows[:30]):
        names = [normal(cell).lower() for cell in row]
        columns = {}
        for role, aliases in (("name", NAME_COLUMNS), ("class", CLASS_COLUMNS), ("code", CODE_COLUMNS),
                              ("province", PROVINCE_COLUMNS)):
            for position, cell in enumerate(names):
                if cell in aliases and role not in columns:
                    columns[role] = position
        if "name" in columns and len(row) > 1:
            return index, columns
    return None


# ---------------------------------------------------------------- matching

def match_ata(rows: list[list[str]], municipalities: dict[str, str], name: str) -> dict[str, str]:
    """{code: matched line} for the Comuni named anywhere in the ATA list."""
    lines = [normal(" ".join(row)) for row in rows]
    if not any(_contains(line, SANITY_ATA) for line in lines):
        raise Blocked(f"{name}: \"Torino\" non compare: il file non sembra l'elenco dei Comuni ATA "
                      f"o il testo non è estraibile. Prime righe lette: {_preview(rows)}")
    found = {}
    for code, town in municipalities.items():
        hits = [" ".join(row) for row, line in zip(rows, lines) if any(_contains(line, v) for v in variants(town))]
        if hits:
            found[code] = hits[0]
    return found


def match_ada(rows: list[list[str]], municipalities: dict[str, str], name: str) -> dict[str, tuple[str, str]]:
    """{code: (class as written, matched row)}; BLOCKED when a name is ambiguous or has no class."""
    header = _header(rows)
    candidates: dict[str, list[tuple[str, str]]] = {code: [] for code in municipalities}
    if header and "class" in header[1]:
        start, columns = header
        wanted = {normal(town): code for code, town in municipalities.items()}
        for alias_code, town in municipalities.items():
            for variant in variants(town):
                wanted.setdefault(variant, alias_code)
        for row in rows[start + 1:]:
            cell = lambda role: row[columns[role]].strip() if role in columns and columns[role] < len(row) else ""
            province = normal(cell("province"))
            if province and province not in ("TO", "TORINO", "CITTA METROPOLITANA DI TORINO"):
                continue
            code = re.sub(r"\D", "", cell("code"))
            code = code.zfill(6) if code else ""
            target = code if code in municipalities else wanted.get(normal(cell("name")))
            if target:
                candidates[target].append((cell("class"), " | ".join(c for c in row if c)))
    elif header:
        found = [cell for cell in rows[header[0]] if cell]
        raise Blocked(f"{name}: colonna della classe non trovata. Colonne lette: {', '.join(found)}. "
                      f"Nomi accettati: {', '.join(CLASS_COLUMNS)}")
    else:
        current = ""
        for row in rows:
            text = " ".join(c for c in row if c)
            line = normal(text)
            classes = CLASS_RE.findall(line)
            towns = [code for code, town in municipalities.items() if any(_contains(line, v) for v in variants(town))]
            if classes and not towns:
                # A heading applies to the following lines; a bare acronym only when it is the whole line,
                # so that a title such as "Elenco Comuni ADA Piemonte" is not taken for a class.
                if any(" " in c for c in classes) or line in classes:
                    current = _written(text, classes[-1])
                continue
            for code in towns:
                if len(set(classes)) > 1:
                    candidates[code].append(("?", text))
                else:
                    candidates[code].append((_written(text, classes[0]) if classes else current, text))
    problems, result = [], {}
    for code, hits in candidates.items():
        classes = {value for value, _ in hits}
        if not hits:
            continue
        if len(classes) > 1 or "?" in classes or "" in classes:
            lines = "; ".join(f"\"{row}\"" for _, row in hits[:3])
            problems.append(f"{municipalities[code]} ({code}): {lines}")
            continue
        result[code] = (hits[0][0], hits[0][1])
    if problems:
        raise Blocked(f"{name}: classe ambigua o assente per {len(problems)} Comuni, da verificare a mano "
                      f"o esportando un CSV comune;classe: " + " || ".join(problems))
    if not result:
        raise Blocked(f"{name}: nessuno dei 27 Comuni trovato. Prime righe lette: {_preview(rows)}")
    return result


def _written(text: str, normalised_class: str) -> str:
    """The class with the source's own spelling when it can be located, else the normalised form."""
    pattern = r"\b" + r"\W+".join(re.escape(word) for word in normalised_class.split()) + r"\b"
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    hit = re.search(pattern, plain, flags=re.IGNORECASE)
    if hit:
        closing = ")" if plain[hit.end():].lstrip().startswith(")") and "(" in hit.group(0) else ""
        return (hit.group(0) + closing).strip()
    return normalised_class


def _preview(rows: list[list[str]]) -> str:
    return " / ".join(" ".join(c for c in row if c)[:60] for row in rows[:3]) or "(nessuna)"


# ---------------------------------------------------------------- download

class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def page_links(html: str, base: str = PAGE_URL) -> dict[str, list[str]]:
    """{"ATA": [...], "ADA": [...]} download links named "Elenco ... ATA/ADA" on the regional page."""
    parser = _Links()
    parser.feed(html)
    found = {"ATA": [], "ADA": []}
    for href, text in parser.links:
        label = normal(text)
        if "ELENCO" in label and href:
            for key in found:
                if _contains(label, key):
                    found[key].append(urljoin(base, href))
    return found


def fetch(url: str, opener=urlopen, timeout: int = 60) -> bytes:
    if not url.startswith("https://"):
        raise Blocked(f"Indirizzo non https: {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    chunks, size = [], 0
    with opener(request, timeout=timeout) as response:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                raise Blocked(f"{url}: file oltre {MAX_BYTES // (1024 * 1024)} MB, non è l'elenco atteso")
            chunks.append(chunk)
    return b"".join(chunks)


def resolve_urls(opener=urlopen, timeout: int = 60) -> dict[str, str]:
    """Links currently on the regional page; the known links when the page cannot be read."""
    try:
        links = page_links(_decode(fetch(PAGE_URL, opener, timeout)))
    except (OSError, http.client.HTTPException, Blocked) as exc:
        print(f"Pagina regionale non letta ({exc}); uso gli indirizzi noti", flush=True)
        return {"ATA": ATA_URL, "ADA": ADA_URL}
    result = {}
    for key, known in (("ATA", ATA_URL), ("ADA", ADA_URL)):
        unique = sorted(set(links[key]))
        if len(unique) > 1:
            raise Blocked(f"La pagina regionale ha {len(unique)} link \"Elenco ... {key}\": {', '.join(unique)}. "
                          f"Scegliere con --url-{key.lower()}")
        if unique and unique[0] != known:
            print(f"Elenco {key}: la pagina indica un nuovo indirizzo {unique[0]}", flush=True)
        result[key] = unique[0] if unique else known
    return result


# ---------------------------------------------------------------- build

def build(out_dir: Path, *, ata_file: Path | None = None, ada_file: Path | None = None,
          ata_url: str | None = None, ada_url: str | None = None,
          municipalities: dict[str, str] | None = None, opener=urlopen, timeout: int = 60,
          now: datetime | None = None) -> dict:
    municipalities = municipalities or out.registry()
    origins, raw = {}, {}
    need_urls = (ata_file is None and not ata_url) or (ada_file is None and not ada_url)
    urls = resolve_urls(opener, timeout) if need_urls else {}
    for key, path, url in (("ATA", ata_file, ata_url), ("ADA", ada_file, ada_url)):
        if path is not None:
            data = Path(path).read_bytes()
            origins[key] = {"origine": "file_locale", "file": Path(path).name}
        else:
            url = url or urls[key]
            print(f"Download elenco {key}: {url}", flush=True)
            data = fetch(url, opener, timeout)
            origins[key] = {"origine": "download", "url": url}
        raw_name = f"elenco_{key.lower()}.{ {'pdf': 'pdf', 'xlsx': 'xlsx', 'xls': 'xls'}.get(kind(data), 'txt') }"
        raw[raw_name] = data
        origins[key].update({"formato": kind(data), "raw": raw_name, "sha256": out.sha256(data)})
    ata_rows = rows_from_bytes(raw[origins["ATA"]["raw"]], "Elenco ATA")
    ada_rows = rows_from_bytes(raw[origins["ADA"]["raw"]], "Elenco ADA")
    ata = match_ata(ata_rows, municipalities, "Elenco ATA")
    ada = match_ada(ada_rows, municipalities, "Elenco ADA")
    values, extra = {}, {}
    for code in municipalities:
        if code in ata:
            ata_cell = out.item("Sì", f"Presente nell'elenco regionale ATA ({ATA_ACT}): \"{ata[code][:80]}\"",
                                ATA_YEAR)
        else:
            ata_cell = out.item("No (assente dall'elenco regionale)",
                                f"Non presente nell'elenco regionale ATA ({ATA_ACT})", ATA_YEAR)
        if code in ada:
            ada_cell = out.item(ada[code][0], f"{ADA_ACT}; riga della fonte: \"{ada[code][1][:80]}\"", ADA_YEAR)
        else:
            ada_cell = out.item("", f"Comune non trovato nell'elenco ADA ({ADA_ACT})", ADA_YEAR,
                                note=("Dato mancante nella fonte: non vale zero né \"nessun disagio\"; verificare "
                                      "se l'elenco copre tutti i Comuni piemontesi."), flag=True)
        values[code] = {"ATA": ata_cell, "ADA": ada_cell}
        extra[code] = {"ata_in_elenco": "1" if code in ata else "0", "ada_classe_fonte": ada.get(code, ("",))[0]}
    manifest = {
        "schema_version": "0.5-tensione-abitativa-1",
        "epah_indicator": "Handbook EPAH 1, tab. 5 (Policy and regulatory framework): Existing rent regulation",
        "relation": "descrive in parte (classificazioni amministrative), non misura",
        "territorial_level": "comunale",
        "acts": {"ATA": ATA_ACT, "ADA": ADA_ACT}, "page_url": PAGE_URL, "origins": origins,
        "ata_found": sorted(ata), "ada_found": len(ada), "ada_classes": sorted({v for v, _ in ada.values()}),
        "matching": "nome normalizzato (senza accenti, apostrofi, maiuscole) o codice ISTAT se presente",
        "update_check": "Verificare se gli elenchi sono stati aggiornati dopo gli atti del 2003 e del 2019",
        "canonical_data_modified": False,
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE, year=f"{ATA_YEAR}, {ADA_YEAR}",
                             items=ITEMS, values=values, municipalities=municipalities, extra_columns=extra,
                             manifest=manifest, raw_files=raw, now=now)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah fonti tensione-abitativa", description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, help=f"Cartella nuova; predefinita work/fonti/{PREFIX}-<data>")
    parser.add_argument("--file-ata", type=Path, help="Elenco Comuni ATA già scaricato (PDF, XLSX, CSV o testo)")
    parser.add_argument("--file-ada", type=Path, help="Elenco Comuni ADA già scaricato (PDF, XLSX, CSV o testo)")
    parser.add_argument("--url-ata", help="Indirizzo https dell'elenco ATA, se diverso da quello sulla pagina")
    parser.add_argument("--url-ada", help="Indirizzo https dell'elenco ADA, se diverso da quello sulla pagina")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or out.default_out_dir(PREFIX)
    try:
        manifest = build(out_dir, ata_file=args.file_ata, ada_file=args.file_ada,
                         ata_url=args.url_ata, ada_url=args.url_ada)
    except http.client.HTTPException as exc:
        parser.exit(2, f"BLOCKED: download interrotto ({type(exc).__name__}): riprova, oppure scarica gli "
                       f"elenchi a mano da {PAGE_URL} e usa --file-ata / --file-ada\n")
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir / TABLE}")
    print(f"Comuni nell'elenco ATA ({ATA_ACT}): {len(manifest['ata_found'])} su 27")
    print(f"Comuni trovati nell'elenco ADA ({ADA_ACT}): {manifest['ada_found']} su 27; "
          f"classi lette: {', '.join(manifest['ada_classes'])}")
    print("Classificazioni amministrative: non misurano la povertà energetica né il livello degli affitti.")
    return 0
