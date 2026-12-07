"""Synthetic tests for `epah fonti impianti-termici` (no network, no real data)."""
from __future__ import annotations

import csv
import json

import pytest

from epah_diagnosis import fonte_impianti_termici_v0_5 as cit
from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis.fonti_registry_v0_5 import help_lines, sources

WIDE = cit.wide_parser()
TOWNS = out.registry()
PONT = "001199"
ALPETTE = "001007"
DATE = "2026-10-30"


def _fuel_csv(path, *, skip=(), duplicate_conflict=False):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=WIDE.FUEL_HEADERS, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerow({"key_classe": "999999", **{c: "5" for c in WIDE.FUEL_COLUMNS}})  # other region
        for code in TOWNS:
            if code in skip:
                continue
            row = {c: "0" for c in WIDE.FUEL_COLUMNS}
            row.update({"key_classe": code, "gas_naturale": "60", "gasolio": "10", "gpl": "15",
                        "pellet_tronchetti_cippato": "8", "biomassa": "2", "altro": "5"})
            writer.writerow(row)
            if duplicate_conflict and code == PONT:
                writer.writerow({**row, "gasolio": "11"})
    return path


def _age_csv(path, *, skip=()):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=WIDE.AGE_HEADERS, delimiter=";", lineterminator="\n")
        writer.writeheader()
        for code, name in TOWNS.items():
            if code in skip:
                continue
            row = {c: "0" for c in WIDE.AGE_COLUMNS}
            row.update({"denominazione_provincia": "TORINO", "istat_comune": code,
                        "denominazione_comune": name, "numero_1991_1995": "30",
                        "numero_2006_2010": "20", "numero_2016_2020": "50"})
            writer.writerow(row)
    return path


def _rows(folder):
    with (folder / cit.TABLE).open(encoding="utf-8") as stream:
        return {row["codice_istat"]: row for row in csv.DictReader(stream)}


def test_command_is_discovered_with_help():
    assert sources()["impianti-termici"] == "fonte_impianti_termici_v0_5"
    assert any("impianti-termici" in line and "CIT" in line for line in help_lines())


def test_local_files_give_three_shares_and_counts(tmp_path, capsys):
    folder = tmp_path / "impianti-termici-20261207-100000"
    code = cit.main(["--file-combustibili", str(_fuel_csv(tmp_path / "f.csv")),
                     "--file-installazione", str(_age_csv(tmp_path / "a.csv")),
                     "--data-riferimento", DATE, "--out-dir", str(folder)])
    assert code == 0
    assert "BOZZA TECNICA" in capsys.readouterr().out
    row = _rows(folder)[ALPETTE]
    assert row["CIT01_valore"] == "25,0 %" and row["CIT01_dettaglio"].startswith("25 su 100")
    assert row["CIT02_valore"] == "10,0 %"
    # 1991-1995 certainly >= 20 years in 2026; 2006-2010 straddles the 2006 threshold.
    assert row["CIT03_valore"] == "almeno 30,0 %" and "tra 30,0 % e 50,0 %" in row["CIT03_dettaglio"]
    assert row["CIT03_segnala"] == "True" and row["CIT01_anno"] == "2026"
    assert row["comb_gpl"] == "15" and row["comb_solidi"] == "10" and row["eta_classe_a_cavallo"] == "20"
    assert row["comb_non_classificabili"] == "non riportati dalla fonte"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "technical_draft_do_not_publish" and manifest["publication_allowed"] is False
    assert manifest["coverage"] == "27/27" and manifest["preview"]["complete"] is True
    assert manifest["reference_date_origin"] == cit.DECLARED
    assert manifest["origin"] == {"combustibili": "file_locale", "installazione": "file_locale"}
    assert set(manifest["raw_sha256"]) == {"combustibili.csv", "installazione.csv"}
    assert [i["id"] for i in manifest["preview"]["items"]] == ["CIT01", "CIT02", "CIT03"]
    assert all("non famiglie" in i["note"] for i in manifest["preview"]["items"])


def test_absent_comune_is_missing_not_zero_and_conflicts_are_quarantined(tmp_path):
    folder = tmp_path / "out"
    cit.build(folder, files={"combustibili": _fuel_csv(tmp_path / "f.csv", skip={ALPETTE}, duplicate_conflict=True),
                             "installazione": _age_csv(tmp_path / "a.csv")}, declared_date=DATE)
    rows = _rows(folder)
    assert rows[ALPETTE]["CIT01_valore"] == "" and rows[ALPETTE]["CIT01_segnala"] == "True"
    assert "non vale zero" in rows[ALPETTE]["CIT01_nota"] and rows[ALPETTE]["comb_gpl"] == ""
    assert rows[ALPETTE]["CIT03_valore"].startswith("almeno")
    assert rows[PONT]["CIT01_valore"] == "" and rows[PONT]["CIT03_valore"] != ""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["quarantined_municipalities"] == [PONT]


def test_missing_reference_date_blocks(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        cit.main(["--file-combustibili", str(_fuel_csv(tmp_path / "f.csv")),
                  "--file-installazione", str(_age_csv(tmp_path / "a.csv")), "--out-dir", str(tmp_path / "o")])
    assert stop.value.code == 2 and "--data-riferimento" in capsys.readouterr().err
    assert not (tmp_path / "o").exists()


def test_unknown_schema_blocks_with_found_columns(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("Comune;Numero\n001007;3\n", encoding="utf-8-sig")
    with pytest.raises(SystemExit):
        cit.main(["--file-combustibili", str(bad), "--file-installazione", str(_age_csv(tmp_path / "a.csv")),
                  "--data-riferimento", DATE, "--out-dir", str(tmp_path / "o")])
    err = capsys.readouterr().err
    assert err.startswith("BLOCKED") and "Comune" in err and "key_classe" in err


class _Response:
    def __init__(self, data):
        self.data, self.headers = data, {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit=-1):
        return self.data


def _fake_web(tmp_path, *, temporal_end=None):
    files = {"f": _fuel_csv(tmp_path / "f.csv").read_bytes(), "a": _age_csv(tmp_path / "a.csv").read_bytes()}
    seen = []

    def package(key, dataset_id):
        result = {"title": key, "license_title": "CC BY 4.0", "metadata_modified": "2020-12-01T00:00:00",
                  "resources": [{"name": "pdf", "format": "PDF", "url": "https://example.test/x.pdf"},
                                {"name": key, "format": "CSV", "url": f"https://example.test/{key}.csv",
                                 "last_modified": "2020-12-01"}]}
        if temporal_end:
            result["extras"] = [{"key": "temporal_coverage",
                                 "value": json.dumps([{"temporal_start": "2000-01-01", "temporal_end": temporal_end}])}]
        return json.dumps({"success": True, "result": result}).encode()

    def urlopen(request, timeout):
        url = request.full_url
        seen.append((url, request.get_header("User-agent"), timeout))
        if url.startswith(cit.CKAN_API):
            dataset = url[len(cit.CKAN_API):]
            return _Response(package("f" if dataset == cit.DATASETS["combustibili"] else "a", dataset))
        return _Response(files[url.rsplit("/", 1)[1][0]])

    return urlopen, seen


def test_download_uses_ckan_csv_resource_and_declared_date(tmp_path):
    urlopen, seen = _fake_web(tmp_path)
    manifest = cit.build(tmp_path / "out", declared_date=DATE, urlopen=urlopen)
    assert manifest["origin"] == {"combustibili": "download", "installazione": "download"}
    assert manifest["catalogue"]["combustibili"]["csv_url"] == "https://example.test/f.csv"
    assert manifest["reference_date_origin"] == cit.DECLARED
    assert all(agent == cit.USER_AGENT and timeout == cit.TIMEOUT for _, agent, timeout in seen)
    assert "catalogo_combustibili.json" in manifest["raw_sha256"]


def test_reference_date_read_from_source_metadata(tmp_path):
    urlopen, _ = _fake_web(tmp_path, temporal_end="2025-12-31")
    manifest = cit.build(tmp_path / "out", urlopen=urlopen)
    assert manifest["reference_date"] == "2025-12-31" and manifest["reference_date_origin"] == cit.FROM_SOURCE
    with pytest.raises(cit.Blocked, match="diversa"):
        cit.build(tmp_path / "out2", declared_date=DATE, urlopen=urlopen)


def test_oversize_download_blocks(tmp_path, monkeypatch):
    urlopen, _ = _fake_web(tmp_path)
    monkeypatch.setattr(cit, "MAX_BYTES", 10)
    with pytest.raises(cit.Blocked, match="limite"):
        cit.build(tmp_path / "out", declared_date=DATE, urlopen=urlopen)
    assert not (tmp_path / "out").exists()
