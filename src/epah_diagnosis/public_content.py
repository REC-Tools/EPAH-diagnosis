"""What must never reach the public repository or the public site.

Looks for access keys, personal data and questionnaire files. The messages name the
file and the kind of problem, never the value found. A clean result is not proof that
a file is anonymous: names and addresses, for example, are not recognised.
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

# Italian fiscal code, also when digits are replaced by letters (omocodia). At least
# one digit is required, so that ordinary words and random letters do not match.
# The lookarounds treat `_` as a separator, which `\b` does not.
FISCAL_CODE = re.compile(
    r"(?<![A-Za-z0-9])(?=[A-Za-z]*\d)[A-Z]{6}[0-9LMNP-V]{2}[A-Z][0-9LMNP-V]{2}[A-Z][0-9LMNP-V]{3}[A-Z]"
    r"(?![A-Za-z0-9])", re.IGNORECASE)
IBAN = re.compile(r"(?<![A-Za-z0-9])IT\d{2} ?[A-Z] ?\d{3}(?: ?[A-Z0-9]){19}(?![A-Za-z0-9])", re.IGNORECASE)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
# 0039 right after a decimal point is part of a number: "362.003906 276.159656" in a map.
_PHONE = re.compile(r"(?<![\w+])(?:\+|(?<!\d\.)00)39[ .-]?\d(?:[ .-]?\d){7,10}(?!\d)")
_KEY = re.compile(
    r"sk-ant-[\w-]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|AKIA[0-9A-Z]{16}"
    r"|AIza[\w-]{35}|xox[abprs]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
_EMBEDDED = re.compile(r"data:[\w/+.;=-]*;base64,[A-Za-z0-9+/=\s]*")  # images inside a page

# Mailboxes of public bodies cited as sources, and domains reserved for examples.
EMAIL_DOMAINS = ("dati.piemonte.it", "regione.piemonte.it", "atc.torino.it", "istat.it",
                 "example.org", "example.com", "example.net", "invalid", "test")

# Columns and wording written by `epah questionario`; the counts are not public either.
_QUESTIONNAIRE_COLUMNS = {"response_id", "domanda_id", "n_risposte"}
_QUESTIONNAIRE_NATURE = "descriptive_counts_not_prevalence_estimates"
RESERVED_FOLDER = "riservato"


def _email(text: str) -> bool:
    return any(not any(domain == d or domain.endswith("." + d) for d in EMAIL_DOMAINS)
               for domain in map(str.lower, _EMAIL.findall(text)))


def text_problems(text: str) -> list[str]:
    """Kinds of private content in ``text``; the values are never returned."""
    text = _EMBEDDED.sub("", text)
    checks = (("chiave di accesso", _KEY.search(text)), ("codice fiscale", FISCAL_CODE.search(text)),
              ("IBAN", IBAN.search(text)), ("indirizzo e-mail", _email(text)),
              ("numero di telefono", _PHONE.search(text)))
    return [kind for kind, found in checks if found]


def questionnaire_problems(name: str, text: str) -> list[str]:
    suffix = PurePosixPath(name).suffix.lower()
    if suffix == ".csv":
        header = text.lstrip("\ufeff").split("\n", 1)[0]
        if _QUESTIONNAIRE_COLUMNS & {c.strip(' "\r') for c in re.split("[,;\t]", header)}:
            return ["dati del questionario"]
    if suffix == ".json" and _QUESTIONNAIRE_NATURE in text:
        return ["dati del questionario"]
    return []


def in_reserved_folder(name: str) -> bool:
    return RESERVED_FOLDER in (part.lower() for part in PurePosixPath(name).parts)


def pdf_text(path: Path) -> str:
    """Page text and metadata, compressed streams included; ValueError if unreadable."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        parts = [str(value) for value in (reader.metadata or {}).values()]
        parts += [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # pypdf raises several unrelated types on damaged files
        raise ValueError(f"PDF illeggibile ({type(exc).__name__})") from exc
    return "\n".join(parts)
