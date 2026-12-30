"""Validate a questionnaire CSV export against the schema; read-only.

Messages never echo cell contents (a free-text cell could hold personal data):
they name only the row number and the column.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from pathlib import Path

from ..public_content import FISCAL_CODE, IBAN
from . import kobo
from .schema import NONE, columns, load_places, load_schema

MAX_BYTES = 20_000_000
MAX_ROWS_SHOWN = 8
# Google Forms always prepends the response time as the first column; its header
# follows the Google UI language. Known and ignored: the column is neither scanned
# for personal data (a timestamp looks like a phone number), nor kept in records.
TIMESTAMP_HEADERS = frozenset({"Informazioni cronologiche", "Timestamp"})
_COMPACT_FORBIDDEN = ("email", "telefon", "phone", "indirizzo", "address", "cognome", "surname",
                      "nominativo", "codicefiscale", "fiscalcode", "cellulare", "firstname",
                      "lastname", "fullname", "nomecompleto", "postcode", "taxcode")
_TOKEN_FORBIDDEN = {"nome", "name", "mail", "tel", "cell", "mobile", "via", "civico", "cf", "ssn",
                    "iban", "ip", "cap", "zip", "contatto", "contact", "indirizzi", "whatsapp"}
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)\+?\d[\d .\-/]{7,}\d(?!\d)")


def forbidden_header(name: str) -> bool:
    """True when a header looks like a personal-data field (name, e-mail, phone, ...)."""
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if t]
    compact = "".join(tokens)
    return (any(t in _TOKEN_FORBIDDEN for t in tokens)
            or any(word in compact for word in _COMPACT_FORBIDDEN))


def looks_personal(value: str, *, phone: bool = True) -> bool:
    return bool(_EMAIL.search(value) or FISCAL_CODE.search(value) or IBAN.search(value)
                or (phone and _PHONE.search(value)))


def _delimiter(text: str) -> str:
    quoted, end = False, len(text)
    for i, char in enumerate(text):  # a quoted column name (the privacy notice) may span several lines
        if char == '"':
            quoted = not quoted
        elif char == "\n" and not quoted:
            end = i
            break
    header = re.sub(r'"[^"]*"', "", text[:end])  # separators only, not the punctuation of the names
    return ";" if header.count(";") > header.count(",") else ","


def read_export(path: Path) -> tuple[str, str, list[str], list[list[str]]]:
    """Return (sha256, delimiter, header, rows); raises ValueError with an Italian message."""
    if not path.is_file():
        raise ValueError(f"File non trovato: {path.name}")
    if path.suffix.lower() != ".csv":
        raise ValueError("Serve un file .csv (in Excel: Salva con nome, CSV UTF-8)")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("File troppo grande per un questionario locale (oltre 20 MB)")
    try:
        raw = path.read_bytes()
    except OSError:
        raise ValueError("Impossibile leggere il file: chiuderlo in Excel (o in altri programmi) "
                         "e ripetere") from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Il file non è in UTF-8: riesportarlo come 'CSV UTF-8'") from None
    delimiter = _delimiter(text)
    try:
        table = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error:
        raise ValueError("Il file non è un CSV leggibile") from None
    # blank rows inside the data are kept so that row numbers match the spreadsheet
    filled = [i for i, r in enumerate(table) if any(cell.strip() for cell in r)]
    table = table[filled[0]:filled[-1] + 1] if filled else []
    if not table:
        raise ValueError("Il file è vuoto")
    return (hashlib.sha256(raw).hexdigest(), delimiter,
            [h.strip() for h in table[0]], table[1:])


def check_rows(header: list[str], rows: list[list[str]], schema: dict | None = None,
               municipalities: dict[str, str] | None = None) -> dict:
    """Validate; returns {'blocked': [...], 'errors': [...], 'records': [...]} (Italian text)."""
    schema = schema or load_schema()
    municipalities = municipalities if municipalities is not None else load_places(schema)
    questions = {q["id"]: q for q in schema["questions"]}
    blocked: list[str] = []
    issues: dict[tuple[str, str], list[int]] = defaultdict(list)

    # a header that looks personal is probably a data row (missing header): never echo it
    shown = {h: f"n. {i} (nome nascosto: manca l'intestazione?)" if looks_personal(h) else h
             for i, h in enumerate(header, start=1)}
    seen_headers = set()
    for name in header:
        if name in seen_headers:
            issues[("colonna ripetuta", shown[name])] = []
        seen_headers.add(name)
    forbidden = [h for h in header
                 if h not in questions and h not in TIMESTAMP_HEADERS and forbidden_header(h)]
    for name in forbidden:
        blocked.append(f"colonna '{shown[name]}' sembra un dato personale (nome, recapito, indirizzo, "
                       "codice fiscale): eliminarla dall'esportazione e dal modulo")
    for name in header:
        if name not in questions and name not in forbidden and name not in TIMESTAMP_HEADERS:
            issues[("colonna non prevista dallo schema (eliminarla)", shown[name])] = []
    for name in columns(schema):
        if name not in header:
            issues[("colonna obbligatoria mancante", name)] = []
    if not rows:
        issues[("nessuna risposta nel file", "-")] = []

    index = {h: i for i, h in enumerate(header)}
    pii_hits: dict[str, list[int]] = defaultdict(list)
    records: list[dict[str, str]] = []
    record_rows: list[int] = []
    for number, cells in enumerate(rows, start=2):  # line 1 is the header
        if not any(cell.strip() for cell in cells):
            continue
        if len(cells) != len(header):
            issues[("numero di celle diverso dall'intestazione", "-")].append(number)
            continue
        record = {h: cells[i].strip() for h, i in index.items() if h not in TIMESTAMP_HEADERS}
        records.append(record)
        record_rows.append(number)
        for name, value in record.items():
            if value and looks_personal(value, phone=name != "response_id"):
                pii_hits[name].append(number)
        for qid, q in questions.items():
            if qid not in record:
                continue
            value = record[qid]
            if not value:
                if qid == "consent":
                    issues[("consenso mancante: la riga non va esportata", qid)].append(number)
                elif q["required"]:
                    issues[("valore mancante", qid)].append(number)
            elif q["type"] == "id":
                phone_like = (re.fullmatch(r"[\d_-]+", value)
                              and sum(ch.isdigit() for ch in value) >= 9)
                if not re.fullmatch(q["pattern"], value) or phone_like:
                    issues[("identificativo non ammesso (solo codice casuale, mai un recapito)", qid)].append(number)
            elif q["type"] == "municipality":
                if value not in municipalities:
                    hint = " (zeri iniziali persi?)" if value.zfill(6) in municipalities else ""
                    issues[("Comune non ammesso: serve un codice ISTAT o di gruppo del codebook" + hint, qid)].append(number)
            elif q["type"] == "multiple_choice":
                chosen = value.split()
                if len(set(chosen)) != len(chosen) or not set(chosen) <= {v["value"] for v in q["values"]}:
                    issues[("valore non ammesso (vedi codebook)", qid)].append(number)
                elif NONE in chosen and len(chosen) > 1:
                    issues[(f"'{NONE}' insieme ad altre risposte", qid)].append(number)
            elif value not in {v["value"] for v in q["values"]}:
                text = ("consenso non dato: la riga va esclusa dall'esportazione" if qid == "consent"
                        else "valore non ammesso (vedi codebook)")
                issues[(text, qid)].append(number)
    for name, numbers in pii_hits.items():
        blocked.append(f"colonna '{shown[name]}': righe {_rows(numbers)} contengono qualcosa che somiglia a "
                       "e-mail, telefono, codice fiscale o IBAN")
    if "response_id" in index:
        by_id: dict[str, list[int]] = defaultdict(list)
        for number, rec in zip(record_rows, records):
            if rec["response_id"]:
                by_id[rec["response_id"]].append(number)
        duplicated = [n for numbers in by_id.values() if len(numbers) > 1 for n in numbers[1:]]
        if duplicated:
            issues[("identificativo di risposta duplicato", "response_id")] = duplicated
    errors = [(f"{label} · colonna '{col}'" if col != "-" else label)
              + (f" · righe {_rows(nums)}" if nums else "") for (label, col), nums in issues.items()]
    return {"blocked": blocked, "errors": errors, "records": records}


def _rows(numbers: list[int]) -> str:
    shown = ", ".join(map(str, numbers[:MAX_ROWS_SHOWN]))
    return shown + (f" e altre {len(numbers) - MAX_ROWS_SHOWN}" if len(numbers) > MAX_ROWS_SHOWN else "")


def check_file(path: Path, *, schema: dict | None = None,
               municipalities: dict[str, str] | None = None) -> dict:
    """Full validation of one export. status is OK or BLOCKED; never raises on bad content."""
    schema = schema or load_schema()
    try:
        digest, delimiter, header, rows = read_export(path)
    except ValueError as exc:
        return {"status": "BLOCKED", "blocked": [], "errors": [str(exc)], "records": [],
                "sha256": None, "n_rows": 0, "schema_version": schema["schema_version"]}
    if kobo.is_incomplete(header):
        return {"status": "BLOCKED", "blocked": [], "records": [], "sha256": digest, "n_rows": 0,
                "errors": ["export di KoboToolbox incompleto: riesportare con tutte le colonne, "
                           "comprese _uuid e _submission_time"],
                "schema_version": schema["schema_version"]}
    source, extra = "generic", {}
    if kobo.is_kobo(header):
        municipalities = municipalities if municipalities is not None else load_places(schema)
        extra = kobo.notes(header, rows)
        header, rows = kobo.to_schema(header, rows, schema, municipalities)
        source = "kobotoolbox"
    result = check_rows(header, rows, schema, municipalities)
    n_rows = sum(any(c.strip() for c in r) for r in rows)
    if extra.get("excluded_rows") and not n_rows:
        result["errors"].append("nessuna risposta utilizzabile: tutte non approvate o in sospeso in KoboToolbox")
    result.update(extra, source=source, sha256=digest, n_rows=n_rows, schema_version=schema["schema_version"],
                  status="OK" if not (result["blocked"] or result["errors"]) else "BLOCKED")
    return result


def format_report(result: dict, file_name: str) -> str:
    lines = [f"CONTROLLO QUESTIONARIO (schema v{result['schema_version']}) - {file_name}",
             f"Righe di risposta: {result['n_rows']}"]
    if result.get("source") == "kobotoolbox":
        lines.append("Formato: KoboToolbox (colonne di servizio ignorate).")
        if result["test_form"]:
            lines.append("ATTENZIONE: export del modulo di PROVA, risposte inventate: non usarlo come dato reale.")
        if result["excluded_rows"]:
            lines.append(f"Righe escluse perché non approvate o in sospeso in KoboToolbox: {result['excluded_rows']}.")
        if result["rows_with_account"]:
            lines.append(f"ATTENZIONE: {result['rows_with_account']} risposte inviate con un account: "
                         "il nome utente resta nel CSV, attivare l'invio senza account.")
    lines += [f"BLOCKED (dati personali): {m}" for m in result["blocked"]]
    lines += [f"ERRORE: {m}" for m in result["errors"]]
    if result["status"] == "OK":
        lines.append("OK: file conforme allo schema, consenso presente in tutte le righe, nessun "
                     "identificativo duplicato, nessuna colonna personale fra le risposte.")
    else:
        lines.append("BLOCKED: file NON utilizzabile. Correggere l'esportazione e ripetere il controllo. "
                     "Nessun valore delle celle è mostrato qui, per tutela dei dati.")
    return "\n".join(lines)
