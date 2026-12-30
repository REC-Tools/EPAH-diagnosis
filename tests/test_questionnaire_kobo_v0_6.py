"""KoboToolbox form and export; every answer here is synthetic."""
from __future__ import annotations

import csv
import json

import pytest
from openpyxl import load_workbook

from epah_diagnosis import local_data_folder_v0_5 as folder
from epah_diagnosis.questionnaire import kobo
from epah_diagnosis.questionnaire.check import check_file, format_report
from epah_diagnosis.questionnaire.cli import main as qmain
from epah_diagnosis.questionnaire.schema import columns, load_places, load_schema

SCHEMA = load_schema()
TOWNS = load_places(load_schema())
QUESTIONS = [q for q in SCHEMA["questions"] if q["type"] != "id"]
# Service columns and order of a real export (EU server, December 2026).
SERVICE = ["_id", "_uuid", "_submission_time", "_validation_status", "_status", "_submitted_by",
           "__version__", "meta/rootUuid", "_index"]


def answers(i: int) -> dict[str, str]:
    """Codes for response i; together the responses use every code of every question."""
    row = {q["id"]: (sorted(TOWNS)[i % len(TOWNS)] if q["type"] == "municipality"
                     else q["values"][i % len(q["values"])]["value"]) for q in QUESTIONS}
    if i % 3 == 1:
        row["income_band"] = ""
    if i % 2:
        row["heating_system_other"] = "stove_fireplace electric_heaters"
    return row


def service(i: int) -> list[str]:
    uuid = f"abcdef00-0000-4000-8000-{i:012d}"
    return [str(846862709 + i), uuid, "2026-12-22T10:54:03", "", "submitted_via_web", "", "vTest",
            f"uuid:{uuid}", str(i + 1)]


def label(question: dict, code: str) -> str:
    if not code:
        return ""
    if question["type"] == "municipality":
        return TOWNS[code]
    return " ".join(v["label_it"] for v in question["values"] if v["value"] in code.split())


def export(path, *, labels: bool, n: int = 27, groups: bool = False, extra: dict | None = None,
           test: bool = True, status: dict[int, str] | None = None, notice_text: str | None = None,
           delimiter: str = ";", split: bool = True):
    """``split``: one more 0/1 column per answer of the multiple choices, as KoboToolbox does by default."""
    extra, status = extra or {}, status or {}
    titles = {s["id"]: s["title_it"] for s in SCHEMA["sections"]}
    def name(q):
        group = "comune" if q["type"] == "municipality" else q["section"]
        if labels:
            return (f"{titles.get(group, 'Comune')}/" if groups else "") + kobo.question_text(q)
        return f"{kobo.GROUP_PREFIX}{group}/{q['id']}" if groups else q["id"]
    def names(q):
        options = q["values"] if split and q["type"] == "multiple_choice" else []
        return [name(q), *(f"{name(q)}/{v['label_it' if labels else 'value']}" for v in options)]
    def cells(q, code):
        options = q["values"] if split and q["type"] == "multiple_choice" else []
        return [label(q, code) if labels else code, *(str(int(v["value"] in code.split())) for v in options)]
    note = kobo.TEST_NOTE if labels else kobo.TEST_NOTE_NAME
    notice = kobo.notice_label(notice_text or kobo.NOTICE_PLACEHOLDER) if labels else kobo.NOTICE_NAME
    if groups:
        notice = f"{titles['consenso'] if labels else kobo.GROUP_PREFIX + 'consenso'}/{notice}"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter, quoting=csv.QUOTE_ALL)
        writer.writerow([*([note] if test else []), notice, *(n for q in QUESTIONS for n in names(q)), *SERVICE, *extra])
        for i in range(n):
            row = answers(i)
            tail = service(i)
            tail[SERVICE.index("_validation_status")] = status.get(i, "")
            writer.writerow([*([""] if test else []), "", *(c for q in QUESTIONS for c in cells(q, row[q["id"]])),
                             *tail, *extra.values()])
    return path


@pytest.fixture
def data(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    return target


@pytest.mark.parametrize("options", [
    {"labels": True}, {"labels": False}, {"labels": True, "groups": True}, {"labels": False, "groups": True},
    {"labels": False, "split": False}])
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
    report = format_report(result, path.name)
    assert "1 risposte inviate con un account" in report and "account_di_prova" not in report


@pytest.mark.parametrize("value", ["Not approved", "On hold", "validation_status_not_approved",
                                   "validation_status_on_hold"])
def test_responses_not_approved_in_kobo_are_left_out_and_counted(tmp_path, value):
    result = check_file(export(tmp_path / "kobo.csv", labels=True, n=4, status={1: value, 2: "Approved"}))
    assert result["status"] == "OK" and (result["n_rows"], result["excluded_rows"]) == (3, 1)
    assert [r["response_id"] for r in result["records"]] == [service(i)[1] for i in (0, 2, 3)]
    assert "escluse" in format_report(result, "kobo.csv") and ": 1." in format_report(result, "kobo.csv")
    alone = check_file(export(tmp_path / "solo.csv", labels=True, n=1, status={0: value}))
    assert alone["status"] == "BLOCKED" and "nessuna risposta utilizzabile" in alone["errors"][0]


def test_row_cut_to_the_number_of_kept_columns_is_reported(tmp_path):
    path = export(tmp_path / "kobo.csv", labels=False, n=2, test=False)
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[1] = ";".join(lines[1].split(";")[:len(columns(SCHEMA))])
    path.write_text("\n".join(lines), encoding="utf-8")
    result = check_file(path)
    assert result["errors"] == ["numero di celle diverso dall'intestazione · righe 2"]


@pytest.mark.parametrize("missing", ["_uuid", "_submission_time"])
def test_partial_kobo_export_asks_for_all_the_columns(tmp_path, missing):
    path = export(tmp_path / "kobo.csv", labels=True, n=1)
    path.write_text(path.read_text(encoding="utf-8").replace(f'"{missing}"', '"altro"'), encoding="utf-8")
    result = check_file(path)
    assert result["status"] == "BLOCKED" and len(result["errors"]) == 1
    assert "export di KoboToolbox incompleto" in result["errors"][0]


def test_texts_identify_one_question_and_one_code():
    texts = [kobo.question_text(q) for q in QUESTIONS]
    assert len(set(texts)) == len(texts)
    for question in QUESTIONS:
        codes, labels = zip(*kobo._choices(question, TOWNS))
        assert len(set(labels)) == len(labels) and not set(codes) & set(labels)


def test_other_exports_are_not_treated_as_kobo():
    assert not kobo.is_kobo(columns(SCHEMA)) and not kobo.is_kobo(["_uuid", *columns(SCHEMA)])


def test_check_and_aggregate_from_the_command_line(data, capsys):
    path = export(data / "riservato" / "questionario" / "kobo.csv", labels=True)
    assert qmain(["controlla", str(path), "--dir", str(data)]) == 0
    assert "KoboToolbox" in capsys.readouterr().out
    assert qmain(["aggrega", str(path), "--dir", str(data)]) == 0
    manifest = next((data / "questionario-aggregato").glob("*/manifest.json"))
    content = json.loads(manifest.read_text(encoding="utf-8"))
    assert content["input_format"] == "kobotoolbox" and "excluded_not_approved" not in content
    assert content["test_data"] is True and manifest.parent.name.startswith("PROVA-")
    out = "".join(p.read_text(encoding="utf-8") for p in manifest.parent.iterdir())
    assert service(0)[1] not in out


def test_form_matches_the_schema_and_is_not_overwritten(data, capsys):
    args = ["modulo", "--prova", "--dir", str(data)]
    assert qmain(args) == 0
    path = data / "riservato" / "questionario" / f"PROVA_{kobo.FORM_NAME}"
    assert str(path) in capsys.readouterr().out
    book = load_workbook(path)
    survey = [r for r in book["survey"].iter_rows(min_row=2, values_only=True)]
    asked = [r for r in survey if r[0].startswith("select_")]
    in_form = sorted(QUESTIONS, key=lambda q: q["id"] != "consent")
    assert [q["id"] for q in in_form[:2]] == ["consent", "municipality_istat"]
    assert [(r[1], r[2], r[3]) for r in asked] == [
        (q["id"], kobo.question_text(q), "yes" if q["required"] else "no") for q in in_form]
    assert [r[1] for r in asked if r[0].startswith("select_multiple ")] == ["heating_system_other", "heating_fuel_other"]
    assert all(("'none'" in (r[5] or "")) is r[0].startswith("select_multiple ") for r in asked)
    assert sum(r[0] == "begin_group" for r in survey) == sum(r[0] == "end_group" for r in survey)
    assert survey[0][:3] == ("note", kobo.TEST_NOTE_NAME, kobo.TEST_NOTE)
    assert [r[1] for r in survey[1:4]] == ["sez_consenso", kobo.NOTICE_NAME, "consent"]
    assert survey[2][2] == f"**{kobo.NOTICE_LABEL}**\n\n{kobo.NOTICE_PLACEHOLDER}"
    choices: dict[str, list] = {}
    for list_name, code, text in book["choices"].iter_rows(min_row=2, values_only=True):
        assert isinstance(code, str)
        choices.setdefault(list_name, []).append((code, text))
    for row, question in zip(asked, in_form):
        expected = (list(TOWNS.items()) if question["type"] == "municipality"
                    else [(v["value"], v["label_it"]) for v in question["values"]])
        assert choices[row[0].split()[1]] == expected
    with pytest.raises(SystemExit) as stop:
        qmain(args)
    assert stop.value.code == 2 and "esiste già" in capsys.readouterr().err


def test_counts_of_the_real_form_are_not_marked_as_a_test(data):
    path = export(data / "riservato" / "questionario" / "kobo.csv", labels=True, test=False)
    assert qmain(["aggrega", str(path), "--dir", str(data)]) == 0
    manifest = next((data / "questionario-aggregato").glob("*/manifest.json"))
    assert json.loads(manifest.read_text(encoding="utf-8"))["test_data"] is False
    assert not manifest.parent.name.startswith("PROVA")


NOTICE = "Titolare: Ente di prova.\nContatto: privacy@example.org\n\nDiritti: accesso, rettifica."


def test_final_form_shows_the_notice_before_the_consent(data, tmp_path, capsys):
    notice = tmp_path / "informativa.txt"
    notice.write_text(NOTICE + "\n", encoding="utf-8-sig")
    assert qmain(["modulo", "--dir", str(data), "--informativa", str(notice)]) == 0
    assert "informativa" in capsys.readouterr().out
    book = load_workbook(data / "riservato" / "questionario" / kobo.FORM_NAME)
    survey = list(book["survey"].iter_rows(min_row=2, values_only=True))
    assert [r[1] for r in survey[:3]] == ["sez_consenso", kobo.NOTICE_NAME, "consent"]
    assert [r[2] for r in survey if r[0] == "note"] == [f"**{kobo.NOTICE_LABEL}**\n\n{NOTICE}"]
    assert "PROVA" not in str(book["settings"]["A2"].value)


def test_final_form_without_a_usable_notice_is_not_written(data, tmp_path, capsys):
    empty, wrong, latin = tmp_path / "vuota.txt", tmp_path / "informativa.docx", tmp_path / "ansi.txt"
    empty.write_text(" \n", encoding="utf-8")
    wrong.write_text(NOTICE, encoding="utf-8")
    latin.write_bytes("finalità".encode("latin-1"))
    for extra, message in (([], "serve l'informativa"), (["--informativa", str(empty)], "vuoto"),
                           (["--informativa", str(wrong)], ".txt o .md"),
                           (["--informativa", str(latin)], "UTF-8"),
                           (["--informativa", str(tmp_path / "manca.txt")], "non trovato")):
        with pytest.raises(SystemExit) as stop:
            qmain(["modulo", "--dir", str(data), *extra])
        assert stop.value.code == 2 and message in capsys.readouterr().err
    assert not (data / "riservato" / "questionario" / kobo.FORM_NAME).exists()


def test_invented_answers_without_the_note_can_be_counted_as_a_test(data, capsys):
    export(data / "riservato" / "questionario" / "kobo.csv", labels=True, test=False)
    assert qmain(["aggrega", "--prova", "--dir", str(data)]) == 0
    assert "PROVA: risposte inventate" in capsys.readouterr().out
    folder_name = next((data / "questionario-aggregato").iterdir())
    assert folder_name.name.startswith("PROVA-")
    assert json.loads((folder_name / "manifest.json").read_text(encoding="utf-8"))["test_data"] is True
    assert "PROVA: risposte inventate." in (folder_name / "conteggi.html").read_text(encoding="utf-8")
    assert qmain(["aggrega", "--dir", str(data)]) == 0  # the real count is still possible, once
    with pytest.raises(SystemExit):
        qmain(["aggrega", "--dir", str(data)])


def test_without_a_file_the_only_export_is_used_and_two_are_refused(data, capsys):
    reserved = data / "riservato" / "questionario"
    with pytest.raises(SystemExit):
        qmain(["controlla", "--dir", str(data)])
    assert "Nessun CSV" in capsys.readouterr().err
    assert qmain(["modello", "--dir", str(data)]) == 0  # the empty template is not an export
    export(reserved / "kobo.csv", labels=True)
    capsys.readouterr()
    assert qmain(["controlla", "--dir", str(data)]) == 0
    assert "kobo.csv" in capsys.readouterr().out
    export(reserved / "altro.csv", labels=True)
    with pytest.raises(SystemExit):
        qmain(["aggrega", "--dir", str(data)])
    assert "Più di un CSV" in capsys.readouterr().err
    assert not (data / "questionario-aggregato").exists()


@pytest.mark.parametrize("delimiter", [";", ","])
@pytest.mark.parametrize("groups", [False, True])
def test_export_with_a_long_notice_in_the_header_is_read(tmp_path, delimiter, groups):
    text = ("Titolare: Ente di prova, Via Esempio 1; tel. " + "0" * 10 + ".\n\n"
            "Dettagli: https://example.org/privacy/questionario.\nScrivere a privacy@example.org, \"ufficio privacy\".")
    result = check_file(export(tmp_path / "kobo.csv", labels=True, groups=groups, notice_text=text, delimiter=delimiter))
    assert (result["status"], result["errors"], result["blocked"]) == ("OK", [], [])
    assert result["n_rows"] == 27 and set(result["records"][0]) == set(columns(SCHEMA))
    assert "example.org" not in json.dumps(result)


def test_export_of_the_first_test_form_is_still_read(tmp_path):
    path = export(tmp_path / "kobo.csv", labels=True, n=2)
    label = kobo.notice_label(kobo.NOTICE_PLACEHOLDER)
    path.write_text(path.read_text(encoding="utf-8").replace(label, kobo.NOTICE_LABEL), encoding="utf-8")
    assert check_file(path)["status"] == "OK"


def test_addresses_in_the_notice_become_links_once():
    shown = kobo.notice_label("Vedi https://example.org/privacy. Oppure [il sito](https://example.org) "
                              "(https://example.org/a)")
    assert "[https://example.org/privacy](https://example.org/privacy). Oppure" in shown
    assert "[il sito](https://example.org) (" in shown and "[[" not in shown


def test_multiple_choice_with_a_damaged_answer_column_is_reported(tmp_path):
    path = export(tmp_path / "kobo.csv", labels=True, n=2)
    with path.open(encoding="utf-8", newline="") as handle:
        table = list(csv.reader(handle, delimiter=";"))
    column = next(i for i, h in enumerate(table[0]) if h.endswith("/Stufa o camino"))
    table[1][column] = "SEGRETO"
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, delimiter=";", quoting=csv.QUOTE_ALL).writerows(table)
    result = check_file(path)
    assert result["status"] == "BLOCKED" and "heating_system_other" in " ".join(result["errors"])
    assert "SEGRETO" not in " ".join(result["errors"])
