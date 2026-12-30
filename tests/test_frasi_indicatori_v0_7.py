import json
from pathlib import Path

import pytest

from epah_diagnosis import frasi_indicatori_v0_7 as frasi

ROOT = Path(__file__).resolve().parents[1]


def test_every_atlas_indicator_has_one_sentence_and_no_unknown_ids():
    registry = json.loads((ROOT / "config" / "atlas_indicators.json").read_text(encoding="utf-8"))
    assert set(frasi.load()) == {item["id"] for item in registry["indicatori"]}


def test_sentences_are_short_and_never_claim_energy_poverty_or_a_ranking():
    for name, item in frasi.load().items():
        assert len(item["misura"]) <= 180 and len(item["non_dice"]) <= 180, name
        assert item["misura"].endswith(".") and item["non_dice"].endswith("."), name
        text = " ".join(item.values()).lower()
        assert not any(w in text for w in ("povertà energetica", "vulnerabil", "priorit", "a rischio")), name


def test_missing_file_is_empty_and_a_broken_one_is_refused(tmp_path):
    assert frasi.load(tmp_path / "manca.json") == {}
    bad = tmp_path / "f.json"
    bad.write_text(json.dumps({"schema_version": frasi.SCHEMA_VERSION, "frasi": {"x": {"misura": ""}}}))
    with pytest.raises(ValueError):
        frasi.load(bad)
