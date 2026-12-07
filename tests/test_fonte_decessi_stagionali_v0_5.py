from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import zipfile

import pytest

from epah_diagnosis import fonte_decessi_stagionali_v0_5 as fonte
from epah_diagnosis import fonti_registry_v0_5
from epah_diagnosis.online_previews_v0_5 import load_previews

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
HEADER = ["REG", "PROV", "NOME_REGIONE", "NOME_PROVINCIA", "NOME_COMUNE", "COD_PROVCOM", "TIPO_COMUNE",
          "CL_ETA", "GE", "M_24", "M_25", "M_26", "F_24", "F_25", "F_26", "T_24", "T_25", "T_26"]


def _row(code, age, ge, t24, t25, t26):
    return ["1", "1", "Piemonte", "Torino", "Sintetico", code, "1", str(age), ge,
            "", "", "", "", "", "", str(t24), str(t25), str(t26)]


def _rows(skip=()):
    """Synthetic sparse layout: one Comune outside the area marks the days covered nationwide."""
    rows = [
        # outside the area: deaths up to 31/12 in 2024-2025 and up to 30/09 in 2026, then n.d.
        _row("99001", 10, "1231", 1, 1, "n.d."),
        _row("99001", 10, "0930", 1, 1, 1),
        _row("99001", 10, "0228", 1, 1, 1),
        # area: summer, winter and other months; CL_ETA 16+ is 75 and over
        _row("1007", 17, "0715", 2, 3, 4),
        _row("1007", 5, "0801", 1, 0, 1),
        _row("1029", 18, "1210", 5, 6, "n.d."),
        _row("1029", 12, "0110", 1, 2, 3),
        _row("1133", 20, "0205", 0, 1, 2),
        _row("1133", 20, "0410", 7, 7, 7),
    ]
    return [r for r in rows if r[5] not in skip]


def _csv(rows, delimiter=","):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _zip(tmp_path, data, name="comuni_giornaliero_30settembre26.csv"):
    path = tmp_path / "decessi.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"Dataset/{name}", data)
        archive.writestr("Dataset/tracciato record.pdf", b"%PDF sintetico")
    return path


def _table(folder):
    with (folder / fonte.TABLE).open(encoding="utf-8") as stream:
        return {int(row["anno"]): row for row in csv.DictReader(stream)}


def test_area_sums_by_season_without_per_comune_rows(tmp_path):
    raw = _zip(tmp_path, _csv(_rows()))
    out = tmp_path / "fonti" / "decessi-stagionali-20261207-100000"
    manifest = fonte.build(out, file=raw, municipalities=TOWNS, now=NOW)
    rows = _table(out)
    assert sorted(rows) == [2024, 2025, 2026]
    # summer 2025: 3 (75+, Alpette) + 0; winter 2025: Dec 2024 5 + Jan 2025 2 + Feb 2025 1
    assert rows[2025]["estate_decessi_totale"] == "3" and rows[2025]["estate_decessi_75_e_oltre"] == "3"
    assert rows[2025]["inverno_decessi_totale"] == "8" and rows[2025]["inverno_decessi_75_e_oltre"] == "6"
    assert rows[2025]["inverno_periodo"] == "2024-12-01/2025-02-28" and rows[2025]["anno_parziale"] == "no"
    # winter 2024 needs December 2023, which is not in the file: empty, never zero
    assert rows[2024]["inverno_decessi_totale"] == "" and "2023 non è nel file" in rows[2024]["nota"]
    # 2026: partial year up to 30/09; summer and winter (Dec 2025 + Jan-Feb 2026) are covered
    assert rows[2026]["anno_parziale"] == "sì" and rows[2026]["ultimo_giorno_nel_file"] == "2026-09-30"
    assert rows[2026]["estate_decessi_totale"] == "5" and rows[2026]["inverno_decessi_totale"] == "11"
    assert rows[2026]["dato_provvisorio"] == "sì" and rows[2024]["dato_provvisorio"].startswith("sì, con")
    assert "meno di 10 decessi" in rows[2025]["nota"]
    assert all(row["stato"] == "technical_draft_do_not_publish" for row in rows.values())
    header = next(csv.reader((out / fonte.TABLE).open(encoding="utf-8")))
    assert "codice_istat" not in header and "comune" not in header
    assert manifest["publication_allowed"] is False and manifest["excess_computed"] is False
    assert "preview" not in manifest and manifest["comuni_presenti"] == "3/3"
    assert manifest["source"]["origine"] == "file_locale" and manifest["source"]["file"] == "decessi.zip"
    assert manifest["source"]["sha256"] == hashlib.sha256(raw.read_bytes()).hexdigest()
    assert manifest["partial_year"] == {"anno": 2026, "ultimo_giorno": "2026-09-30", "parziale": True}
    assert manifest["age_75_available"] is True and str(tmp_path) not in json.dumps(manifest)
    assert load_previews(out.parent) is None  # nothing for the Dashboard per Comune


def test_absent_comune_leaves_area_values_empty(tmp_path):
    raw = _zip(tmp_path, _csv(_rows(skip={"1133"}), delimiter=";"))
    out = tmp_path / "out"
    manifest = fonte.build(out, file=raw, municipalities=TOWNS, now=NOW)
    rows = _table(out)
    assert manifest["comuni_presenti"] == "2/3"
    assert manifest["comuni_assenti"] == [{"codice_istat": "001133", "comune": "Levone"}]
    assert all(row["estate_decessi_totale"] == "" and row["comuni_nel_file"] == "2/3" for row in rows.values())
    assert "solo 2/3 Comuni" in rows[2025]["nota"]


def test_nd_cell_in_area_season_is_missing(tmp_path):
    rows = _rows() + [_row("1007", 3, "0610", 1, "n.d.", 0)]
    out = tmp_path / "out"
    fonte.build(out, file=_zip(tmp_path, _csv(rows)), municipalities=TOWNS, now=NOW)
    table = _table(out)
    assert table[2025]["estate_decessi_totale"] == "" and "celle n.d." in table[2025]["nota"]
    assert table[2024]["estate_decessi_totale"] == "4"


def test_unknown_age_classes_keep_total_and_drop_75(tmp_path):
    data = _csv(_rows()).replace(b",17,0715,", b",75-79,0715,")
    out = tmp_path / "out"
    manifest = fonte.build(out, file=_zip(tmp_path, data), municipalities=TOWNS, now=NOW)
    row = _table(out)[2025]
    assert manifest["age_75_available"] is False
    assert row["estate_decessi_totale"] == "3" and row["estate_decessi_75_e_oltre"] == ""


def test_download_with_fake_opener(tmp_path):
    payload = _zip(tmp_path, _csv(_rows())).read_bytes()
    seen = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        seen["agent"], seen["url"] = request.get_header("User-agent"), request.full_url
        return Response(payload)

    out = tmp_path / "out"
    manifest = fonte.build(out, url="https://example.invalid/x/decessi-4.zip", municipalities=TOWNS,
                           opener=opener, now=NOW)
    assert seen == {"agent": "EPAH-diagnosis/0.5", "url": "https://example.invalid/x/decessi-4.zip"}
    assert manifest["source"]["origine"] == "download" and manifest["source"]["file"] == "raw/decessi-4.zip"
    assert manifest["source"]["sha256"] == hashlib.sha256((out / "raw" / "decessi-4.zip").read_bytes()).hexdigest()


def test_download_that_is_not_a_zip_leaves_nothing(tmp_path):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    out = tmp_path / "out"
    with pytest.raises(ValueError, match="non è uno ZIP"):
        fonte.build(out, municipalities=TOWNS, opener=lambda request, timeout: Response(b"<html>"), now=NOW)
    assert not out.exists() and not list(tmp_path.iterdir())


def test_main_blocks_on_unknown_layout_and_lists_columns(tmp_path, capsys):
    raw = tmp_path / "strano.csv"
    raw.write_text("COMUNE;DATA;DECESSI\nAlpette;2025-07-01;1\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        fonte.main(["--file", str(raw), "--out-dir", str(tmp_path / "out")])
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("BLOCKED: tracciato non riconosciuto") and "COMUNE, DATA, DECESSI" in err
    assert not (tmp_path / "out").exists()


def test_main_offline_and_help_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fonte, "registry", lambda: TOWNS)
    raw = _zip(tmp_path, _csv(_rows()))
    assert fonte.main(["--file", str(raw), "--out-dir", str(tmp_path / "out")]) == 0
    printed = capsys.readouterr().out
    assert "BOZZA TECNICA" in printed and "2026 parziale fino al 2026-09-30" in printed
    assert fonti_registry_v0_5.sources()["decessi-stagionali"] == "fonte_decessi_stagionali_v0_5"
    assert any("decessi-stagionali" in line for line in fonti_registry_v0_5.help_lines())
