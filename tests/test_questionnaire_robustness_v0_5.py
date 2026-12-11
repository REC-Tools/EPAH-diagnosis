"""Synthetic regressions for questionnaire privacy and Windows/Excel robustness."""
from __future__ import annotations

import io
import random
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path

import pytest

from epah_diagnosis.questionnaire import aggregate as agg
from epah_diagnosis.questionnaire import check as chk
from epah_diagnosis.questionnaire.cli import main as qmain
from epah_diagnosis.questionnaire.schema import columns
from test_questionnaire_v0_5 import CODES, SCHEMA, data, fake_row, write_csv  # noqa: F401


@pytest.mark.parametrize("counts,primary", [
    ({"a": 12, "b": 4, "c": 4}, "b"),          # total minus visible = 8, so both are 4
    ({"a": 20, "b": 0, "c": 0}, "b"),          # total minus visible = 0, so both are 0
    ({"a": 5, "b": 5, "c": 2}, "c"),           # n.d. is >=5 and <= visible 5, so c = 2
])
def test_suppressed_cell_cannot_be_recovered_from_total(counts, primary):
    shown = agg.suppress(counts)
    visible = {k: v for k, v in shown.items() if isinstance(v, int)}
    possible = set()
    for values in product(range(sum(counts.values()) + 1), repeat=len(counts)):
        other = dict(zip(counts, values))
        if sum(values) == sum(counts.values()) and agg.suppress(other) == shown:
            possible.add(other[primary])
    assert len(possible) > 1, (shown, visible)


@pytest.mark.parametrize("size", [2, 3, 4])
def test_no_exact_recovery_by_arithmetic_for_any_small_distribution(size):
    """Reader knows the total, the visible cells, "<5" is 0..4 and "n.d." was a visible cell."""
    keys = "abcd"[:size]
    for total in range(10, 23):
        for head in product(range(total + 1), repeat=size - 1):
            if sum(head) > total:
                continue
            shown = agg.suppress(dict(zip(keys, (*head, total - sum(head)))))
            labels = list(shown.values())
            small = labels.count(agg.SUPPRESSED)
            if not small:
                continue
            visible = [v for v in labels if isinstance(v, int)]
            large = labels.count(agg.SECONDARY)
            rest = total - sum(visible)
            ceiling = min(visible, default=total)
            if not large:  # the "<5" cells together are never a small group
                assert rest >= agg.CELL_MIN, shown
            possible = {x for x in range(agg.CELL_MIN)
                        if large * agg.CELL_MIN <= rest - x and
                        rest - x <= (small - 1) * (agg.CELL_MIN - 1) + large * ceiling}
            assert len(possible) > 1, (total, shown)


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
