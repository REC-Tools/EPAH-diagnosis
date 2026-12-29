"""Readable text of the municipal sheets: synthetic values only."""
from __future__ import annotations

from epah_diagnosis import sheet_text_v0_6 as text


def row(indicator="x", value="1", unit="%", missing="", family="Economia", **extra):
    base = {"indicator_id": indicator, "indicator_name": "Nome " + indicator, "family": family,
            "value": value, "unit": unit, "missing_reason": missing, "reference_period": "2024",
            "numerator": "", "denominator": "", "source": "Fonte"}
    base.update(extra)
    return base


def test_values_are_rounded_for_reading_only():
    assert text.format_value("6.862872154289462", "%") == "6,9 %"
    assert text.format_value("3342.0", "GG") == "3.342 GG"
    assert text.format_value("2303.36", "°C·giorno") == "2.303 °C·giorno"
    assert text.format_value("1023.64", "m") == "1.024 m"
    assert text.format_value("35.0", "min") == "35 min"
    assert text.format_value("12.25", "giorni/anno (proiezione)") == "12,3 giorni/anno"
    assert text.format_value("73.97", "% dei certificati APE validi") == "74,0 %"


def test_zero_stays_zero_and_small_positive_is_not_zero():
    assert text.format_value("0.0", "%") == "0,0 %"
    assert text.format_value("0", "°C·giorno") == "0 °C·giorno"
    assert text.format_value("0.01", "%") == "<0,1 %"


def test_counts_say_when_they_are_estimates():
    assert text.format_counts("54", "73") == "54 su 73"
    assert text.format_counts("6.862872154289462", "115.86287215428946") == "circa 7 su 116 (stima)"
    assert text.format_counts("", "") == ""


def test_source_drops_commands_and_folder_names():
    assert text.display_source("ISTAT / POSAS · pilota v0.1") == "ISTAT / POSAS"
    assert text.display_source(
        "Regione Piemonte, APE (SICEE) tramite epah sources acquire ape · epah fonti ape-ab · "
        "anteprima ape-ab-20261207-150920") == "Regione Piemonte, APE (SICEE)"
    assert text.display_source("SICEE o SIAPE · fonte da verificare") == "SICEE o SIAPE · fonte da verificare"


def test_comparison_uses_only_towns_with_data():
    per_code = {code: [row(value=value, missing="" if value else "no_source_record")]
                for code, value in (("a", "10"), ("b", "20"), ("c", "60"), ("d", ""))}
    summary = text.comparisons(per_code)["x"]
    assert text.comparison_text(per_code["a"][0], summary) == "10,0 · 20,0 · 60,0 (3 Comuni)"
    assert text.comparison_text(per_code["d"][0], summary) == "10,0 · 20,0 · 60,0 (3 Comuni)"


def test_single_town_gives_no_range_and_categories_count_the_same_class():
    alone = {"a": [row(value="5")], "b": [row(value="", missing="no_source_record")]}
    assert text.comparison_text(alone["a"][0], text.comparisons(alone)["x"]) == "confronto non disponibile"
    classes = {code: [row(value=value, unit="categoria")] for code, value in
               (("a", "D"), ("b", "D"), ("c", "E"))}
    assert text.comparison_text(classes["a"][0], text.comparisons(classes)["x"]) == "stessa classe: 2 su 3"


def test_themes_group_rows_and_keep_unknown_groups():
    rows = [row("clima", family="Clima"), row("casa", family="Edifici"), row("nuovo", family="Mobilità"),
            row("anziani", family="Demografia"), row("abitare", family="Abitazione")]
    assert [(theme, item["indicator_id"]) for theme, item in text.ordered(rows)] == [
        ("Persone e redditi", "anziani"), ("Casa ed energia", "casa"), ("Casa ed energia", "abitare"),
        ("Clima", "clima"), ("Mobilità", "nuovo")]


def test_sources_omit_placeholder_universe_and_repeated_year():
    rows = [row("a", source="Censimento 2024"), row("b", source="Catasto")]
    entries = dict(text.source_pages(rows, {"a": "Residenti", "b": "Fonte aperta"})[0])
    assert entries["Nome a"] == "Universo: Residenti. Fonte: Censimento 2024"
    assert entries["Nome b"] == "Fonte: Catasto, 2024"


def test_only_flagged_cautions_are_printed():
    assert text.caution_text(row()) == ""
    assert text.caution_text(row(note="Un solo giorno feriale tipo.", note_flag="")) == ""
    assert text.caution_text(row(note="Meno di 20 gruppi.", note_flag="true")) == "Attenzione: Meno di 20 gruppi."
    assert text.caution_text(row(note="totale \u2212 parti", note_flag="true")) == "Attenzione: totale - parti"
    assert text.caution_text(row(note="", note_flag="true")) == "Attenzione: valore da leggere con cautela."
