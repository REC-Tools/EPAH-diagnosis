"""KoboToolbox: build the form (XLSForm) from the schema and read its CSV export.

The export carries either the codes ("Question & choice names" / "XML values and
headers") or the Italian texts ("Question & choice labels", the default). Both are
turned into the schema columns; ``check_rows`` then validates them as usual.
Anything not recognised is passed through unchanged, so that the check reports it.
"""
from __future__ import annotations

from pathlib import Path

FORM_NAME = "modulo_kobotoolbox_v0_1.xlsx"
MUNICIPALITY_TEXT = "In quale Comune vive la famiglia?"
TEST_NOTE = "PROVA: inserire solo risposte inventate."
TEST_NOTE_NAME = "avviso_prova"
GROUP_PREFIX = "sez_"
ID_COLUMN = "_uuid"
# Columns added by KoboToolbox: dropped here, never kept in records nor echoed.
# Columns that hold personal data when the form collects them (username, phonenumber,
# deviceid, ...) are left out on purpose: the check must keep reporting them.
SERVICE_COLUMNS = frozenset({
    "_id", "_uuid", "_submission_time", "_validation_status", "_notes", "_status", "_submitted_by",
    "__version__", "_tags", "_index", "meta/rootUuid", "meta/instanceID", "meta/deprecatedID",
    "formhub/uuid", "start", "end", "today",
})


def is_kobo(header: list[str]) -> bool:
    return ID_COLUMN in header and "_submission_time" in header


def question_text(question: dict) -> str:
    """Text shown in the form: the municipality is chosen by name, not typed as a code."""
    return MUNICIPALITY_TEXT if question["type"] == "municipality" else question["text_it"]


def _choices(question: dict, municipalities: dict[str, str]) -> list[tuple[str, str]]:
    if question["type"] == "municipality":
        return list(municipalities.items())
    return [(v["value"], v["label_it"]) for v in question["values"]]


def _squash(text: str) -> str:
    return " ".join(text.split())


def to_schema(header: list[str], rows: list[list[str]], schema: dict,
              municipalities: dict[str, str]) -> tuple[list[str], list[list[str]]]:
    """Return header and rows with the schema names and codes; row order is unchanged."""
    questions = {q["id"]: q for q in schema["questions"] if q["type"] != "id"}
    by_text = {_squash(question_text(q)): qid for qid, q in questions.items()}
    names: list[str | None] = []
    for name in header:
        prefix, _, last = name.rpartition("/")
        if name == ID_COLUMN:
            names.append("response_id")
        elif name in SERVICE_COLUMNS or TEST_NOTE_NAME in (name, last) or _squash(name) == TEST_NOTE:
            names.append(None)
        elif last in questions and (not prefix or prefix.startswith(GROUP_PREFIX)):
            names.append(last)
        else:
            names.append(by_text.get(_squash(name), name))
    codes = {qid: {_squash(label): code for code, label in _choices(q, municipalities)}
             for qid, q in questions.items()}
    kept = [i for i, name in enumerate(names) if name is not None]

    def convert(cells: list[str]) -> list[str]:
        if len(cells) != len(header):
            return cells  # reported by the check as a row with the wrong number of cells
        return [codes.get(names[i], {}).get(_squash(cells[i]), cells[i]) for i in kept]

    return [names[i] for i in kept], [convert(cells) for cells in rows]


def write_form(folder: Path, schema: dict, municipalities: dict[str, str], *, test: bool = False) -> Path:
    """Write the XLSForm to import in KoboToolbox; an existing file is never overwritten."""
    from openpyxl import Workbook

    path = folder / (f"PROVA_{FORM_NAME}" if test else FORM_NAME)
    if path.exists():
        raise FileExistsError(f"{path.name} esiste già in {folder}: spostarlo o rinominarlo, poi ripetere")
    titles = {s["id"]: s["title_it"] for s in schema["sections"]}
    book = Workbook()
    survey = book.active
    survey.title = "survey"
    choices, settings = book.create_sheet("choices"), book.create_sheet("settings")
    survey.append(["type", "name", "label", "required", "appearance"])
    choices.append(["list_name", "name", "label"])
    if test:
        survey.append(["note", TEST_NOTE_NAME, TEST_NOTE, None, None])
    current = None
    for question in schema["questions"]:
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
        list_name = f"l_{question['id']}"
        survey.append([f"select_one {list_name}", question["id"], question_text(question),
                       "yes" if question["required"] else "no", "minimal" if municipality else None])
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
