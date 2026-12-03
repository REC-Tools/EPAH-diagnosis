"""Synthetic regressions for the per-Comune gas summary (no network)."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path

import pytest

from epah_diagnosis import gas_summary_v0_5 as gas
from epah_diagnosis import open_energy_intake as intake
from epah_diagnosis import open_energy_sources as sources
from epah_diagnosis import workflow_cli as cli

CLOCK = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
CODES = [f"001{i:03d}" for i in range(1, 28)]


def registry(tmp_path: Path) -> Path:
    path = tmp_path / "registry.csv"
    path.write_text("municipality,istat_code\n" + "".join(
        f"SYNTHETIC COMUNE {i:02d},{c}\n" for i, c in enumerate(CODES, 1)), encoding="utf-8")
    return path


def gas_csv(years_rows: dict[int, int]) -> bytes:
    """years_rows: year -> how many municipalities appear in the source."""
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=sources.GAS_FIELDS, delimiter=";", lineterminator="\n")
    writer.writeheader()
    for year, count in years_rows.items():
        for i, code in enumerate(CODES[:count], 1):
            row = {f: "" for f in sources.GAS_FIELDS}
            row.update(anno=str(year), istat=code, comune=f"SYNTHETIC COMUNE {i:02d}",
                       citygatesnam="SI", data_aggiornamento="2026-11-30T00:00:00.000Z")
            row.update({f: "10" for f in sources.GAS_NUMERIC})
            if i == 1:      # named distributor and observed consumption
                row.update(denomdistrib1="Distributore Sintetico", domesticosm3="5000")
            elif i == 2:    # no distributor named, source zero
                row.update(domesticosm3="0")
            elif i == 3:    # unknown value
                row.update(denomdistrib1="Distributore Sintetico", domesticosm3="-1")
            else:
                row.update(denomdistrib1="Distributore Sintetico", domesticosm3="1200")
            writer.writerow(row)
    return out.getvalue().encode("utf-8")


def metadata() -> bytes:
    code = intake.SOURCE_CODES["gas"]
    return json.dumps({"dataset": {"code": code, "datasetId": int(code.rsplit("_", 1)[1])},
                       "visibility": "public", "license": "CC BY 4.0", "opendata": {"isOpendata": True},
                       "components": [{"name": f} for f in sorted(intake.FIELDS["gas"] - {"internalId"})]}).encode()


def fetcher(payload: bytes, calls: list):
    def fetch(url):
        calls.append(url)
        return metadata() if "metadataapi" in url else payload
    return fetch


def households(tmp_path: Path) -> Path:
    folder = tmp_path / "work" / "fonti" / "istat-famiglie-20261203-112027"
    folder.mkdir(parents=True)
    rows = "".join(f"{c},X,2024,{100 if i == 0 else 50},,,,,False,,s\n" for i, c in enumerate(CODES))
    (folder / "famiglie_per_comune.csv").write_text(
        "codice_istat,comune,anno,famiglie_totali,famiglie_1_componente,famiglie_5_e_piu_componenti,"
        "quota_1_componente_pct,quota_5_e_piu_pct,denominatore_piccolo,zeri_ricostruiti,stato\n" + rows,
        encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps({"coverage": "27/27"}), encoding="utf-8")
    return folder


def read(path: Path) -> dict[str, dict]:
    return {r["codice_istat"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}


def test_download_then_table_with_network_states_and_per_family(tmp_path):
    calls = []
    out = tmp_path / "work" / "fonti" / "gas-1"
    manifest = gas.build(out, years=[2023, 2024], registry=registry(tmp_path),
                         fetch=fetcher(gas_csv({2023: 27, 2024: 25}), calls), now=CLOCK,
                         root=tmp_path, households=None)
    assert len(calls) == 2 and (out / "acquisizione" / "run.json").is_file()
    assert manifest["year"] == "2023" and manifest["rows_in_year"] == 27
    assert manifest["units_verified"] is False and manifest["publication_allowed"] is False
    rows = read(out / "gas_per_comune.csv")
    assert rows[CODES[0]]["rete_gas"] == "distributore_indicato"
    assert rows[CODES[0]]["consumo_domestico"] == "5000"
    assert rows[CODES[0]]["consumo_domestico_per_famiglia"] == "" and manifest["households_year"] is None
    assert rows[CODES[1]]["rete_gas"] == "nessun_distributore_nella_fonte"
    assert rows[CODES[1]]["stato_consumo_domestico"] == "source_zero"
    assert rows[CODES[2]]["consumo_domestico"] == "" and rows[CODES[2]]["stato_consumo_domestico"] == "unknown"


def test_latest_complete_household_run_gives_per_family_values(tmp_path):
    households(tmp_path)
    out = tmp_path / "work" / "fonti" / "gas-2"
    gas.build(out, years=[2024], registry=registry(tmp_path),
              fetch=fetcher(gas_csv({2024: 27}), []), now=CLOCK, root=tmp_path)
    rows = read(out / "gas_per_comune.csv")
    assert rows[CODES[0]]["consumo_domestico_per_famiglia"] == "50"   # 5000 / 100
    assert rows[CODES[3]]["consumo_domestico_per_famiglia"] == "24"   # 1200 / 50
    assert rows[CODES[1]]["consumo_domestico_per_famiglia"] == ""     # source zero: not a value
    assert rows[CODES[0]]["anno_famiglie"] == "2024"


def test_missing_municipalities_are_unknown_not_unserved(tmp_path):
    out = tmp_path / "out"
    manifest = gas.build(out, years=[2024], registry=registry(tmp_path),
                         fetch=fetcher(gas_csv({2024: 25}), []), now=CLOCK, root=tmp_path)
    rows = read(out / "gas_per_comune.csv")
    assert rows[CODES[26]]["rete_gas"] == "sconosciuto"
    assert manifest["rows_in_year"] == 25 and manifest["network_counts"]["sconosciuto"] == 2


def test_offline_reuse_of_an_existing_acquisition(tmp_path):
    first = tmp_path / "first"
    gas.build(first, years=[2024], registry=registry(tmp_path),
              fetch=fetcher(gas_csv({2024: 27}), []), now=CLOCK, root=tmp_path)
    second = tmp_path / "second"
    gas.build(second, gas_run=first / "acquisizione", root=tmp_path)
    assert (second / "gas_per_comune.csv").read_bytes() == (first / "gas_per_comune.csv").read_bytes()
    assert not (second / "acquisizione").exists()
    first_manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    second_manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
    assert first_manifest["gas_run"] == "acquisizione"
    assert second_manifest["gas_run"] == str(first / "acquisizione")
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]


def test_never_overwrites_and_cli_rejects_years_with_run(tmp_path, capsys):
    out = tmp_path / "exists"
    out.mkdir()
    with pytest.raises(FileExistsError):
        gas.build(out, gas_run=tmp_path)
    with pytest.raises(SystemExit):
        cli.main(["fonti", "gas", "--run", str(tmp_path), "--anni", "2024"])
    assert "--anni" in capsys.readouterr().err


def test_distributor_from_an_earlier_year_and_declared_not_in_gas(tmp_path):
    """Real source: names only in 2020, 'COMUNE NON IN GAS' for unserved municipalities."""
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=sources.GAS_FIELDS, delimiter=";", lineterminator="\n")
    writer.writeheader()
    for year in (2020, 2025):
        for i, code in enumerate(CODES, 1):
            row = {f: "" for f in sources.GAS_FIELDS}
            row.update(anno=str(year), istat=code, comune=f"SYNTHETIC COMUNE {i:02d}",
                       data_aggiornamento="2026-11-30T00:00:00.000Z")
            row.update({f: "0" for f in sources.GAS_NUMERIC})
            served = i % 2 == 1
            if year == 2020:
                row["denomdistrib1"] = "ITALGAS RETI S.P.A." if served else "COMUNE NON IN GAS"
            if served or i == 2:   # municipality 2: declared unserved but consumption observed
                row["domesticosm3"] = "1000"
            writer.writerow(row)
    target = tmp_path / "out"
    manifest = gas.build(target, years=[2020, 2025], registry=registry(tmp_path),
                         fetch=fetcher(out.getvalue().encode("utf-8"), []), now=CLOCK, root=tmp_path)
    rows = read(target / "gas_per_comune.csv")
    assert manifest["year"] == "2025"
    assert rows[CODES[0]]["rete_gas"] == "distributore_indicato"
    assert rows[CODES[0]]["distributori"] == "ITALGAS RETI S.P.A." and rows[CODES[0]]["anno_distributore"] == "2020"
    assert rows[CODES[3]]["rete_gas"] == "comune_non_in_gas_secondo_la_fonte"
    assert rows[CODES[3]]["distributori"] == ""
    assert manifest["declared_not_in_gas_with_consumption"] == [CODES[1]]
    assert manifest["network_counts"] == {"distributore_indicato": 14, "comune_non_in_gas_secondo_la_fonte": 13}
