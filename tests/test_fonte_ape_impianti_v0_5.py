"""Synthetic tests for `epah fonti ape-impianti` (no network, invented certificates)."""
from __future__ import annotations

import csv
from datetime import date
import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from epah_diagnosis import fonte_ape_impianti_v0_5 as fonte
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
AS_OF = date(2026, 12, 29)
VALID, EXPIRED = "/Date(2049498000000+0060)/", "/Date(1577833200000+0060)/"
WINTER, WATER = "<sezioneClimaInver>", "<sezioneAcquaCalda>"
ABSENT = "Impianto simulato in quanto assente"


def _rows(certificate, *systems, town="A221", **changes):
    """One row per (service, fuel, type of system)."""
    base = {"id_certificato": certificate, "codice_comune_catastale": town,
            "desc_comune": {"A221": "ALPETTE", "B003": "BORGIALLO"}[town], "flg_residenziale": "S", "flg_attivo": 1,
            "data_scadenza": VALID, **changes}
    return [{**base, "internalId": f"{certificate}-{n}", "serv_ener": service, "combustibile": fuel,
             "tipo_impianto": kind} for n, (service, fuel, kind) in enumerate(systems)]


BOILER, MISSING = (WINTER, "Gas naturale", "Caldaia standard"), (WINTER, "Gas naturale", ABSENT)
SAMPLE = [
    *_rows("a", BOILER, (WATER, "Gas naturale", ABSENT)),              # only hot water is absent
    *_rows("b", MISSING, (WATER, "Energia elettrica", None)),          # no heating
    *_rows("c", (WINTER, "Gas naturale", "SIMULATO IN QUANTO ASSENTE"), (WINTER, "Legna", "Stufa")),  # a stove heats
    *_rows("d", BOILER, (WATER, "Solare termico", None), ("<sezioneAltro>", "Solare fotovoltaico", None)),
    *_rows("e", MISSING, flg_residenziale="N"), *_rows("f", MISSING, flg_attivo=0),
    *_rows("g", MISSING, data_scadenza=EXPIRED), *_rows("h", (WATER, "Gas naturale", ABSENT)),
    *_rows("i", BOILER, town="B003"),
]


def _opener(rows, *, seen=None, count=None):
    def opener(request, timeout):
        query = parse_qs(urlsplit(request.full_url).query)
        skip, top = int(query["$skip"][0]), int(query["$top"][0])
        if seen is not None:
            seen.append(query)
        town = [row for row in rows if f"'{row['codice_comune_catastale']}'" in query["$filter"][0]]
        total = str(len(town) if count is None else count(len(town), skip))
        return io.BytesIO(json.dumps({"d": {"__count": total, "results": town[skip:skip + top],
                                           "note": "x" * 100}}).encode())
    return opener


def _run(tmp_path, rows, name="out", **options):
    options = {"opener": _opener(rows), "as_of": AS_OF, **options}
    manifest = fonte.run(tmp_path / name, municipalities=TOWNS, **options)
    with (tmp_path / name / fonte.TABLE).open(encoding="utf-8", newline="") as stream:
        return manifest, {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_counts_certificates_not_rows_and_only_valid_residential_ones(tmp_path):
    manifest, rows = _run(tmp_path, SAMPLE)
    row = rows["001007"]
    assert (row["ape_senza_riscaldamento_n"], row["ape_solare_n"], row["ape_residenziali_validi"]) == ("1", "1", "4")
    assert row["ape_senza_riscaldamento_valore"] == row["ape_solare_valore"] == "25,0 %"
    assert row["ape_senza_riscaldamento_dettaglio"] == "1 su 4 certificati residenziali validi"
    assert "meno di 100 certificati" in row["ape_solare_nota"] and row["ape_solare_segnala"] == "True"
    assert rows["001029"]["ape_senza_riscaldamento_valore"] == "0,0 %"
    assert rows["001133"]["ape_solare_valore"] == "" and "non vale zero" in rows["001133"]["ape_solare_nota"]
    assert manifest["missing_codes"] == ["001133"] and manifest["publication_allowed"] is False
    assert manifest["certificates_left_out"] == {"non_attivi": 1, "non_residenziali": 1, "scaduti": 1,
                                                 "senza_riga_riscaldamento": 1}
    assert all("non misura la povertà energetica" in item["note"] for item in manifest["preview"]["items"])


def test_rows_of_one_certificate_that_disagree_are_left_out(tmp_path):
    mixed = _rows("z", MISSING, BOILER)
    mixed[1]["codice_comune_catastale"] = "B003"  # the two rows come from two requests
    manifest, rows = _run(tmp_path, SAMPLE + mixed)
    assert rows["001007"]["ape_residenziali_validi"] == "4"
    assert manifest["certificates_left_out"]["dati_incoerenti"] == 1


def test_a_certificate_with_name_and_code_of_two_comuni_is_left_out(tmp_path):
    wrong = [*_rows("x", MISSING, desc_comune="BORGIALLO"), *_rows("y", MISSING, desc_comune=None)]
    manifest, rows = _run(tmp_path, SAMPLE + wrong)
    assert rows["001007"]["ape_residenziali_validi"] == "4" and rows["001029"]["ape_residenziali_validi"] == "1"
    assert manifest["certificates_left_out"]["nome_e_codice_diversi"] == 2


def test_reads_every_page_without_addresses_and_replays_the_saved_file(tmp_path, monkeypatch):
    monkeypatch.setattr(fonte, "PAGE_SIZE", 5)
    seen = []
    _, rows = _run(tmp_path, SAMPLE, opener=_opener(SAMPLE, seen=seen))
    assert [query["$skip"] for query in seen] == [["0"], ["5"], ["10"], ["0"], ["0"]]
    assert seen[0]["$select"] == [",".join(fonte.FIELDS)] and "indirizzo" not in seen[0]["$select"][0]
    assert {query["$filter"][0][-6:] for query in seen} == {"'A221'", "'B003'", "'E566'"}
    saved = tmp_path / "out/raw" / fonte.RAW_NAME
    manifest, again = _run(tmp_path, [], name="replay", file=saved, as_of=None)
    assert again == rows and manifest["reference_date"] == "2026-12-29" and manifest["origin"] == "file_locale"


@pytest.mark.parametrize("rows, count, message", [
    (SAMPLE, lambda n, skip: n + 3, "incompleta"),
    (SAMPLE, lambda n, skip: n + (1 if skip else 0), "cambiati"),
    (SAMPLE + SAMPLE[:1], None, "ripetute"),
    ([{k: v for k, v in row.items() if k != "tipo_impianto"} for row in SAMPLE], None, "mancano campi"),
    (_rows("a", BOILER), None, "nessun impianto dichiarato assente"),
    (_rows("a", MISSING, data_scadenza=EXPIRED), None, "nessun certificato"),
])
def test_an_unexpected_answer_stops_the_run(tmp_path, monkeypatch, rows, count, message):
    monkeypatch.setattr(fonte, "PAGE_SIZE", 5)
    with pytest.raises(ValueError, match=message):
        _run(tmp_path, rows, opener=_opener(rows, count=count))
    assert not (tmp_path / "out").exists()


def test_cadastral_codes_cover_the_27_comuni_and_discovery():
    assert sorted(fonte.CADASTRAL.values()) == sorted(out.registry()) and len(fonte.CADASTRAL) == 27
    assert registry.discovered()["ape-impianti"] == "fonte_ape_impianti_v0_5"


@pytest.mark.parametrize("content", [None, "{}", "[]"])
def test_a_wrong_file_is_reported_without_traceback(tmp_path, capsys, content):
    path = tmp_path / "righe.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
