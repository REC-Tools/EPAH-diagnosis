"""KoboToolbox form and export; every answer here is synthetic."""
from __future__ import annotations

import csv
import json

import pytest
from openpyxl import load_workbook

from epah_diagnosis import local_data_folder_v0_5 as folder
from epah_diagnosis.questionnaire import kobo
from epah_diagnosis.questionnaire.check import check_file
from epah_diagnosis.questionnaire.cli import main as qmain
from epah_diagnosis.questionnaire.schema import columns, load_municipalities, load_schema

SCHEMA = load_schema()
TOWNS = load_municipalities()
QUESTIONS = [q for q in SCHEMA["questions"] if q["type"] != "id"]
# Service columns and order of a real export (EU server, December 2026).
SERVICE = ["_id", "_uuid", "_submission_time", "_validation_status", "_status", "_submitted_by",
           "__version__", "meta/rootUuid", "_index"]


def answers(i: int) -> dict[str, str]:
    """Codes for response i; together the responses use every code of every question."""
    row = {q["id"]: (sorted(TOWNS)[i % 27] if q["type"] == "municipality"
                     else q["values"][i % len(q["values"])]["value"]) for q in QUESTIONS}
    if i % 3 == 1:
        row["income_band"] = ""
    return row


def service(i: int) -> list[str]:
    uuid = f"abcdef00-0000-4000-8000-{i:012d}"
    return [str(846862709 + i), uuid, "2026-12-22T10:54:03", "", "submitted_via_web", "", "vTest",
            f"uuid:{uuid}", str(i + 1)]


def label(question: dict, code: str) -> str:
    if not code:
        return ""
    return TOWNS[code] if question["type"] == "municipality" else next(
        v["label_it"] for v in question["values"] if v["value"] == code)


def export(path, *, labels: bool, n: int = 27, groups: bool = False, extra: dict | None = None):
    extra = extra or {}
    def name(q):
        if labels:
            return kobo.question_text(q)
        group = "comune" if q["type"] == "municipality" else q["section"]
        return f"{kobo.GROUP_PREFIX}{group}/{q['id']}" if groups else q["id"]
    note = kobo.TEST_NOTE if labels else kobo.TEST_NOTE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow([note, *map(name, QUESTIONS), *SERVICE, *extra])
        for i in range(n):
            row = answers(i)
            writer.writerow(["", *(label(q, row[q["id"]]) if labels else row[q["id"]] for q in QUESTIONS),
                             *service(i), *extra.values()])
    return path


@pytest.fixture
def data(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    return target


@pytest.mark.parametrize("options", [{"labels": True}, {"labels": False}, {"labels": False, "groups": True}])
def test_export_with_texts_or_codes_gives_the_schema_records(tmp_path, options):
    result = check_file(export(tmp_path / "kobo.csv", **options))
    assert (result["status"], result["errors"], result["blocked"]) == ("OK", [], [])
    assert result["source"] == "kobotoolbox" and result["n_rows"] == 27
    for i, record in enumerate(result["records"]):
        assert set(record) == set(columns(SCHEMA))  # no service column is kept
        assert record == {"response_id": service(i)[1], **answers(i)}


def test_unknown_text_and_missing_consent_are_reported_without_echoing_them(tmp_path):
    path = export(tmp_path / "kobo.csv", labels=True, n=2)
    text = path.read_text(encoding="utf-8")
    text = text.replace("Casa indipendente / monofamiliare", "Baita segreta", 1).replace("Sì, acconsento", "", 1)
    path.write_text(text, encoding="utf-8")
    result = check_file(path)
    assert result["status"] == "BLOCKED"
    messages = " ".join(result["errors"])
    assert "valore non ammesso" in messages and "consenso mancante" in messages
    assert "Baita" not in messages


@pytest.mark.parametrize("name", ["username", "phonenumber", "deviceid", "Come ti chiami?"])
def test_columns_outside_the_form_still_block(tmp_path, name):
    result = check_file(export(tmp_path / "kobo.csv", labels=True, n=1, extra={name: "x"}))
    assert result["status"] == "BLOCKED"


def test_account_name_of_the_sender_is_never_kept_or_shown(tmp_path):
    path = export(tmp_path / "kobo.csv", labels=True, n=1)
    path.write_text(path.read_text(encoding="utf-8").replace('"submitted_via_web";""',
                                                             '"submitted_via_web";"account_di_prova"'), encoding="utf-8")
    result = check_file(path)
    assert result["status"] == "OK" and "account_di_prova" not in json.dumps(result)


def test_other_exports_are_not_treated_as_kobo():
    assert not kobo.is_kobo(columns(SCHEMA)) and not kobo.is_kobo(["_uuid", *columns(SCHEMA)])


def test_check_and_aggregate_from_the_command_line(data, capsys):
    path = export(data / "riservato" / "questionario" / "kobo.csv", labels=True)
    assert qmain(["controlla", str(path), "--dir", str(data)]) == 0
    assert "KoboToolbox" in capsys.readouterr().out
    assert qmain(["aggrega", str(path), "--dir", str(data)]) == 0
    manifest = next((data / "questionario-aggregato").glob("*/manifest.json"))
    assert json.loads(manifest.read_text(encoding="utf-8"))["input_format"] == "kobotoolbox"
    out = "".join(p.read_text(encoding="utf-8") for p in manifest.parent.iterdir())
    assert service(0)[1] not in out


def test_form_matches_the_schema_and_is_not_overwritten(data, capsys):
    args = ["modulo", "--prova", "--dir", str(data)]
    assert qmain(args) == 0
    path = data / "riservato" / "questionario" / f"PROVA_{kobo.FORM_NAME}"
    assert str(path) in capsys.readouterr().out
    book = load_workbook(path)
    survey = [r for r in book["survey"].iter_rows(min_row=2, values_only=True)]
    asked = [r for r in survey if r[0].startswith("select_one ")]
    assert [(r[1], r[2], r[3]) for r in asked] == [
        (q["id"], kobo.question_text(q), "yes" if q["required"] else "no") for q in QUESTIONS]
    assert sum(r[0] == "begin_group" for r in survey) == sum(r[0] == "end_group" for r in survey)
    assert survey[0][:3] == ("note", kobo.TEST_NOTE_NAME, kobo.TEST_NOTE)
    choices: dict[str, list] = {}
    for list_name, code, text in book["choices"].iter_rows(min_row=2, values_only=True):
        assert isinstance(code, str)
        choices.setdefault(list_name, []).append((code, text))
    for row, question in zip(asked, QUESTIONS):
        expected = (list(TOWNS.items()) if question["type"] == "municipality"
                    else [(v["value"], v["label_it"]) for v in question["values"]])
        assert choices[row[0].split()[1]] == expected
    with pytest.raises(SystemExit) as stop:
        qmain(args)
    assert stop.value.code == 2 and "esiste già" in capsys.readouterr().err


def test_final_form_has_no_test_note(data):
    path = kobo.write_form(data / "riservato" / "questionario", SCHEMA, TOWNS)
    book = load_workbook(path)
    assert "note" not in [r[0] for r in book["survey"].iter_rows(min_row=2, values_only=True)]
    assert "PROVA" not in str(book["settings"]["A2"].value)
