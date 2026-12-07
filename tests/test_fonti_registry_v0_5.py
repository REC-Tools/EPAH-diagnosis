from __future__ import annotations

import csv
import json

import pytest

from epah_diagnosis import fonti_output_v0_5 as out
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis.online_previews_v0_5 import load_previews

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}
ITEMS = [{"id": "X01", "label": "Voce di prova", "note": "Anteprima candidata."}]


def test_builtin_sources_unchanged_and_new_modules_found(tmp_path):
    assert registry.sources()["gas"] == "gas_summary_v0_5"
    (tmp_path / "fonte_prova_nuova_v0_5.py").write_text('HELP = "prova sintetica (online)"\n'
                                                       "def main(argv):\n    return 0\n")
    (tmp_path / "fonte_gas_v0_5.py").write_text('HELP = "non deve sostituire gas"\n')
    (tmp_path / "altro_v0_5.py").write_text("")
    assert registry.discovered(tmp_path) == {"prova-nuova": "fonte_prova_nuova_v0_5"}
    assert registry.sources(tmp_path)["gas"] == "gas_summary_v0_5"
    [line] = registry.help_lines(tmp_path)
    builtin = "  epah fonti istat-famiglie            famiglie"
    assert line.split()[:3] == ["epah", "fonti", "prova-nuova"] and line.endswith("prova sintetica (online)")
    assert line.index("prova sintetica") == builtin.rindex("famiglie")


def test_unknown_source_lists_available(capsys):
    from epah_diagnosis import workflow_cli as cli
    with pytest.raises(SystemExit):
        cli.main(["fonti", "inesistente"])
    assert "frequenza-bus" in capsys.readouterr().err


def _write(tmp_path, name="prova-20261207-100000", **kwargs):
    folder = tmp_path / name
    values = {"001007": {"X01": out.item("12,5 %", "5 su 40", "2025")},
              "001029": {"X01": out.item("0 %", "0 su 9", "2025", note="Pochi casi.", flag=True)}}
    manifest = out.write_preview(folder, prefix="prova", table="prova_per_comune.csv", source="Fonte di prova",
                                 year="2025", items=ITEMS, values=values, municipalities=TOWNS,
                                 extra_columns={"001007": {"numeratore": "5"}}, raw_files={"a.csv": b"x"}, **kwargs)
    return folder, manifest


def test_write_preview_keeps_missing_as_missing(tmp_path):
    folder, manifest = _write(tmp_path)
    assert manifest["coverage"] == "2/3" and manifest["preview"]["complete"] is True
    assert manifest["publication_allowed"] is False and manifest["status"] == out.STATUS
    assert manifest["raw_sha256"] == {"a.csv": out.sha256(b"x")}
    with (folder / "prova_per_comune.csv").open(encoding="utf-8") as stream:
        rows = {row["codice_istat"]: row for row in csv.DictReader(stream)}
    assert rows["001133"]["X01_valore"] == "" and rows["001133"]["X01_segnala"] == "True"
    assert "non vale zero" in rows["001133"]["X01_nota"]
    assert rows["001007"]["numeratore"] == "5" and rows["001029"]["numeratore"] == ""


def test_write_preview_rejects_codes_outside_scope(tmp_path):
    with pytest.raises(ValueError, match="999999"):
        out.write_preview(tmp_path / "x", prefix="x", table="x.csv", source="s", year="", items=ITEMS,
                          values={"999999": {}}, municipalities=TOWNS)
    assert not (tmp_path / "x").exists()


def test_dashboard_reads_newest_complete_generic_preview(tmp_path):
    _write(tmp_path, "prova-20261201-100000")
    newest, _ = _write(tmp_path, "prova-20261207-100000")
    _write(tmp_path, "prova-20261208-100000", complete=False)
    previews = load_previews(tmp_path)
    assert [source["folder"] for source in previews["sources"]] == [newest.name]
    first = previews["by_code"]["001007"][0]
    assert first["value"] == "12,5 %" and first["year"] == "2025" and first["flag"] is False
    assert first["source"] == "Fonte di prova" and first["note"] == "Anteprima candidata."
    flagged = previews["by_code"]["001029"][0]
    assert flagged["flag"] is True and flagged["note"] == "Pochi casi. Anteprima candidata."


def test_dashboard_ignores_publishable_or_foreign_manifests(tmp_path):
    folder, _ = _write(tmp_path)
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["publication_allowed"] = True
    (folder / "manifest.json").write_text(json.dumps(manifest))
    assert load_previews(tmp_path) is None
    other, _ = _write(tmp_path, "altro-20261207-100000")
    assert load_previews(tmp_path) is None  # prefix "prova" does not match folder "altro-..."
    assert other.is_dir()
