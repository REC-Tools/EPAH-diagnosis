"""Hidden cells and single count; every answer here is synthetic."""
from __future__ import annotations

import random
from collections import defaultdict
from itertools import product

import pytest

from epah_diagnosis.questionnaire import aggregate as agg
from epah_diagnosis.questionnaire import disclosure as dis
from epah_diagnosis.questionnaire.cli import main as qmain
from test_questionnaire_kobo_v0_6 import export as kobo_export
from test_questionnaire_v0_5 import CODES, data, fake_row, write_csv  # noqa: F401


def tables(size: int, total: int):
    for head in product(range(total + 1), repeat=size - 1):
        if sum(head) <= total:
            yield (*head, total - sum(head))


def lone_small_cells(groups: dict) -> list:
    """Published outcomes for which some cell can only have one value, below five."""
    return [key for key, members in groups.items()
            if any(len(values) == 1 and min(values) < dis.CELL_MIN for values in map(set, zip(*members)))]


@pytest.mark.parametrize("size", [2, 3, 4])
def test_no_small_cell_is_recoverable_from_one_table(size):
    for total in range(10, 23):
        groups = defaultdict(list)
        for counts in tables(size, total):
            shown = dis.suppress(counts)
            assert all(s == c >= dis.CELL_MIN or s == dis.HIDDEN for s, c in zip(shown, counts))
            hidden = [c for s, c in zip(shown, counts) if s == dis.HIDDEN]
            assert not hidden or (min(hidden) < dis.CELL_MIN <= sum(hidden))
            groups[shown].append(counts)
        assert lone_small_cells(groups) == [], total


def test_table_that_gave_away_a_single_answer_no_longer_does():
    assert dis.suppress((1, 6, 5)) == dis.suppress((2, 6, 4)) == ("n.d.", 6, "n.d.")
    assert dis.suppress((12, 3, 2)) == (12, "n.d.", "n.d.")
    assert dis.suppress((6, 6)) == (6, 6)


def test_large_tables_with_nine_values_are_fast_and_protected():
    rng = random.Random(3)
    for total in (12, 40, 120, 400):
        for _ in range(60):
            weights = [rng.random() ** 4 for _ in range(9)]
            answers = rng.choices(range(9), weights, k=total)
            counts = tuple(answers.count(i) for i in range(9))
            shown = dis.suppress(counts)
            assert all(s == dis.HIDDEN for s, c in zip(shown, counts) if c < dis.CELL_MIN)


def real_export(data, n):  # noqa: F811
    rng = random.Random(5)
    return write_csv(data / "riservato" / "questionario" / f"export-{n}.csv",
                     [fake_row(i, CODES[0], rng) for i in range(n)])


def test_a_second_count_is_refused_and_leaves_the_first_untouched(data, capsys):  # noqa: F811
    assert qmain(["aggrega", str(real_export(data, 40)), "--dir", str(data)]) == 0
    base = data / "questionario-aggregato"
    before = {p: p.read_bytes() for p in base.rglob("*") if p.is_file()}
    with pytest.raises(SystemExit) as stop:
        qmain(["aggrega", str(real_export(data, 41)), "--dir", str(data)])
    assert stop.value.code == 2 and "già stato fatto" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in base.rglob("*") if p.is_file()} == before


def test_counts_of_a_test_form_can_be_repeated_and_do_not_use_up_the_real_one(data):  # noqa: F811
    trial = kobo_export(data / "riservato" / "questionario" / "prova.csv", labels=True)
    for _ in range(2):
        assert agg.aggregate(trial, data)["folder"].name.startswith("PROVA-")
    assert not agg.aggregate(real_export(data, 12), data)["folder"].name.startswith("PROVA-")
    agg.aggregate(trial, data)


def test_number_of_responses_below_the_threshold_is_never_written(data):  # noqa: F811
    rng = random.Random(6)
    rows = [fake_row(i, CODES[0], rng) for i in range(12)] + [fake_row(50 + i, CODES[1], rng) for i in range(7)]
    done = agg.aggregate(write_csv(data / "riservato" / "e.csv", rows), data)
    sample = (done["folder"] / "campione_per_comune.csv").read_text(encoding="utf-8").splitlines()
    assert sum(",<10,campione insufficiente" in line for line in sample) == 26
    assert done["manifest"]["n_responses"] == 12 and done["received"] == 19
