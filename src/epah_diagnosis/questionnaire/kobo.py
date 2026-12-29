"""KoboToolbox: build the form (XLSForm) from the schema and read its CSV export.

The export carries either the codes ("Question & choice names" / "XML values and
headers") or the Italian texts ("Question & choice labels", the default). Both are
turned into the schema columns; ``check_rows`` then validates them as usual.
Anything not recognised is passed through unchanged, so that the check reports it.
"""
from __future__ import annotations

import re
from pathlib import Path

from .schema import NONE

FORM_NAME = "modulo_kobotoolbox_v0_3.xlsx"
MUNICIPALITY_TEXT = "In quale Comune vive la famiglia?"
TEST_NOTE = "PROVA: inserire solo risposte inventate."
TEST_NOTE_NAME = "avviso_prova"
# The whole notice is the label of a note, because the web form shows hints small, grey and in
# italics. The export then repeats it as a column name: the fixed title makes it recognisable
# whatever the controller writes (contacts included).
NOTICE_LABEL = "Informativa sul trattamento dei dati personali"
NOTICE_NAME = "informativa"
NOTICE_PLACEHOLDER = ("[SPAZIO PER L'INFORMATIVA] Qui comparirà il testo fornito dal titolare del trattamento "
                      "(art. 13 GDPR). Finché manca, il modulo serve solo per le prove.")
MAX_NOTICE = 30_000  # an Excel cell holds 32,767 characters: room for the title and the links
_BARE_URL = re.compile(r"(?<![(\[<\w])https?://[^\s<>()\[\]]*[^\s<>()\[\].,;:!?'\"»]")
GROUP_PREFIX = "sez_"
ID_COLUMN = "_uuid"
STATUS_COLUMN = "_validation_status"
# Label or uid, depending on the export format; "on hold" is not approved either.
EXCLUDED_STATUS = frozenset({"not approved", "on hold", "validation_status_not_approved",
                             "validation_status_on_hold"})
# Columns added by KoboToolbox: dropped here, never kept in records nor echoed.
# _submitted_by may hold an account name: it is counted (see ``notes``), never shown.
# Columns that exist only if the form collects personal data (username, phonenumber,
# deviceid, ...) are left out on purpose: the check must keep reporting them.
SERVICE_COLUMNS = frozenset({
    "_id", "_uuid", "_submission_time", "_validation_status", "_notes", "_status", "_submitted_by",
    "__version__", "_tags", "_index", "meta/rootUuid", "meta/instanceID", "meta/deprecatedID",
    "formhub/uuid", "start", "end", "today",
})


def is_kobo(header: list[str]) -> bool:
    return ID_COLUMN in header and "_submission_time" in header


def is_incomplete(header: list[str]) -> bool:
    """A KoboToolbox export without the columns that identify and date the responses."""
    return not is_kobo(header) and "__version__" in header and "_id" in header


def notes(header: list[str], rows: list[list[str]]) -> dict:
    """Facts lost once the service columns are dropped; counts only, never values."""
    def column(name):
        i = header.index(name) if name in header else None
        return [r[i].strip() for r in rows if len(r) == len(header)] if i is not None else []
    return {"test_form": any(h.rpartition("/")[2] == TEST_NOTE_NAME or _squash(h) == TEST_NOTE for h in header),
            "excluded_rows": sum(v.lower() in EXCLUDED_STATUS for v in column(STATUS_COLUMN)),
            "rows_with_account": sum(bool(v) for v in column("_submitted_by"))}


def question_text(question: dict) -> str:
    """Text shown in the form: the municipality is chosen by name, not typed as a code."""
    return MUNICIPALITY_TEXT if question["type"] == "municipality" else question["text_it"]


def _choices(question: dict, municipalities: dict[str, str]) -> list[tuple[str, str]]:
    if question["type"] == "municipality":
        return list(municipalities.items())
    return [(v["value"], v["label_it"]) for v in question["values"]]


def _squash(text: str) -> str:
    return " ".join(text.split())


def notice_label(text: str) -> str:
    """Title and text of the notice, in the Markdown of the web form; bare addresses become links."""
    return f"**{NOTICE_LABEL}**\n\n" + _BARE_URL.sub(lambda m: f"[{m[0]}]({m[0]})", text)


def _is_notice(name: str, titles: set[str]) -> bool:
    """True for the column of the notice, by name or by title, with or without its group."""
    if name.rpartition("/")[2] == NOTICE_NAME:
        return True
    title, _, text = name.partition("/")
    return _squash(text if title in titles else name).lstrip("*# ").startswith(NOTICE_LABEL)


def _answer_columns(header: list[str], questions: dict[str, dict], titles: set[str]) -> dict[int, tuple[str, str]]:
    """Position -> (question, code) of the 0/1 columns, one per answer of a multiple choice."""
    known = {}
    for qid, q in questions.items():
        if q["type"] == "multiple_choice":
            for v in q["values"]:
                known[f"{qid}/{v['value']}"] = known[_squash(f"{question_text(q)}/{v['label_it']}")] = (qid, v["value"])
    found = {}
    for i, name in enumerate(header):
        group, _, rest = name.partition("/")
        key = _squash(rest if group in titles or group.startswith(GROUP_PREFIX) else name)
        if key in known:
            found[i] = known[key]
    return found


def to_schema(header: list[str], rows: list[list[str]], schema: dict,
              municipalities: dict[str, str]) -> tuple[list[str], list[list[str]]]:
    """Return header and rows with the schema names and codes; row order is unchanged."""
    questions = {q["id"]: q for q in schema["questions"] if q["type"] != "id"}
    by_text = {_squash(question_text(q)): qid for qid, q in questions.items()}
    titles = {s["title_it"] for s in schema["sections"]} | {"Comune"}
    status = header.index(STATUS_COLUMN) if STATUS_COLUMN in header else None
    answers = _answer_columns(header, questions, titles)
    names: list[str | None] = []
    for i, name in enumerate(header):
        if i in answers:
            names.append(None)
            continue
        prefix, _, last = name.rpartition("/")
        if name == ID_COLUMN:
            names.append("response_id")
        elif name in SERVICE_COLUMNS or _is_notice(name, titles):
            names.append(None)
        elif TEST_NOTE_NAME in (name, last) or _squash(name) == TEST_NOTE:
            names.append(None)
        elif last in questions and (not prefix or prefix.startswith(GROUP_PREFIX)):
            names.append(last)
        else:
            title, _, text = name.partition("/")
            names.append(by_text.get(_squash(text if title in titles else name), name))
    codes = {qid: {_squash(label): code for code, label in _choices(q, municipalities)}
             for qid, q in questions.items()}
    kept = [i for i, name in enumerate(names) if name is not None]
    split: dict[str, dict[str, int]] = {}
    for i, (qid, code) in answers.items():
        split.setdefault(qid, {})[code] = i

    def value(i: int, cells: list[str]) -> str:
        columns = split.get(names[i])
        if columns:  # the 0/1 columns are unambiguous, the texts joined by spaces are not
            marks = {code: cells[at].strip() for code, at in columns.items()}
            valid = set(marks.values()) <= {"0", "1", ""}
            return " ".join(code if valid else mark for code, mark in marks.items() if mark == "1" or not valid)
        return codes.get(names[i], {}).get(_squash(cells[i]), cells[i])

    def convert(cells: list[str]) -> list[str]:
        if len(cells) != len(header):
            # Reported by the check as a row with the wrong number of cells: keep it wrong
            # also when a cut row happens to be as long as the kept columns.
            return [*cells, ""] if len(cells) == len(kept) else cells
        if status is not None and cells[status].strip().lower() in EXCLUDED_STATUS:
            return [""] * len(kept)  # blank row: skipped by the check, row numbers unchanged
        return [value(i, cells) for i in kept]

    return [names[i] for i in kept], [convert(cells) for cells in rows]


def read_notice(path: Path) -> str:
    """Privacy notice written by the data controller, as plain text."""
    if path.suffix.lower() not in (".txt", ".md"):
        raise ValueError("L'informativa va salvata come file di testo .txt o .md")
    if not path.is_file():
        raise ValueError(f"File dell'informativa non trovato: {path.name}")
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except UnicodeDecodeError:
        raise ValueError("L'informativa non è in UTF-8: salvarla di nuovo come testo UTF-8") from None
    if not text:
        raise ValueError("Il file dell'informativa è vuoto")
    if len(text) > MAX_NOTICE:
        raise ValueError(f"Informativa troppo lunga per il modulo: al massimo {MAX_NOTICE} caratteri")
    return text


def write_form(folder: Path, schema: dict, municipalities: dict[str, str], *, test: bool = False,
               notice: str | None = None) -> Path:
    """Write the XLSForm to import in KoboToolbox; an existing file is never overwritten.

    Notice and consent come first. Only the test form can be written without the notice.
    """
    from openpyxl import Workbook

    if not notice and not test:
        raise ValueError("per il modulo vero serve l'informativa del titolare del trattamento: "
                         "aggiungere --informativa FILE, oppure --prova per una prova")
    path = folder / (f"PROVA_{FORM_NAME}" if test else FORM_NAME)
    if path.exists():
        raise FileExistsError(f"{path.name} esiste già in {folder}: spostarlo o rinominarlo, poi ripetere")
    titles = {s["id"]: s["title_it"] for s in schema["sections"]}
    book = Workbook()
    survey = book.active
    survey.title = "survey"
    choices, settings = book.create_sheet("choices"), book.create_sheet("settings")
    survey.append(["type", "name", "label", "required", "appearance", "constraint", "constraint_message"])
    choices.append(["list_name", "name", "label"])
    if test:
        survey.append(["note", TEST_NOTE_NAME, TEST_NOTE, None, None])
    current = None
    for question in sorted(schema["questions"], key=lambda q: q["id"] != "consent"):  # consent first
        if question["type"] == "id":
            continue  # KoboToolbox gives every submission a random _uuid
        municipality = question["type"] == "municipality"
        section = "comune" if municipality else question["section"]
        if section != current:
            if current:
                survey.append(["end_group", None, None, None, None])
            survey.append(["begin_group", GROUP_PREFIX + section,
                           "Comune" if municipality else titles[section], None, None])
            current = section
        if question["id"] == "consent":
            survey.append(["note", NOTICE_NAME, notice_label(notice or NOTICE_PLACEHOLDER), None, None])
        list_name = f"l_{question['id']}"
        row = [question["id"], question_text(question), "yes" if question["required"] else "no",
               "minimal" if municipality else None]
        if question["type"] == "multiple_choice":
            none = next(v["label_it"] for v in question["values"] if v["value"] == NONE)
            survey.append([f"select_multiple {list_name}", *row,
                           f"not(selected(., '{NONE}') and count-selected(.) > 1)",
                           f"«{none}» non si può scegliere insieme ad altre risposte."])
        else:
            survey.append([f"select_one {list_name}", *row])
        for code, label in _choices(question, municipalities):
            choices.append([list_name, code, label])
            choices.cell(choices.max_row, 2).number_format = "@"  # leading zeros of ISTAT codes
    survey.append(["end_group", None, None, None, None])
    settings.append(["form_title", "form_id"])
    settings.append(["PROVA - Questionario famiglie EPAH", "epah_famiglie_prova"] if test
                    else ["Questionario famiglie EPAH", "epah_famiglie"])
    folder.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path
