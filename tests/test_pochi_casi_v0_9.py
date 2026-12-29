"""The single "pochi casi" rule: who is marked, with which words, and who has nothing to count."""
from __future__ import annotations

import csv
import re

import pytest

from epah_diagnosis import atlas_registry_v0_6 as atlas_registry
from epah_diagnosis import pochi_casi_v0_9 as rule
from epah_diagnosis.segnali_questionario_v0_5 import few_cases


@pytest.mark.parametrize("count,marked", [(99, True), (100, False), (None, False)])
def test_threshold_is_strict_and_unknown_is_not_few(count, marked):
    observation = {"value": 12.5, "year": "2024"}
    assert rule.mark(observation, count, "residenti") is marked
    assert (observation == {"value": 12.5, "year": "2024"}) is not marked
    assert observation["value"] == 12.5


def test_heating_plants_use_twenty():
    column, unit, threshold = rule.OPEN_COUNTS["CIT01"]
    assert not rule.mark({}, 20, unit, threshold) and rule.mark({}, 19, unit, threshold)


def test_caution_comes_first_and_keeps_the_note_of_the_source():
    observation = {"value": 3.7, "note": "Nota della fonte."}
    rule.mark(observation, 42, "residenti")
    assert observation["note"] == "Meno di 100 residenti (42): valore poco stabile. Nota della fonte."
    assert observation["flag"] is True
    assert few_cases(observation["note"]) == "Meno di 100 residenti (42): valore poco stabile"


def test_a_source_with_its_own_threshold_is_not_repeated_and_gets_the_common_one():
    observation = {"note": "meno di 50 pensionati: valore instabile", "flag": True}
    rule.mark(observation, 30, "pensionati")
    assert observation["note"] == "meno di 100 pensionati: valore instabile"
    between = {}
    assert rule.mark(between, 70, "pensionati") and "(70)" in between["note"]


def test_estimates_with_decimals_are_shown_as_approximate():
    observation = {}
    rule.mark(observation, 13.4, "persone nella forza lavoro")
    assert "(circa 13)" in observation["note"]


@pytest.mark.parametrize("text", ["", "n.d.", "0", "-3", "nan", None])
def test_unusable_counts_are_unknown(text):
    assert rule.number(text) is None


def test_every_atlas_indicator_is_counted_or_declared_without_cases():
    declared = [*rule.CORE_UNITS, *rule.OPEN_COUNTS, *rule.NO_CASES]
    assert len(declared) == len(set(declared))
    assert set(declared) == {item["id"] for item in atlas_registry.load()}


def test_document_lists_every_indicator_without_cases():
    text = (rule.ROOT / "docs/v0_9_pochi_casi.md").read_text(encoding="utf-8")
    section = text.split("## Indicatori senza")[1].split("## ")[0]
    assert set(rule.NO_CASES) <= set(re.findall(r"\w+", section))


def test_core_counts_cover_the_27_municipalities():
    counts = rule.core_counts()
    assert set(counts) == {"population_65_plus", "income_vulnerability", "old_building_stock"}
    for by_code in counts.values():
        assert len(by_code) == 27 and all(cases for cases, _ in by_code.values())


def test_core_values_use_data_previews_and_embedded_denominators(tmp_path):
    with (tmp_path / "low_education_25_64_preview.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerows([["municipality_code", "residents_25_64_total"], ["1", "18"], ["2", "500"]])
    towns = [{"code": code, "values": {
        "population_65_plus": {"value": 45.45}, "H50": {"value": 11.1}, "H46": {"value": 13.0},
        "H05": {"value": 85.71, "denominator": "21"}, "mean_altitude": {"value": 900}}} for code in ("1", "2")]
    rule.apply_core(towns, {"H50": tmp_path, "H46": None, "H47": None},
                    {"population_65_plus": {"1": (44, 45.45), "2": (44, 30.0)}})
    first, second = (town["values"] for town in towns)
    assert "(44)" in first["population_65_plus"]["note"]
    assert "note" not in second["population_65_plus"]  # share of another release: no borrowed denominator
    assert "(18)" in first["H50"]["note"] and "note" not in second["H50"]
    assert "(21)" in first["H05"]["note"]
    assert "note" not in first["H46"] and "note" not in first["mean_altitude"]
