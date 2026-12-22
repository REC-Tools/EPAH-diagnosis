"""Synthetic tests for `epah fonti localita` (no network, no real data)."""
from __future__ import annotations

import csv
import io
import zipfile

import pytest

from epah_diagnosis import decisioni_indicatori_v0_5 as dec
from epah_diagnosis import fonte_localita_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis import workflow_cli as cli
from epah_diagnosis.fonti_atlante_v0_6 import item_values

TOWNS = {"001001": "Uno", "001002": "Due", "001003": "Tre", "001004": "Quattro"}
HEADER = "COD_REG\tPRO_COM\tSEZ21_ID\tTIPO_LOC\tPOP21\tFAM21\n"
ROWS = [(1001, 1, 1, 300), (1001, 2, 2, 60), (1001, 3, 4, 30), (1001, 4, 3, 10), (1002, 5, 1, 50),
        (1003, 6, 4, 0), (1272, 7, 9, 5)]  # Tre: no residents; Quattro: absent; 1272: outside the registry


def _zip(path, rows=ROWS, header=HEADER, member="TAB/SEZ_R01_21.csv"):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = header + "".join(f"1\t{town}\t{section}\t{kind}\t{people}\t1\n" for town, section, kind, people in rows)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, text.encode("utf-16"))
    return path


def _table(folder):
    return list(csv.DictReader((folder / fonte.TABLE).open(encoding="utf-8")))


def test_share_outside_the_centres_with_missing_values(tmp_path):
    manifest = fonte.run(tmp_path / "out", file=_zip(tmp_path / "R01_21.zip"), municipalities=TOWNS)
    rows = {r["codice_istat"]: r for r in _table(tmp_path / "out")}
    one, two = rows["001001"], rows["001002"]
    assert one["fuori_centro_valore"] == "25,0 %"  # (60 + 30 + 10) / 400
    assert one["fuori_centro_dettaglio"].startswith("100 su 400 residenti: 60 in nuclei, 30 in case sparse, 10 in")
    assert two["fuori_centro_valore"] == "0,0 %" and two["fuori_centro_segnala"] == "True"  # true zero, 50 people
    assert "meno di 100 residenti" in two["fuori_centro_nota"]
    for code in ("001003", "001004"):  # no residents, not in the file: missing, never zero
        assert rows[code]["fuori_centro_valore"] == "" and "non vale zero" in rows[code]["fuori_centro_nota"]
    assert manifest["missing_codes"] == ["001003", "001004"] and manifest["publication_allowed"] is False
    values = item_values("fuori_centro", list(rows.values()))
    assert values["values"] == {"001001": 25.0, "001002": 0.0} and values["from"] == "colonne della tabella"


@pytest.mark.parametrize("rows,header,message", [
    ([(1001, 1, 7, 10)], HEADER, "TIPO_LOC"), ([(1001, 1, 1, "")], HEADER, "POP21"),
    ([(1001, 1, 1, 10), (1001, 1, 2, 10)], HEADER, "ripetuta"),
    (ROWS, HEADER.replace("TIPO_LOC", "TIPO"), "colonne assenti")])
def test_unexpected_files_stop_without_output(tmp_path, rows, header, message):
    with pytest.raises(ValueError, match=message):
        fonte.run(tmp_path / "out", file=_zip(tmp_path / "R01_21.zip", rows, header), municipalities=TOWNS)
    assert not (tmp_path / "out").exists()


def test_archive_of_fermate_1km_is_reused_else_downloaded(tmp_path):
    fonti = tmp_path / "fonti"
    data = _zip(tmp_path / "remote.zip").read_bytes()
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(data)
    options = {"fonti_dir": fonti, "municipalities": TOWNS, "opener": opener}
    assert fonte.run(tmp_path / "a", **options)["origin"] == "download_istat" and calls == [fonte.SECTIONS_URL]
    _zip(fonti / "distanza-fermate-20261214-100000" / "R01_21.zip")
    (fonti / "distanza-fermate-20261215-100000").mkdir()
    (fonti / "distanza-fermate-20261215-100000" / "R01_21.zip").write_bytes(b"guasto")
    assert fonte.run(tmp_path / "b", **options)["origin"] == "file_locale" and len(calls) == 1
    assert _table(tmp_path / "a") == _table(tmp_path / "b")


def test_command_is_registered_and_blocks_cleanly(tmp_path, capsys):
    assert registry.sources()["localita"] == "fonte_localita_v0_5" and dec.indicators()["localita"] == "localita"
    with pytest.raises(SystemExit) as stop:
        cli.main(["fonti", "localita", "--file", str(tmp_path / "assente.zip"), "--out-dir", str(tmp_path / "x")])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
