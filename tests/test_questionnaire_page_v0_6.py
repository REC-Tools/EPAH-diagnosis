"""HTML page of the questionnaire counts; every answer here is synthetic."""
from __future__ import annotations

import csv
import hashlib
import json
import random
from html.parser import HTMLParser

import pytest

from epah_diagnosis.questionnaire import aggregate as agg
from epah_diagnosis.questionnaire.page import PAGE_NAME, TOWNS_PER_TABLE, render
from epah_diagnosis.questionnaire.schema import load_municipalities, load_schema
from test_questionnaire_kobo_v0_6 import export as kobo_export
from test_questionnaire_v0_5 import data, fake_row, write_csv  # noqa: F401

TOWNS = load_municipalities()
CODES = sorted(TOWNS)


class Tables(HTMLParser):
    """Rows of every table, as lists of cell texts."""

    def __init__(self, text: str):
        super().__init__()
        self.rows: list[list[str]] = []
        self.inside = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.rows[-1].append("")
            self.inside = True

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.inside = False

    def handle_data(self, text):
        if self.inside:
            self.rows[-1][-1] += text


def page_cells(text: str) -> dict:
    """(town, question, answer) -> shown value, as a reader of the page sees them."""
    found, towns, question = {}, [], None
    for row in Tables(text).rows:
        if row[0] == "Domanda e risposta":
            towns = row[1:]
        elif len(row) == 1:
            question = row[0]
        elif row[0] != "Risposte ricevute":
            assert len(row) == len(towns) + 1
            found |= {(town, question, row[0]): value for town, value in zip(towns, row[1:])}
    return found


def run(folder, sizes: dict[str, int]):
    rng = random.Random(8)
    codes = [code for code, n in sizes.items() for _ in range(n)]
    path = write_csv(folder / "riservato" / "questionario" / "export.csv",
                     [fake_row(i, code, rng) for i, code in enumerate(codes)])
    return agg.aggregate(path, folder)["folder"]


def test_page_shows_exactly_the_cells_of_the_csv(data):  # noqa: F811
    out = run(data, {code: 12 + i for i, code in enumerate(CODES[:TOWNS_PER_TABLE + 2])})
    text = (out / PAGE_NAME).read_text(encoding="utf-8")
    with (out / "conteggi_per_comune.csv").open(encoding="utf-8", newline="") as handle:
        expected = {(r["comune"], r["domanda"], r["etichetta"]): r["conteggio"] for r in csv.DictReader(handle)}
    assert page_cells(text) == expected and "n.d." in expected.values()
    assert text.count("<table>") == 2
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["outputs"][PAGE_NAME] == hashlib.sha256((out / PAGE_NAME).read_bytes()).hexdigest()


def test_page_warns_and_hides_the_size_of_small_samples(data):  # noqa: F811
    text = (run(data, {CODES[3]: 12, CODES[0]: 9}) / PAGE_NAME).read_text(encoding="utf-8")
    assert "Bozza tecnica" in text and "non stime di prevalenza" in text
    assert "risposte inventate" not in text
    before, below = text.split("Comuni con campione insufficiente")
    assert TOWNS[CODES[0]] in below and TOWNS[CODES[0]] not in before
    assert TOWNS[CODES[3]] in before and TOWNS[CODES[3]] not in below
    assert "9" not in below.split("</main>")[0]
    assert "<script" not in text and "http://" not in text and "https://" not in text


def test_page_of_the_test_form_without_any_town_above_the_threshold(data):  # noqa: F811
    path = kobo_export(data / "riservato" / "questionario" / "kobo.csv", labels=True)
    text = (agg.aggregate(path, data)["folder"] / PAGE_NAME).read_text(encoding="utf-8")
    assert "PROVA: risposte inventate" in text and "Nessun Comune raggiunge 10 risposte" in text
    assert "<table>" not in text


@pytest.mark.parametrize("name", ["<b>x</b>"])
def test_texts_are_escaped(name):
    question = next(q for q in load_schema()["questions"] if q["type"] == "single_choice")
    text = render([["1", name, 12, "ok"]], [["1", name, question["id"], name, "v", name, 12, "nota"]],
                  municipality_min=10, test=False)
    assert name not in text and "&lt;b&gt;" in text
