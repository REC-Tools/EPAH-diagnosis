"""Synthetic regressions for questionnaire privacy and Windows/Excel robustness."""
from __future__ import annotations

import io
import random
import sys
from pathlib import Path

from epah_diagnosis.questionnaire import check as chk
from epah_diagnosis.questionnaire.cli import main as qmain
from epah_diagnosis.questionnaire.schema import columns
from test_questionnaire_v0_5 import CODES, SCHEMA, data, fake_row, write_csv  # noqa: F401


def test_phone_number_with_separators_is_not_an_identifier(data):  # noqa: F811
    rng = random.Random(11)
    rows = [fake_row(i, CODES[0], rng) for i in range(2)]
    rows[0]["response_id"] = "333-123-4567"
    rows[1]["response_id"] = "0125_123456"
    result = chk.check_file(write_csv(data / "riservato" / "p.csv", rows))
    assert result["status"] == "BLOCKED"
    assert any("righe 2, 3" in e and "identificativo" in e for e in result["errors"])


def test_headerless_file_does_not_echo_personal_values(data):  # noqa: F811
    path = data / "riservato" / "p.csv"
    path.write_text("mario.rossi@example.org;3331234567;RSSMRA80A01H501U\nx;y;z\n", encoding="utf-8")
    result = chk.check_file(path)
    text = chk.format_report(result, path.name) + str(result["errors"] + result["blocked"])
    assert result["status"] == "BLOCKED"
    for secret in ("mario.rossi", "3331234567", "RSSMRA80A01H501U"):
        assert secret not in text


def test_row_numbers_match_the_spreadsheet_when_there_are_blank_rows(data):  # noqa: F811
    rng = random.Random(12)
    rows = [fake_row(i, CODES[0], rng) for i in range(2)]
    rows[1]["heating_system"] = "x"
    path = write_csv(data / "riservato" / "b.csv", rows, delimiter=";")
    lines = path.read_bytes().split(b"\r\n")
    blank = b";" * (len(columns(SCHEMA)) - 1)
    path.write_bytes(b"\r\n".join([lines[0], lines[1], blank, lines[2], blank, b""]))
    result = chk.check_file(path)
    assert result["n_rows"] == 2
    assert any(e.endswith("righe 4") for e in result["errors"]), result["errors"]


def test_report_survives_a_cp1252_windows_output(data, monkeypatch):  # noqa: F811
    rng = random.Random(13)
    header = columns(SCHEMA) + ["Persone ≥65 anni"]
    path = write_csv(data / "riservato" / "w.csv", [fake_row(1, CODES[0], rng)], header)
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stream)
    assert qmain(["controlla", str(path), "--dir", str(data)]) == 2
    stream.flush()
    assert "non prevista" in raw.getvalue().decode("cp1252")


def test_file_locked_by_excel_gives_italian_message(data, monkeypatch, capsys):  # noqa: F811
    path = write_csv(data / "riservato" / "l.csv", [])

    def locked(self):
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "read_bytes", locked)
    assert qmain(["controlla", str(path), "--dir", str(data)]) == 2
    out = capsys.readouterr().out
    assert "chiuderlo in Excel" in out and "Permission denied" not in out
