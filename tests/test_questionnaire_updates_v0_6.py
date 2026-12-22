"""Suppression and updates every five responses; every answer here is synthetic."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
from collections import defaultdict
from datetime import datetime
from itertools import product

import pytest

from epah_diagnosis.questionnaire import aggregate as agg
from epah_diagnosis.questionnaire import disclosure as dis
from epah_diagnosis.questionnaire.cli import main as qmain
from test_questionnaire_kobo_v0_6 import export as kobo_export
from test_questionnaire_v0_5 import CODES, SCHEMA, data, fake_row, write_csv  # noqa: F401

TOWN = CODES[0]


def tables(size: int, total: int):
    for head in product(range(total + 1), repeat=size - 1):
        if sum(head) <= total:
            yield (*head, total - sum(head))


def lone_small_cells(groups: dict) -> list:
    """Published outcomes for which some cell can only have one value, below five."""
    return [key for key, members in groups.items()
            if any(len(values) == 1 and min(values) < dis.CELL_MIN for values in map(set, zip(*members)))]


# --- one table -------------------------------------------------------------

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


# --- successive tables of the same municipality ----------------------------

@pytest.mark.parametrize("sensitive", [False, True])
@pytest.mark.parametrize("size,steps", [(2, (10, 5, 5, 6)), (3, (10, 5)), (3, (12, 6)), (3, (17, 5)), (4, (10, 5))])
def test_no_small_cell_is_recoverable_from_the_series(size, steps, sensitive):
    published = [(((steps[0], 0, counts),), (dis.suppress(counts),)) for counts in tables(size, steps[0])]
    for step in steps[1:]:
        extended = []
        for history, shown in published:
            for new in tables(size, step):
                if sensitive and max(new) == step:
                    continue
                counts = tuple(a + b for a, b in zip(history[-1][2], new))
                longer = (*history, (step, 0, counts))
                last = dis.publish(longer, shown, sensitive)
                if last:
                    extended.append((longer, (*shown, last)))
        assert len(extended) > 0.9 * len(published)
        groups = defaultdict(list)
        for history, shown in extended:
            groups[shown].append([v for _, _, counts in history for v in counts])
        assert lone_small_cells(groups) == []
        published = extended


@pytest.mark.parametrize("total,added,removed", [(16, 0, 5), (15, 5, 5)])
def test_no_small_cell_of_a_sensitive_question_is_recoverable_after_withdrawals(total, added, removed):
    """The reader also knows that unanimous added or withdrawn answers make the update wait."""
    def mixed(step):
        return [group for group in tables(3, step) if not dis.one_value(group)]
    groups, seen = defaultdict(list), set()
    for before in tables(3, total):
        first = dis.suppress(before)
        for new, gone in product(mixed(added), mixed(removed)):
            after = tuple(a + b - c for a, b, c in zip(before, new, gone))
            if any(c > a for a, c in zip(before, gone)) or (before, after) in seen:
                continue
            seen.add((before, after))
            last = dis.publish(((total, 0, before), (added, removed, after)), (first,), True)
            if last:
                groups[first, last].append(before + after)
    assert groups and lone_small_cells(groups) == []


def test_question_is_hidden_when_only_the_comparison_gives_a_count_away():
    before, after = (0, 5, 7), (0, 10, 7)
    first = dis.suppress(before)
    assert (first, dis.suppress(after)) == (("n.d.", "n.d.", 7), ("n.d.", 10, "n.d."))
    # five new answers cannot bring the second value to 10 unless it was 5: the first was 0
    assert dis.publish(((12, 0, before), (5, 0, after)), (first,), False) == ("n.d.",) * 3
    assert dis.publish(((12, 0, before), (5, 0, (2, 7, 8))), (first,), False) == ("n.d.", "n.d.", 8)


def test_long_series_with_nine_values_stay_fast():
    rng = random.Random(5)
    counts, history, shown = (0,) * 9, (), ()
    for step in (12, 5, 6, 5, 30, 5):
        new = [rng.randrange(9) for _ in range(step)]
        counts = tuple(v + new.count(i) for i, v in enumerate(counts))
        last = dis.publish((*history, (step, 0, counts)), shown, False)
        if last is None:
            break
        history, shown = (*history, (step, 0, counts)), (*shown, last)
    assert len(shown) >= 3


# --- files -----------------------------------------------------------------

def answers(n: int, start: int = 0, code: str = TOWN, **fixed) -> list[dict]:
    """Random rows, the same for the same position; `fixed` lists the values some columns rotate through."""
    rows = []
    for i in range(start, start + n):
        row = fake_row(i, code, random.Random(i))
        rows.append({**row, **{k: v[(i - start) % len(v)] for k, v in fixed.items()}})
    return rows


class Runner:
    def __init__(self, data_dir):
        self.data, self.minute = data_dir, 0
        self.registry = data_dir / "riservato" / "questionario" / agg.REGISTRY_NAME

    def __call__(self, rows):
        self.minute += 1
        path = write_csv(self.data / "riservato" / "questionario" / "export.csv", rows)
        done = agg.aggregate(path, self.data, now=datetime(2027, 1, 7, 10, self.minute))
        self.last = done
        return tuple((done["folder"] / name).read_text(encoding="utf-8")
                     for name in ("conteggi_per_comune.csv", "campione_per_comune.csv"))

    def folders(self):
        base = self.data / agg.AGGREGATE_DIR
        return sorted(p.name for p in base.iterdir()) if base.exists() else []


@pytest.fixture
def run(data):  # noqa: F811
    return Runner(data)


def shown_n(tables_text, code=TOWN) -> str:
    return next(r["n_risposte"] for r in csv.DictReader(tables_text[1].splitlines()) if r["istat_code"] == code)


def test_one_more_response_repeats_the_published_table(run):
    first = run(answers(40))
    assert shown_n(first) == "40"
    for n in (41, 44):
        assert run(answers(n)) == first
    summary = run.last["summary"]
    assert (summary["responses"], summary["updated"], summary["unchanged"]) == (44, 0, 1)
    assert run.last["manifest"]["n_responses"] == 40


def test_five_more_responses_update_the_table(run):
    first = run(answers(40))
    second = run(answers(45))
    assert second != first and shown_n(second) == "45"
    assert run.last["summary"]["updated"] == 1 and run.last["manifest"]["n_responses"] == 45


def test_the_step_counts_from_the_last_published_table_of_each_municipality(run):
    other = CODES[1]
    run(answers(40) + answers(20, 500, other))
    out = run(answers(43) + answers(25, 500, other))
    assert (shown_n(out), shown_n(out, other)) == ("40", "25")
    out = run(answers(45) + answers(28, 500, other))
    assert (shown_n(out), shown_n(out, other)) == ("45", "25")


def test_a_municipality_enters_at_ten_and_its_real_number_is_never_written_before(run):
    counts, sample = run(answers(20, 500, CODES[1]) + answers(9))
    assert shown_n((counts, sample)) == "<10" and TOWN not in counts
    row = next(r for r in csv.DictReader(sample.splitlines()) if r["istat_code"] == TOWN)
    assert row["stato"] == "campione insufficiente"
    empty = next(r for r in csv.DictReader(sample.splitlines()) if r["istat_code"] == CODES[5])
    assert {**empty, "istat_code": "", "comune": ""} == {**row, "istat_code": "", "comune": ""}
    manifest = run.last["manifest"]
    assert manifest["n_responses"] == 20
    assert not {"n_municipalities_with_responses", "excluded_not_approved"} & set(manifest)
    before = {p.name: p.read_text(encoding="utf-8") for p in run.last["folder"].iterdir()}
    run.registry.unlink()
    for path in run.last["folder"].iterdir():
        path.unlink()
    run.last["folder"].rmdir()
    run.minute -= 1
    run(answers(20, 500, CODES[1]) + answers(4))
    after = {p.name: p.read_text(encoding="utf-8") for p in run.last["folder"].iterdir()}
    for content in (before, after):  # nothing but the input fingerprint tells 9 from 4
        parsed = json.loads(content["manifest.json"])
        parsed.pop("input_sha256")
        content["manifest.json"] = parsed
    assert before == after
    assert shown_n(run(answers(20, 500, CODES[1]) + answers(10))) == "10"


def test_a_replaced_response_repeats_the_table_and_says_so(run, capsys):
    first = run(answers(40))
    assert run(answers(39) + answers(1, 900)) == first
    assert run(answers(39) + answers(8, 900)) == first  # eight new, but one is gone
    assert run.last["summary"]["withdrawn"] == [agg.load_municipalities()[TOWN]]
    path = run.data / "riservato" / "questionario" / "export.csv"
    assert qmain(["aggrega", str(path), "--dir", str(run.data)]) == 0
    assert "ritirate" in capsys.readouterr().out


def test_five_added_and_five_removed_update_the_table(run):
    first = run(answers(40))
    second = run(answers(40, 5))
    assert run.last["summary"]["updated"] == 1 and shown_n(second) == "40" and second != first


def test_changed_answers_with_the_same_identifiers_repeat_the_table(run):
    first = run(answers(40))
    rows = answers(45)
    rows[0]["dwelling_type"] = "other" if rows[0]["dwelling_type"] != "other" else "detached"
    assert run(rows) == first


def test_a_municipality_back_under_the_threshold_keeps_the_published_table(run):
    first = run(answers(14))
    assert run(answers(8)) == first


def test_unanimous_new_answers_wait_only_for_sensitive_questions(run):
    first = run(answers(40))
    assert run(answers(40) + answers(5, 900, arrears_utility=["once"])) == first
    assert run.last["summary"]["unchanged"] == 1
    later = run(answers(40) + answers(5, 900, arrears_utility=["once"]) + answers(1, 950, arrears_utility=["no"]))
    assert shown_n(later) == "46"


def test_unanimous_new_answers_to_an_ordinary_question_do_not_wait(run):
    run(answers(40))
    assert shown_n(run(answers(40) + answers(5, 900, has_65_plus=["yes"]))) == "45"


def test_unanimous_withdrawn_answers_to_a_sensitive_question_wait(run):
    rows = answers(40) + answers(5, 900, arrears_utility=["once"])
    first = run(rows)
    assert run(rows[:40]) == first


def test_the_registry_holds_the_published_tables(run):
    run(answers(40))
    content = json.loads(run.registry.read_text(encoding="utf-8"))
    town = content["municipalities"][TOWN]
    assert content["schema_version"] == "0.1" and town["n"] == 40 and town["rows"]
    assert sorted(town["responses"]) == sorted(hashlib.sha256(f"r-{i:04d}".encode()).hexdigest() for i in range(40))
    assert list(content["municipalities"]) == [TOWN]


def test_no_identifier_nor_its_hash_in_the_aggregates_or_messages(run, capsys):
    run(answers(40))
    path = run.data / "riservato" / "questionario" / "export.csv"
    assert qmain(["aggrega", str(path), "--dir", str(run.data)]) == 0
    text = capsys.readouterr().out
    text += "".join(p.read_text(encoding="utf-8") for p in (run.data / agg.AGGREGATE_DIR).rglob("*") if p.is_file())
    for i in range(40):
        assert f"r-{i:04d}" not in text and hashlib.sha256(f"r-{i:04d}".encode()).hexdigest() not in text


def test_test_exports_ignore_the_registry(data):  # noqa: F811
    path = kobo_export(data / "riservato" / "questionario" / "kobo.csv", labels=True)
    registry = path.with_name(agg.REGISTRY_NAME)
    agg.aggregate(path, data)
    assert not registry.exists()
    registry.write_text("rotto", encoding="utf-8")
    agg.aggregate(path, data)
    assert registry.read_text(encoding="utf-8") == "rotto"
    registry.unlink()
    run = Runner(data)  # PROVA folders are not earlier real counts
    assert shown_n(run(answers(40))) == "40"


def _set(key, value):
    def change(text):
        return json.dumps({**json.loads(text), key: value})
    return change


def _town(key, value):
    def change(text):
        content = json.loads(text)
        content["municipalities"][TOWN][key] = value
        return json.dumps(content)
    return change


@pytest.mark.parametrize("change", [
    lambda text: text[:200], lambda text: "[]", lambda text: "\ud800".encode("utf-8", "surrogatepass"),
    _set("municipalities", []), _set("folders", None), _town("n", 41), _town("n", "40"), _town("rows", []),
    _town("responses", ["x"]), _town("history", [])])
def test_unreadable_registry_blocks_without_writing(run, change):
    run(answers(40))
    broken = change(run.registry.read_text(encoding="utf-8"))
    run.registry.write_bytes(broken if isinstance(broken, bytes) else broken.encode())
    before = run.folders(), run.registry.read_bytes()
    with pytest.raises(ValueError, match="illeggibile"):
        run(answers(45))
    assert (run.folders(), run.registry.read_bytes()) == before


def test_registry_of_another_schema_version_blocks(run):
    run(answers(40))
    run.registry.write_text(_set("schema_version", "0.2")(run.registry.read_text(encoding="utf-8")), encoding="utf-8")
    before = run.folders()
    with pytest.raises(ValueError, match="versione.*Non cancellare il registro: chiedere assistenza"):
        run(answers(45))
    assert run.folders() == before


def test_missing_registry_with_earlier_counts_blocks(run):
    run(answers(40))
    run.registry.unlink()
    before = run.folders()
    with pytest.raises(ValueError, match="registro"):
        run(answers(45))
    assert run.folders() == before and not run.registry.exists()


def test_counts_unknown_to_the_registry_block(run):
    """For example the computer stopped between the counts and the registry."""
    run(answers(40))
    (run.data / agg.AGGREGATE_DIR / "20270107-120000").mkdir()
    with pytest.raises(ValueError, match="20270107-120000"):
        run(answers(45))


def test_leftovers_of_a_stopped_write_are_removed(run):
    run(answers(40))
    left = run.registry.with_name(".registro-abc.tmp")
    left.write_text("{}", encoding="utf-8")
    run(answers(45))
    assert not left.exists() and run.registry.exists()


def test_messages_say_what_to_do_and_to_keep_the_summary_private(run, capsys):
    run(answers(40))
    args = ["aggrega", str(run.data / "riservato" / "questionario" / "export.csv"), "--dir", str(run.data)]
    assert qmain(args) == 0
    out = capsys.readouterr().out
    assert out.index("Controllo in corso") < out.index("Comuni aggiornati") < out.index("non inoltrarlo")
    (run.data / agg.AGGREGATE_DIR / "Nuova cartella").mkdir()
    with pytest.raises(SystemExit):
        qmain(args)
    assert "creata a mano, spostarla altrove" in capsys.readouterr().err


@pytest.mark.parametrize("target", ["replace", "fsync"])
def test_interrupted_registry_write_keeps_the_old_one_and_no_new_counts(run, monkeypatch, target):
    run(answers(40))
    before = run.folders(), run.registry.read_bytes(), sorted(run.registry.parent.iterdir())

    def stop(*args, **kwargs):
        raise OSError("interrotto")

    with monkeypatch.context() as patch:
        patch.setattr(os, target, stop)
        with pytest.raises(OSError):
            run(answers(45))
    assert (run.folders(), run.registry.read_bytes(), sorted(run.registry.parent.iterdir())) == before
    assert shown_n(run(answers(45))) == "45"
