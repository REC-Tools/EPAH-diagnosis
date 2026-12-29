"""Citable values of a run and the check of the numbers written in a Word report (v0.6.1).

Reader: whoever writes the EPAH technical-assistance reports. Numbers copied by
hand end up with the wrong Comune, unit or year. Every run therefore writes
`valori_citabili.csv`: one row per available value, with the number as it is to
be written and a short reference such as ``[E:001121-H46]`` to paste after it.
`epah report controlla FILE.docx` reads the report and compares each reference
with the observations of the run (never with the CSV, which a spreadsheet may
have changed).

Limits: only numbers followed by a reference are compared. Quantities without
one are listed, because the program cannot know what they refer to. The report
is read on this computer, never changed and never sent anywhere. A matching
number is correctly copied, not scientifically approved.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

from .segnali_questionario_v0_5 import _safe_cell
from .sheet_text_v0_6 import CATEGORY, display_source, format_value

STATUS = "technical_draft_do_not_publish"
FILE = "valori_citabili.csv"
HEADER = ("riferimento", "codice_istat", "comune", "indicatore_id", "indicatore", "valore", "unita", "periodo",
          "natura", "dettaglio", "fonte", "avvertenza", "citazione", "run", "atlante_sha256", "stato")
REFERENCE = re.compile(r"\[E:\s*(\d{6})\s*-\s*([\w-]+?)\s*\]")
_NUMBER = r"(?<![\d.,])(?:<\s?)?(?:(?<!\w)[-\u2212])?\d+(?:[.,]\d+)*"
_YEAR = re.compile(r"(?<![\d.,])(?:19|20)\d{2}(?![\d]|[.,]\d)")
# Words accepted in place of the unit of the table.
_SYNONYMS = {"%": ("%", "per cento", "percento"), "€": ("€", "euro"), "min": ("minuti", "min"),
             "m": ("metri", "m"), "GG": ("GG", "gradi giorno", "gradi-giorno"),
             "°C·giorno": ("°C·giorno", "gradi giorno", "gradi-giorno"),
             "giorni/anno": ("giorni/anno", "giorni all'anno", "giorni l'anno"),
             "corse/ora": ("corse/ora", "corse all'ora", "corse l'ora"), "kg": ("kg", "chilogrammi", "chili")}
MAX_XML = 50 * 1024 * 1024
PARTS = ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


# --- table of the run -------------------------------------------------------------------

def read_run(run_dir: Path) -> tuple[list[dict], str]:
    """Observations of a run and the SHA-256 of its atlas, after checking the review manifest."""
    review = run_dir / "review"
    data = (review / "observations.csv").read_bytes()
    manifest = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("outputs_sha256", {}).get("observations.csv") != hashlib.sha256(data).hexdigest():
        raise ValueError(f"observations.csv della run {run_dir.name} non corrisponde al suo manifest")
    atlas = str(manifest.get("reference_atlas_sha256", {}).get("atlas_data.json", ""))
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""))), atlas


def citable(observations: list[dict], run: str, atlas_sha256: str) -> dict[str, dict]:
    """{reference: row} of the available values; missing values cannot be cited."""
    result = {}
    for row in observations:
        if row["missing_reason"]:
            continue
        reference = f"{row['municipality_code']}-{row['indicator_id']}"
        value = row["value"] if row["unit"] == CATEGORY else format_value(row["value"], row["unit"])
        result[reference] = {
            "riferimento": f"[E:{reference}]", "codice_istat": row["municipality_code"],
            "comune": row["municipality"], "indicatore_id": row["indicator_id"],
            "indicatore": row["indicator_name"], "valore": value, "unita": row["unit"],
            "periodo": row["reference_period"],
            "natura": row.get("data_nature", ""), "dettaglio": row.get("spatial_detail", ""), "fonte": display_source(row["source"]),
            "avvertenza": row["note"] if row["note_flag"] == "true" else "",
            "citazione": f"{row['municipality']}: {value} ({row['reference_period']}) [E:{reference}]",
            "run": run, "atlante_sha256": atlas_sha256, "stato": f"bozza tecnica · {STATUS}",
        }
    return result


def write_table(run_dir: Path) -> Path:
    """Write `valori_citabili.csv` in the run folder (`;`, UTF-8 with BOM, for Excel); never overwrite."""
    observations, atlas = read_run(run_dir)
    target = run_dir / FILE
    with target.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";", lineterminator="\n")
        writer.writerow(HEADER)
        for row in citable(observations, run_dir.name, atlas).values():
            writer.writerow([_safe_cell(row[name]) for name in HEADER])
    return target


# --- text of the Word file --------------------------------------------------------------

@dataclass
class Block:
    """One paragraph; ``context`` is where Comune and period may also be written."""
    text: str
    context: str


def _paragraph(node: ET.Element) -> str:
    """Visible text of one paragraph: deleted and moved-away text and nested boxes stay out."""
    parts = []
    for child in node:
        if child.tag in (_W + "p", _W + "del", _W + "moveFrom", _FALLBACK):
            continue
        if child.tag == _W + "t":
            parts.append(child.text or "")
        elif child.tag in (_W + "tab", _W + "br", _W + "cr"):
            parts.append(" ")
        elif child.tag == _W + "noBreakHyphen":
            parts.append("-")
        else:
            parts.append(_paragraph(child))
    return "".join(parts)


def _table_rows(node: ET.Element):
    """Rows of a table, also inside content controls; rows of nested tables are read with their cell."""
    for child in node:
        if child.tag == _W + "tr":
            yield child
        else:
            yield from _table_rows(child)


def _collect(node: ET.Element, context: str | None, out: list[Block]) -> None:
    for child in node:
        if child.tag in (_W + "del", _W + "moveFrom", _FALLBACK):
            continue
        if child.tag == _W + "tbl":
            # In a table the Comune and the year usually are in the first row or first cell.
            rows = list(_table_rows(child))
            texts = [" ".join(_clean(_paragraph(p)) for p in row.iter(_W + "p")) for row in rows]
            for row, text in zip(rows, texts):
                _collect(row, f"{texts[0]} {text}", out)
        elif child.tag == _W + "p":
            text = _clean(_paragraph(child))
            if text:
                out.append(Block(text, context or text))
            _collect(child, None, out)  # text boxes anchored in the paragraph
        else:
            _collect(child, context, out)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00ad", "").replace("’", "'")).strip()


def read_docx(path: Path) -> list[Block]:
    """Paragraphs of the body, footnotes and endnotes of a .docx file."""
    blocks: list[Block] = []
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if PARTS[0] not in names:
                raise ValueError(f"{path.name} non è un documento Word (.docx)")
            for part in PARTS:
                if part not in names:
                    continue
                if archive.getinfo(part).file_size > MAX_XML:
                    raise ValueError(f"{path.name}: testo troppo grande per essere controllato")
                data = archive.read(part)
                # Word never writes a DOCTYPE; entities could expand without limit.
                if b"<!DOCTYPE" in data or "<!DOCTYPE".encode("utf-16-le") in data:
                    raise ValueError(f"{path.name}: XML non ammesso in {part}")
                _collect(ET.fromstring(data), None, blocks)
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValueError(f"{path.name} non è un documento Word (.docx) leggibile") from exc
    return blocks


# --- comparison -------------------------------------------------------------------------

@dataclass
class Report:
    checked: int = 0
    errors: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    unreferenced: list[str] = field(default_factory=list)


def _unit_pattern(unit: str) -> str:
    words = sorted(_SYNONYMS.get(unit, (unit,)), key=len, reverse=True)
    return "(?:" + "|".join(re.escape(w) + (r"(?!\w)" if w[-1].isalnum() else "") for w in words) + ")"


def _head(unit: str) -> str:
    """'€ per contribuente' -> '€'; '% dei residenti' -> '%'."""
    return unit.split()[0] if unit.split() else ""


def _digits(text: str) -> str:
    return re.sub(r"\s", "", text).replace("\u2212", "-")


def _excerpt(text: str, end: int) -> str:
    start = max(0, end - 90)
    return ("…" if start else "") + text[start:end].strip()


def _names(text: str, towns: set[str]) -> set[str]:
    """Comuni named in the text; a longer name hides a shorter one inside it."""
    found, rest = set(), text.casefold()
    for town in sorted(towns, key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(town.casefold().replace("’", "'")) + r"(?!\w)"
        rest, count = re.subn(pattern, " ", rest)
        if count:
            found.add(town)
    return found


def _check_one(row: dict, segment: str, context: str, towns: set[str]) -> tuple[list[str], tuple[int, int] | None]:
    """Problems of one cited value and the span of the quantity it covers in ``segment``."""
    problems, span = [], None
    if row["unita"] == CATEGORY:
        value = row["valore"].replace("’", "'")
        # Short classes ("E") are compared with their case: "e" is a word.
        flags = 0 if len(value) <= 3 else re.IGNORECASE
        if not re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", segment, flags):
            problems.append(f"nel testo non c'è la classe della run: {row['valore']}")
    else:
        number, unit = re.match(r"(<?-?[\d.,]+)\s*(.*)", row["valore"]).groups()
        numbers = list(re.finditer(rf"({_NUMBER})(\s*{_unit_pattern(_head(unit))})?", segment))
        exact = [m for m in numbers if _digits(m[1]) == number]
        good = [m for m in exact if m[2] or not unit]
        if good:
            span = good[-1].span()
        elif exact:
            span = exact[-1].span()
            problems.append(f"unità diversa o assente: la run dice {row['valore']}")
        else:
            other = [m for m in numbers if m[2]] or [m for m in numbers if not _YEAR.fullmatch(m[1])]
            span = other[-1].span() if other else None
            written = f"nel testo {other[-1][0].strip()}, " if other else "manca il numero, "
            problems.append(f"{written}nella run {row['valore']}")
    years = set(_YEAR.findall(row["periodo"]))
    if years:
        written = set(_YEAR.findall(segment)) or set(_YEAR.findall(context))
        if not written:
            problems.append(f"periodo non indicato: è {row['periodo']}")
        elif not written & years:
            problems.append(f"periodo diverso: nel testo {', '.join(sorted(written))}, nella run {row['periodo']}")
    named = _names(segment, towns) or _names(context, towns)
    if named and row["comune"] not in named:
        problems.append(f"Comune diverso: nel testo {', '.join(sorted(named))}, il riferimento è di {row['comune']}")
    return problems, span


def check(blocks: list[Block], table: dict[str, dict]) -> Report:
    """Compare every reference of the report with the table, and list the quantities without one."""
    report = Report()
    towns = {row["comune"] for row in table.values()}
    heads = {_head(re.sub(r"^<?-?[\d.,]+\s*", "", r["valore"])) for r in table.values() if r["unita"] != CATEGORY}
    # A bare "m" or "min" is too common in prose to list; with a reference it is still checked.
    listed = re.compile(rf"{_NUMBER}\s*(?:" + "|".join(_unit_pattern(h) for h in sorted(heads - {"", "m", "min"})) + ")"
                        ) if heads - {"", "m", "min"} else None
    for number, block in enumerate(blocks, 1):
        covered, start = [], 0
        plain_context = REFERENCE.sub(" ", block.context)
        for found in REFERENCE.finditer(block.text):
            segment, offset, start = block.text[start:found.start()], start, found.end()
            report.checked += 1
            place = f"Paragrafo {number}: \"{_excerpt(block.text, found.end())}\""
            row = table.get(f"{found[1]}-{found[2]}")
            if row is None:
                report.errors.append(f"{place}\n    riferimento assente dalla run: codice errato, dato mancante "
                                     "o indicatore non acquisito")
                covered.append((offset, found.end()))
                continue
            problems, span = _check_one(row, segment, plain_context, towns)
            if span:
                covered.append((offset + span[0], offset + span[1]))
            if problems:
                report.errors.append(place + "".join(f"\n    {p}" for p in problems))
            elif row["avvertenza"]:
                report.cautions.append(f"{place}\n    {row['avvertenza']}")
        if listed is None:
            continue
        for found in listed.finditer(block.text):
            if not any(a < found.end() and found.start() < b for a, b in covered):
                report.unreferenced.append(f"Paragrafo {number}: \"{_excerpt(block.text, found.end())}\"")
    return report


def render(report: Report, run: str) -> str:
    lines = [f"Confronto con la run {run}: {report.checked} valori con riferimento, "
             f"{len(report.errors)} da correggere."]
    for title, items in (("DA CORREGGERE", report.errors),
                         ("CORRETTI, MA CON UN'AVVERTENZA DA RIPORTARE NEL TESTO", report.cautions),
                         ("NUMERI SENZA RIFERIMENTO, NON CONTROLLATI", report.unreferenced)):
        if items:
            lines += ["", f"{title} ({len(items)})", *(f"- {item}" for item in items)]
    if not report.checked:
        lines += ["", f"Nessun riferimento trovato: copiarli dalla colonna 'citazione' di {FILE}."]
    lines += ["", "Un numero che coincide è copiato bene, non approvato scientificamente."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="epah report controlla",
        description="Confronta i numeri di un report Word con i valori citabili di una run. Il file resta sul "
                    "computer e non viene modificato. Codice di uscita 1 se c'è qualcosa da correggere.")
    parser.add_argument("file", type=Path, help="Report in formato .docx")
    parser.add_argument("--run-dir", type=Path, help="Run da usare (predefinita: ultima riuscita in work/runs)")
    args = parser.parse_args(argv)
    try:
        from .municipal_dashboard_v0_5 import run_targets
        run_dir = run_targets(args.run_dir)[0].parents[1]
        observations, atlas = read_run(run_dir)
        report = check(read_docx(args.file), citable(observations, run_dir.name, atlas))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(render(report, run_dir.name))
    return 1 if report.errors or not report.checked else 0
