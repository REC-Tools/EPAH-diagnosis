"""Synthetic tests for `epah fonti anziani-80` (no network, no real data)."""
from __future__ import annotations

import csv
import io
import zipfile

import pytest

from epah_diagnosis import fonte_anziani_80_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001098": "Cuorgnè", "001133": "Levone"}
HEADER = "Codice comune;Comune;Età;Totale maschi;Totale femmine;Totale"


def _lines(code, name, per_age, total_999=True):
    rows = [f"{code};{name};{age};0;0;{n}" for age, n in per_age.items()]
    if total_999:
        rows.append(f"{code};{name};999;0;0;{sum(per_age.values())}")
    return rows


def _csv(*blocks, preamble=True) -> str:
    head = ["Popolazione residente per età (dati sintetici)"] if preamble else []
    return "\n".join(head + [HEADER] + [line for block in blocks for line in block]) + "\n"


# Alpette: 60 under 80, 20 aged 80+, 20 aged 95 -> 40/100.  Borgiallo: 200 + 50.
ALPETTE = _lines("001007", "Alpette", {40: 60, 80: 20, 95: 20})
BORGIALLO = _lines("001029", "Borgiallo", {10: 200, 79: 100, 80: 50})


def _read(folder):
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def _zip(text: str) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("POSAS_2026_it_Comuni.csv", text.encode("utf-8"))
        archive.writestr("LEGGIMI_lungo_nome_del_file.csv", b"a;b\n")
    return stream.getvalue()


def test_share_threshold_999_row_and_missing_comune(tmp_path):
    path = tmp_path / "POSAS_2026_it_Comuni.csv"
    path.write_text(_csv(ALPETTE, BORGIALLO), encoding="utf-8")
    manifest = fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    rows = _read(tmp_path / "out")
    assert rows["001007"]["quota_80_piu_valore"] == "40,0 %"
    assert rows["001007"]["residenti_80_piu"] == "40" and rows["001007"]["popolazione_totale"] == "100"
    assert rows["001007"]["quota_80_piu_pct"] == "40.00"
    assert rows["001007"]["quota_80_piu_dettaglio"] == "40 su 100 residenti al 1° gennaio 2026"
    # age 79 is below the threshold, age 80 is in; the 999 total row is not summed
    assert rows["001029"]["residenti_80_piu"] == "50" and rows["001029"]["popolazione_totale"] == "350"
    assert rows["001029"]["quota_80_piu_segnala"] == "False"
    # Cuorgnè and Levone are not in the file: missing, never zero
    for code in ("001098", "001133"):
        assert rows[code]["quota_80_piu_valore"] == "" and rows[code]["quota_80_piu_segnala"] == "True"
        assert "non vale zero" in rows[code]["quota_80_piu_nota"] and rows[code]["residenti_80_piu"] == ""
    assert manifest["coverage"] == "2/4" and manifest["missing_codes"] == ["001098", "001133"]
    assert manifest["posas_year"] == "2026" and manifest["origin"] == "file_locale"
    assert manifest["publication_allowed"] is False and manifest["scientific_approval"] is False
    assert manifest["raw_sha256"][path.name] == fonte.out.sha256(path.read_bytes())
    assert "non misura la povertà energetica" in manifest["preview"]["items"][0]["note"]


def test_small_population_and_total_mismatch_are_flagged(tmp_path):
    tiny = _lines("001133", "Levone", {30: 30, 85: 10})            # 40 residents
    wrong = _lines("001098", "Cuorgnè", {20: 500, 82: 100}, total_999=False)
    wrong.append("001098;Cuorgnè;999;0;0;700")                      # source total differs from the sum
    path = tmp_path / "posas.csv"
    path.write_text(_csv(tiny, wrong), encoding="utf-8")
    fonte.run(tmp_path / "out", file=path, year="2026", municipalities=TOWNS)
    rows = _read(tmp_path / "out")
    assert rows["001133"]["denominatore_piccolo"] == "True" and rows["001133"]["quota_80_piu_segnala"] == "True"
    assert "meno di 100 residenti" in rows["001133"]["quota_80_piu_nota"]
    assert rows["001098"]["quota_80_piu_segnala"] == "True" and "controllare" in rows["001098"]["quota_80_piu_nota"]
    assert rows["001098"]["quota_80_piu_valore"] == "16,7 %"


def test_zip_without_year_in_name_needs_year_and_semicolon_thousands(tmp_path):
    path = tmp_path / "scaricato.zip"
    path.write_bytes(_zip(_csv(ALPETTE)))
    with pytest.raises(ValueError, match="--anno"):
        fonte.run(tmp_path / "a", file=path, municipalities=TOWNS)
    manifest = fonte.run(tmp_path / "b", file=path, year="2025", municipalities=TOWNS)
    assert manifest["posas_year"] == "2025" and _read(tmp_path / "b")["001007"]["quota_80_piu_anno"] == "2025"


def test_duplicate_age_rows_stop_the_run(tmp_path):
    doubled = ALPETTE + ["001007;Alpette;80;0;0;20"]
    path = tmp_path / "POSAS_2026_x.csv"
    path.write_text(_csv(doubled), encoding="utf-8")
    with pytest.raises(ValueError, match="raddoppierebbe"):
        fonte.run(tmp_path / "out", file=path, municipalities=TOWNS)
    assert not (tmp_path / "out").exists()


def test_unknown_header_is_blocked_by_main(tmp_path, capsys):
    path = tmp_path / "POSAS_2026_x.csv"
    path.write_text("a;b;c\n1;2;3\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        fonte.main(["--file", str(path), "--out-dir", str(tmp_path / "out")])
    assert exc.value.code == 2 and "BLOCKED" in capsys.readouterr().err


def test_download_uses_injected_opener_and_is_discovered(tmp_path):
    payload = _zip(_csv(ALPETTE))

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, limit=-1): return payload

    seen = []
    def opener(request, timeout):
        seen.append(request.full_url)
        return Response()

    manifest = fonte.run(tmp_path / "out", municipalities=TOWNS, opener=opener)
    assert seen == [fonte.POSAS_2026_URL] and manifest["origin"] == "download_istat"
    assert registry.discovered()["anziani-80"] == "fonte_anziani_80_v0_5"
    assert "anziani-80" in registry.descriptions()


def test_share_enters_the_atlas_from_the_machine_columns(tmp_path):
    """Decision of 2026-12-14: quota_80_piu in the atlas, reading direction higher; missing stays missing."""
    import json
    from epah_diagnosis import decisioni_indicatori_v0_5 as dec
    from epah_diagnosis.fonti_atlante_v0_6 import atlas_series
    fonti = tmp_path / "fonti"
    path = tmp_path / "POSAS_2026_it_Comuni.zip"
    path.write_bytes(_zip(_csv(ALPETTE, BORGIALLO)))
    fonte.run(fonti / "anziani-80-20261214-151122", file=path, municipalities=TOWNS)
    preview = dec.latest_preview(fonti, "anziani-80")
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [{
        "indicatore": "anziani-80", "decisione": "approvato", "scelta": "", "voci_approvate": ["quota_80_piu"],
        "atlante": True, "approvato_da": "Persona di prova", "ruolo": "manutentore", "data": "2026-12-14",
        "origine": "comando", "note": "", "limiti_aperti": [],
        "dati_verificati": {"cartella": preview.folder.name, "tabella_sha256": preview.sha256}}]}), encoding="utf-8")
    indicators, values, evidence, _ = atlas_series(fonti, register, TOWNS)
    [item] = [i for i in indicators if i["id"] == "quota_80_piu"]
    assert item["unit"] == "% dei residenti" and item["family"] == "Demografia" and item["count"] == 2
    assert values["quota_80_piu"]["001007"]["value"] == pytest.approx(40.0)
    assert values["quota_80_piu"]["001029"]["value"] == pytest.approx(50 / 350 * 100)
    assert "001133" not in values["quota_80_piu"]                       # Levone absent: missing, never zero
    assert evidence["quota_80_piu"]["values_from"] == "colonne della tabella"
