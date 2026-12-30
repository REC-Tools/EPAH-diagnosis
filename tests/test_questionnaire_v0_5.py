"""Synthetic regressions for the questionnaire framework; no real responses."""
from __future__ import annotations

import csv
import json
import random
from datetime import datetime
from pathlib import Path

import pytest

from epah_diagnosis import local_data_folder_v0_5 as folder
from epah_diagnosis import workflow_cli as cli
from epah_diagnosis.questionnaire import aggregate as agg
from epah_diagnosis.questionnaire import check as chk
from epah_diagnosis.questionnaire.cli import main as qmain
from epah_diagnosis.questionnaire.disclosure import suppress
from epah_diagnosis.questionnaire.schema import columns, load_municipalities, load_places, load_schema

SCHEMA = load_schema()
CODES = sorted(load_places(SCHEMA))


def fake_row(i: int, code: str, rng: random.Random) -> dict:
    row = {"response_id": f"r-{i:04d}", "municipality_istat": code, "consent": "yes"}
    for q in SCHEMA["questions"]:
        if q["id"] not in row:
            row[q["id"]] = rng.choice([v["value"] for v in q["values"]])
    return row


def write_csv(path: Path, rows: list[dict], header: list[str] | None = None, delimiter=",") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = header or columns(SCHEMA)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, delimiter=delimiter, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture
def data(tmp_path):
    target = tmp_path / "dati"
    folder.init(target)
    return target


@pytest.fixture
def export(data):
    """12 responses in the first municipality, 3 in the second."""
    rng = random.Random(7)
    rows = [fake_row(i, CODES[0], rng) for i in range(12)] + \
           [fake_row(100 + i, CODES[1], rng) for i in range(3)]
    return write_csv(data / "riservato" / "questionario" / "export.csv", rows), rows


def test_schema_has_required_sections_and_no_free_text():
    assert SCHEMA["schema_version"] == "0.4"
    assert {s["id"] for s in SCHEMA["sections"]} >= {
        "abitazione", "comfort_termico", "morosita", "spesa_energetica", "famiglia", "reddito", "consenso"}
    for q in SCHEMA["questions"]:
        assert {"id", "text_it", "type", "required", "sensitive"} <= set(q)
        assert q["type"] in {"id", "municipality", "single_choice", "multiple_choice"}  # no free text
        assert not chk.forbidden_header(q["id"])
    assert next(q for q in SCHEMA["questions"] if q["id"] == "income_band")["required"] is False


def test_modello_writes_template_and_codebook_without_overwriting(data, capsys):
    assert qmain(["modello", "--dir", str(data)]) == 0
    target = data / "riservato" / "questionario"
    header = (target / "modello_questionario_v0_4.csv").read_text(encoding="utf-8").strip().split(",")
    assert header == columns(SCHEMA)
    book = (target / "codebook_questionario_v0_4.md").read_text(encoding="utf-8")
    assert "can_keep_warm" in book and "001007" in book and "sotto_100" in book and "Sì" in book
    with pytest.raises(SystemExit) as error:
        qmain(["modello", "--dir", str(data)])
    assert error.value.code == 2 and "non sovrascritti" in capsys.readouterr().err


def test_controlla_accepts_valid_export_and_semicolon_delimiter(export, data, capsys):
    path, rows = export
    assert qmain(["controlla", str(path), "--dir", str(data)]) == 0
    assert "OK:" in capsys.readouterr().out
    semi = write_csv(data / "riservato" / "questionario" / "semi.csv", rows, delimiter=";")
    assert chk.check_file(semi)["status"] == "OK"


def test_controlla_reports_problems_in_italian_without_cell_values(data, capsys):
    rng = random.Random(1)
    rows = [fake_row(i, CODES[0], rng) for i in range(4)]
    rows[0]["heating_system"] = "VALORE-SEGRETO"
    rows[1]["municipality_istat"] = "999999"
    rows[2]["consent"] = "no"
    rows[3]["response_id"] = rows[0]["response_id"]
    path = write_csv(data / "riservato" / "questionario" / "bad.csv", rows)
    code = qmain(["controlla", str(path), "--dir", str(data)])
    out = capsys.readouterr().out
    assert code == 2 and "BLOCKED" in out
    for text in ("valore non ammesso", "codice ISTAT", "consenso non dato", "duplicato"):
        assert text in out
    assert "VALORE-SEGRETO" not in out and "Traceback" not in out


@pytest.mark.parametrize("name", ["nome", "Cognome", "email", "E-mail", "telefono", "phone",
                                  "indirizzo", "via", "codice_fiscale", "CodiceFiscale", "cellulare",
                                  "fullName", "address"])
def test_forbidden_columns_are_blocked(data, name):
    rng = random.Random(2)
    rows = [{**fake_row(i, CODES[0], rng), name: "x"} for i in range(3)]
    path = write_csv(data / "riservato" / "questionario" / "p.csv", rows, columns(SCHEMA) + [name])
    result = chk.check_file(path)
    assert result["status"] == "BLOCKED" and any(name in m for m in result["blocked"])


def test_personal_looking_content_is_blocked_and_never_echoed(data):
    rng = random.Random(3)
    rows = [fake_row(i, CODES[0], rng) for i in range(2)]
    rows[0]["response_id"] = "mario.rossi@example.org"
    rows[1]["response_id"] = "3331234567"
    path = write_csv(data / "riservato" / "questionario" / "p.csv", rows)
    result = chk.check_file(path)
    text = chk.format_report(result, path.name)
    assert result["status"] == "BLOCKED" and result["blocked"]
    assert "mario.rossi" not in text and "3331234567" not in text


def test_missing_required_and_leading_zero_loss(data):
    rng = random.Random(4)
    rows = [fake_row(i, CODES[0], rng) for i in range(2)]
    rows[0]["municipality_istat"] = CODES[0].lstrip("0")
    rows[1]["surface_band"] = ""
    rows[1]["income_band"] = ""  # optional: allowed
    result = chk.check_file(write_csv(data / "riservato" / "questionario" / "e.csv", rows))
    joined = " | ".join(result["errors"])
    assert "zeri iniziali" in joined and "valore mancante · colonna 'surface_band'" in joined
    assert "income_band" not in joined
    unknown = write_csv(data / "riservato" / "questionario" / "u.csv", rows,
                        columns(SCHEMA)[:-1] + ["extra"])
    assert any("non prevista" in e for e in chk.check_file(unknown)["errors"])
    assert any("mancante" in e for e in chk.check_file(unknown)["errors"])


@pytest.mark.parametrize("content,message", [(b"", "vuoto"), (b"\xff\xfe\x00bad", "UTF-8")])
def test_unreadable_files_give_clear_messages(data, content, message):
    path = data / "riservato" / "questionario" / "x.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    result = chk.check_file(path)
    assert result["status"] == "BLOCKED" and message in result["errors"][0]


def test_file_outside_riservato_is_refused(export, data, tmp_path, capsys):
    path, _ = export
    outside = tmp_path / "fuori.csv"
    outside.write_bytes(path.read_bytes())
    with pytest.raises(SystemExit) as error:
        qmain(["controlla", str(outside), "--dir", str(data)])
    assert error.value.code == 2 and "riservato" in capsys.readouterr().err


def test_suppression_rules():
    assert suppress((12, 3, 2)) == (12, "n.d.", "n.d.")
    # the hidden cells add up to 3: a small group must not be revealed
    assert suppress((12, 3, 0)) == ("n.d.", "n.d.", "n.d.")
    assert suppress((9, 3)) == ("n.d.", "n.d.")  # 9 would reveal 3 via the total
    assert suppress((6, 6)) == (6, 6)


def test_aggregate_writes_outside_riservato_with_manifest(export, data):
    path, rows = export
    done = agg.aggregate(path, data, now=datetime(2026, 12, 3, 10, 0, 0))
    out = done["folder"]
    assert out == data / "questionario-aggregato" / "20261203-100000"
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "0.4" and manifest["n_responses"] == 12
    import hashlib
    assert manifest["input_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["suppression_rule"]["cell_min"] == 5
    assert manifest["suppression_rule"]["municipality_min"] == 10
    assert manifest["nature"] == "descriptive_counts_not_prevalence_estimates"
    assert manifest["publication_allowed"] is False
    sample = list(csv.DictReader((out / "campione_per_comune.csv").open(encoding="utf-8")))
    states = {r["istat_code"]: r for r in sample}
    assert states[CODES[0]]["stato"] == "ok" and states[CODES[0]]["n_risposte"] == "12"
    assert states[CODES[1]]["stato"] == "campione insufficiente"
    counts = list(csv.DictReader((out / "conteggi_per_comune.csv").open(encoding="utf-8")))
    assert {r["istat_code"] for r in counts} == {CODES[0]}  # insufficient sample: no counts
    assert all(r["conteggio"] == "n.d." or int(r["conteggio"]) >= 5 for r in counts)
    assert all("prevalenza" in r["nota"] for r in counts)
    # no row-level data: no response id anywhere in the aggregate folder
    assert not any("r-0001" in p.read_text(encoding="utf-8") for p in out.iterdir())
    assert not out.resolve().is_relative_to((data / "riservato").resolve())
    with pytest.raises(ValueError, match="già stato fatto"):
        agg.aggregate(path, data)


def test_aggregate_refuses_invalid_export_and_writes_nothing(data, capsys):
    rng = random.Random(5)
    rows = [fake_row(i, CODES[0], rng) for i in range(10)]
    rows[0]["consent"] = "no"
    path = write_csv(data / "riservato" / "questionario" / "bad.csv", rows)
    with pytest.raises(SystemExit) as error:
        qmain(["aggrega", str(path), "--dir", str(data)])
    assert error.value.code == 2 and "controlla" in capsys.readouterr().err
    assert not (data / "questionario-aggregato").exists()


def test_cli_aggrega_end_to_end(export, data, capsys):
    path, _ = export
    assert qmain(["aggrega", str(path), "--dir", str(data)]) == 0
    out = capsys.readouterr().out
    assert "NON STIME DI PREVALENZA" in out and "Traceback" not in out
    assert len(list((data / "questionario-aggregato").iterdir())) == 1


def test_inventory_never_lists_reserved_contents(export, data):
    (data / "riservato" / "cognome_mario_rossi.csv").write_text("x", encoding="utf-8")
    agg.aggregate(export[0], data)
    report = folder.inventory(data)
    blob = json.dumps(report, ensure_ascii=False) + folder.format_inventory(report)
    assert report["reserved_files"] == 2
    assert "cognome_mario_rossi" not in blob and "export.csv" not in blob
    assert "questionario-aggregato" not in report["unrecognised_entries"]


def test_questionario_is_a_daily_help_command_and_dispatches(monkeypatch, capsys):
    assert "questionario" in cli._DAILY
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "epah questionario controlla" in capsys.readouterr().out
    calls = []
    import epah_diagnosis.questionnaire.cli as qcli
    monkeypatch.setattr(qcli, "main", lambda argv: calls.append(argv) or 0)
    assert cli.main(["questionario", "modello", "--dir", "x"]) == 0
    assert calls == [["modello", "--dir", "x"]]


@pytest.mark.parametrize("stamp_header", ["Informazioni cronologiche", "Timestamp"])
def test_google_forms_timestamp_column_is_known_and_ignored(data, export, stamp_header):
    path, rows = export
    header = [stamp_header] + columns(SCHEMA)
    # 10:15:00 would look like a phone number to the personal-data scan if it were scanned
    stamped = [{**r, stamp_header: "03/12/2026 10:15:00"} for r in rows]
    file = write_csv(data / "riservato" / "questionario" / "gforms.csv", stamped, header=header)
    result = chk.check_file(file)
    assert result["status"] == "OK", result
    assert all(stamp_header not in record for record in result["records"])
    done = agg.aggregate(file, data, now=datetime(2026, 12, 3, 11, 0, 0))
    blob = "".join(p.read_text(encoding="utf-8") for p in done["folder"].iterdir())
    assert "03/12/2026" not in blob and "10:15" not in blob and stamp_header not in blob


def test_other_unexpected_column_still_blocks_with_timestamp_present(data):
    rng = random.Random(6)
    rows = [{**fake_row(i, CODES[0], rng), "Informazioni cronologiche": "03/12/2026 10:15:00",
             "commento": "x"} for i in range(3)]
    header = ["Informazioni cronologiche"] + columns(SCHEMA) + ["commento"]
    result = chk.check_file(write_csv(data / "riservato" / "questionario" / "x.csv", rows, header=header))
    assert result["status"] == "BLOCKED"
    assert any("'commento'" in e and "non prevista" in e for e in result["errors"])
    assert not any("cronologiche" in e for e in result["errors"] + result["blocked"])


def test_timestamp_header_is_case_sensitive_and_does_not_excuse_personal_columns(data):
    rng = random.Random(8)
    rows = [{**fake_row(i, CODES[0], rng), "timestamp": "x", "email": "x"} for i in range(2)]
    header = ["timestamp"] + columns(SCHEMA) + ["email"]
    result = chk.check_file(write_csv(data / "riservato" / "questionario" / "c.csv", rows, header=header))
    assert result["status"] == "BLOCKED"
    assert any("'email'" in m for m in result["blocked"])
    assert any("'timestamp'" in e and "non prevista" in e for e in result["errors"])


@pytest.mark.parametrize("value,ok", [("stove_fireplace", True), ("stove_fireplace electric_heaters", True), ("none", True),
                                      ("none stove_fireplace", False), ("stove_fireplace stove_fireplace", False),
                                      ("stove_fireplace SEGRETO", False), ("", False)])
def test_multiple_choice_accepts_several_codes_but_none_only_alone(data, value, ok):
    row = {**fake_row(1, CODES[0], random.Random(1)), "heating_system_other": value}
    result = chk.check_file(write_csv(data / "riservato" / "questionario" / "m.csv", [row]))
    assert (result["status"] == "OK") is ok
    assert "SEGRETO" not in json.dumps(result["errors"])


def test_multiple_choice_counts_every_answer_of_a_family(data):
    rng = random.Random(2)
    rows = [{**fake_row(i, CODES[0], rng), "heating_system_other": "stove_fireplace electric_heaters" if i < 8 else "none"}
            for i in range(16)]
    done = agg.aggregate(write_csv(data / "riservato" / "questionario" / "m.csv", rows), data)
    with (done["folder"] / "conteggi_per_comune.csv").open(encoding="utf-8", newline="") as handle:
        shown = {r["valore"]: r["conteggio"] for r in csv.DictReader(handle) if r["domanda_id"] == "heating_system_other"}
    assert (shown["stove_fireplace"], shown["electric_heaters"], shown["none"]) == ("8", "8", "8")
    assert shown["heat_pump"] == "n.d."


def test_delicate_questions_can_be_declined():
    by_id = {q["id"]: [v["value"] for v in q["values"]] for q in SCHEMA["questions"] if q["type"] == "single_choice"}
    for qid in ("can_keep_warm", "can_keep_cool", "arrears_utility"):
        assert by_id[qid] == ["yes", "no", "prefer_not_say"]


def area_run(data, sizes):
    rng = random.Random(11)
    codes = [code for code, n in zip(CODES, sizes) for _ in range(n)]
    path = write_csv(data / "riservato" / "questionario" / "area.csv",
                     [fake_row(i, code, rng) for i, code in enumerate(codes)])
    assert qmain(["aggrega", str(path), "--dir", str(data)]) == 0
    folder_ = next((data / "questionario-aggregato").iterdir())
    def read(name):
        with (folder_ / name).open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    return folder_, read


def test_the_default_count_covers_the_whole_area_and_no_single_town(data):
    folder_, read = area_run(data, [4] * 22 + [12, 9])
    counts = read("conteggi_area.csv")
    assert {r["istat_code"] for r in counts} == {"area"} and not (folder_ / "conteggi_per_comune.csv").exists()
    consent_free = [r for r in counts if r["domanda_id"] == "has_65_plus"]
    assert sum(int(r["conteggio"]) for r in consent_free) == 4 * 22 + 21
    sample = {r["istat_code"]: r["n_risposte"] for r in read("campione_per_comune.csv")}
    assert sample["area"] == "109" and sample[CODES[22]] == "12" and sample[CODES[0]] == sample[CODES[23]] == "<10"
    page = (folder_ / "conteggi.html").read_text(encoding="utf-8")
    assert "Area dei 27 Comuni" in page and "Da dove arrivano le risposte" in page
    manifest = json.loads((folder_ / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["scope"], manifest["n_responses"]) == ("area", 109)


def test_a_small_area_has_no_counts(data):
    _, read = area_run(data, [3, 3, 3])
    assert read("conteggi_area.csv") == []
    assert {r["n_risposte"] for r in read("campione_per_comune.csv")} == {"<10"}


def test_the_only_town_below_the_threshold_cannot_be_found_by_subtraction(data):
    _, read = area_run(data, [12, 7] + [11] + [13] * 21)
    sample = {r["istat_code"]: r["n_risposte"] for r in read("campione_per_comune.csv")}
    assert (sample[CODES[1]], sample[CODES[2]], sample[CODES[0]]) == ("<10", "n.d.", "12")


def test_counts_by_town_and_of_the_area_are_never_both_made(data):
    area_run(data, [12, 12])
    with pytest.raises(SystemExit):
        qmain(["aggrega", "--per-comune", "--dir", str(data)])
    assert len(list((data / "questionario-aggregato").iterdir())) == 1


SMALL = {"001121": "Ingria", "001165": "Noasca", "001212": "Ribordone", "001288": "Valprato Soana"}


def test_the_towns_below_100_residents_are_one_answer():
    towns, places = load_municipalities(), load_places(SCHEMA)
    assert len(towns) == 27 and len(places) == 24
    assert set(towns) - set(places) == set(SMALL)
    assert places["sotto_100"] == "Comune sotto i 100 residenti (Ingria, Noasca, Ribordone, Valprato Soana)"
    assert {towns[code] for code in SMALL} == set(SMALL.values())


@pytest.mark.parametrize("code", sorted(SMALL))
def test_a_town_below_100_residents_is_refused_by_the_check(data, code):
    path = write_csv(data / "riservato" / "small.csv", [fake_row(1, code, random.Random(1))])
    result = chk.check_file(path)
    assert result["status"] == "BLOCKED" and "Comune" in result["errors"][0]
    assert not any(name in " ".join(result["errors"]) for name in (code, *SMALL.values()))


def test_a_group_with_an_unknown_town_is_refused():
    schema = json.loads(json.dumps(SCHEMA))
    next(q for q in schema["questions"] if q["type"] == "municipality")["groups"][0]["municipalities"].append("999999")
    with pytest.raises(ValueError, match="999999"):
        load_places(schema)
