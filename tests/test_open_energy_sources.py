"""Synthetic-only source adapters: pagination, exclusions and missingness."""
import csv
from datetime import date, datetime, timezone
import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from epah_diagnosis import open_energy_sources as sources


def registry():
    rows = [{"municipality": f"Synthetic {i:02d}", "istat_code": f"001{i:03d}"} for i in range(1, 28)]
    rows[0]["municipality"] = "Cuorgnè"
    rows[1]["municipality"] = "Pont Canavese"
    return rows


def stamp(iso="2025-01-01T00:00:00+00:00"):
    millis = int(datetime.fromisoformat(iso).timestamp() * 1000)
    return f"/Date({millis}+0120)/"


def ape(index=1, **changes):
    return {"internalId": f"{index:024x}", "id_certificato": f"SYNTHETIC-{index}",
            "desc_comune": "CUORGNE'", "codice_comune_catastale": "D208",
            "flg_residenziale": "S", "classe_energetica": "G", "flg_attivo": 1,
            "data_invio_file": stamp(), "data_scadenza": stamp("2035-01-01T00:00:00+00:00"), **changes}


def ape_fetch(rows, *, counts=None, alter=None):
    calls = []

    def fetch(url):
        calls.append(url)
        query = parse_qs(urlsplit(url).query)
        skip, size = int(query["$skip"][0]), int(query["$top"][0])
        page = rows[skip:skip + size]
        payload = {"d": {"__count": str(counts[len(calls) - 1] if counts else len(rows)), "results": page}}
        if alter:
            alter(payload, len(calls))
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    return fetch, calls


def gas_row(**changes):
    return {"anno": "2025", "istat": "001001", "comune": "CUORGNE'", "citygatesnam": "SI",
            "denomdistrib1": "SYNTHETIC DISTRIBUTOR", "denomdistrib2": "", "denomdistrib3": "",
            **{key: "1" for key in sources.GAS_NUMERIC},
            "data_aggiornamento": "2026-11-30T00:00:00.000Z", **changes}


def csv_bytes(rows, fields=None):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields or sources.GAS_FIELDS, delimiter=";", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def test_ape_minimal_fields_all_statuses_and_encoded_name_aliases():
    fetch, calls = ape_fetch([ape()])
    records, coverage, issues = sources.parse_ape(fetch, registry(), date(2026, 12, 2))
    assert len(calls) == 1 and calls[0].startswith(sources.APE_ENDPOINT)
    assert "+" not in calls[0] and "%20" in calls[0]
    query = parse_qs(urlsplit(calls[0]).query)
    assert set(query["$select"][0].split(",")) == set(sources.APE_FIELDS)
    assert query["$orderby"] == ["internalId asc"] and query["$top"] == ["1000"]
    assert "CUORGNE''" in query["$filter"][0] and "PONT-CANAVESE" in query["$filter"][0]
    assert "flg_attivo" not in query["$filter"][0] and "flg_residenziale" not in query["$filter"][0]
    assert records[0]["internalId"] == "000000000000000000000001"
    assert records[0]["eligibility"] == "eligible" and records[0]["municipality"] == "Cuorgnè"
    assert len(coverage) == 27 and coverage[0]["class_G"] == 1
    assert coverage[1]["coverage_state"] == "source_absent" and coverage[1]["class_G"] is None
    assert len(issues) == 26
    assert all(not isinstance(value, (dict, list)) for row in records + coverage for value in row.values())


def test_ape_traverses_complete_pages_in_stable_source_string_order(monkeypatch):
    monkeypatch.setattr(sources, "APE_PAGE_SIZE", 2)
    rows = [ape(i) for i in range(1, 6)]
    fetch, calls = ape_fetch(rows)
    records, coverage, _ = sources.parse_ape(fetch, registry(), date(2026, 12, 2))
    assert records[0]["internalId"] < records[-1]["internalId"]
    assert [parse_qs(urlsplit(call).query)["$skip"] for call in calls] == [["0"], ["2"], ["4"]]
    assert coverage[0]["source_records"] == 5


@pytest.mark.parametrize("kind,match", [
    ("truncated", "page length"), ("count_changed", "__count changed"),
    ("duplicate_id", "internalId"), ("reordered", "strictly ordered"),
    ("duplicate_certificate", "Duplicate APE certificate"), ("numeric_id", "internalId string"),
    ("missing_field", "required fields"), ("nested_field", "nonscalar"),
    ("wrong_municipality", "registry"),
])
def test_ape_structural_inconsistency_blocks(monkeypatch, kind, match):
    monkeypatch.setattr(sources, "APE_PAGE_SIZE", 2)
    rows = [ape(i) for i in range(1, 4)]
    counts = None
    if kind == "truncated":
        fetch, _ = ape_fetch(rows, alter=lambda payload, call: payload["d"]["results"].pop() if call == 1 else None)
    else:
        if kind == "count_changed":
            counts = [3, 4]
        elif kind == "duplicate_id":
            rows[2]["internalId"] = rows[1]["internalId"]
        elif kind == "reordered":
            rows[0], rows[1] = rows[1], rows[0]
        elif kind == "duplicate_certificate":
            rows[2]["id_certificato"] = rows[0]["id_certificato"]
        elif kind == "numeric_id":
            rows[0]["internalId"] = 1
        elif kind == "missing_field":
            del rows[0]["classe_energetica"]
        elif kind == "nested_field":
            rows[0]["classe_energetica"] = {}
        elif kind == "wrong_municipality":
            rows[0]["desc_comune"] = "OUTSIDE REGISTRY"
        fetch, _ = ape_fetch(rows, counts=counts)
    with pytest.raises(ValueError, match=match):
        sources.parse_ape(fetch, registry(), date(2026, 12, 2))


@pytest.mark.parametrize("payload", [b'[]', b'{"d":{"__count":"0","results":[]},"d":{}}',
                                      b'{"d":{"__count":NaN,"results":[]}}', b'{"d":{}}',
                                      b'{"d":{"__count":"-1","results":[]}}'])
def test_ape_strict_json_and_response_shape(payload):
    with pytest.raises(ValueError):
        sources.parse_ape(lambda url: payload, registry(), date(2026, 12, 2))


def test_ape_cadastral_conflicts_quarantine_both_towns_across_pages(monkeypatch):
    monkeypatch.setattr(sources, "APE_PAGE_SIZE", 2)
    fetch, calls = ape_fetch([ape(1), ape(2), ape(3, desc_comune="PONT-CANAVESE")])
    records, coverage, issues = sources.parse_ape(fetch, registry(), date(2026, 12, 2))
    assert len(calls) == 2
    assert all(row["eligibility"] == "quarantined" for row in records)
    assert all("ambiguous_cadastral_identity" in row["eligibility_reasons"] for row in records)
    assert [row["municipality_code"] for row in records] == ["001001", "001001", "001002"]
    assert coverage[0]["quarantined_records"] == 2 and coverage[1]["quarantined_records"] == 1
    assert all(row["codice_comune_catastale"] == "D208" for row in records)
    assert sum("ambiguous_cadastral_identity" in issue for issue in issues) == 3


def test_ape_wrong_cadastral_code_quarantines_only_the_wrong_record(monkeypatch):
    monkeypatch.setattr(sources, "APE_PAGE_SIZE", 2)
    towns = registry()
    towns[0].update(istat_code="001098")  # the real owner of D208
    fetch, _ = ape_fetch([ape(1, desc_comune="PONT-CANAVESE"), ape(2), ape(3)])
    records, coverage, issues = sources.parse_ape(fetch, towns, date(2026, 12, 2))
    assert [row["eligibility"] for row in records] == ["quarantined", "eligible", "eligible"]
    assert sum("ambiguous_cadastral_identity" in issue for issue in issues) == 1
    counts = {row["municipality"]: (row["eligible_records"], row["quarantined_records"]) for row in coverage}
    assert counts["Cuorgnè"] == (2, 0) and counts["Pont Canavese"] == (0, 1)


def test_ape_bounded_count_and_empty_source_do_not_fabricate_zeroes():
    payload = json.dumps({"d": {"__count": "100001", "results": []}}).encode()
    with pytest.raises(ValueError, match="bounded pagination"):
        sources.parse_ape(lambda url: payload, registry(), date(2026, 12, 2))
    fetch, _ = ape_fetch([])
    records, coverage, issues = sources.parse_ape(fetch, registry(), date(2026, 12, 2))
    assert records == [] and len(coverage) == len(issues) == 27
    assert all(row["class_G"] is None and row["coverage_state"] == "source_absent" for row in coverage)


@pytest.mark.parametrize("change,eligibility,reason", [
    ({"flg_attivo": 0}, "excluded", "inactive"),
    ({"flg_residenziale": "N"}, "excluded", "nonresidential"),
    ({"data_scadenza": stamp("2026-01-01T00:00:00+00:00")}, "excluded", "expired"),
    ({"data_invio_file": stamp("2027-01-01T00:00:00+00:00")}, "quarantined", "submission_after_reference_date"),
    ({"classe_energetica": None}, "quarantined", "invalid_energy_class"),
    ({"classe_energetica": "A"}, "quarantined", "invalid_energy_class"),
    ({"flg_attivo": True}, "quarantined", "unknown_active_flag"),
    ({"flg_attivo": 0.0}, "quarantined", "unknown_active_flag"),
    ({"flg_attivo": 1.0}, "quarantined", "unknown_active_flag"),
    ({"flg_residenziale": None}, "quarantined", "unknown_residential_flag"),
    ({"id_certificato": None}, "quarantined", "missing_certificate_identifier"),
    ({"data_invio_file": None}, "quarantined", "invalid_submission_date"),
    ({"data_scadenza": "not a date"}, "quarantined", "invalid_expiry_date"),
    ({"data_scadenza": stamp("2024-01-01T00:00:00+00:00")}, "quarantined", "expiry_before_submission"),
])
def test_ape_exclusion_and_quarantine_reasons_preserve_raw(change, eligibility, reason):
    source = ape(**change)
    fetch, _ = ape_fetch([source])
    records, coverage, issues = sources.parse_ape(fetch, registry(), date(2026, 12, 2))
    assert records[0]["eligibility"] == eligibility and reason in records[0]["eligibility_reasons"]
    assert all(records[0][key] == value for key, value in source.items())
    assert coverage[0]["eligible_records"] == coverage[0]["class_G"] == 0
    assert coverage[0]["coverage_state"] == "no_eligible_certificates"
    assert any("no_eligible_certificates" in issue for issue in issues)


def test_ape_utc_epoch_to_rome_date_ignores_serialization_suffix():
    submitted = stamp("2026-01-01T23:30:00+00:00")
    fetch, _ = ape_fetch([ape(data_invio_file=submitted, data_scadenza=submitted)])
    records, _, _ = sources.parse_ape(fetch, registry(), date(2026, 1, 2))
    assert records[0]["submission_date"] == records[0]["expiry_date"] == "2026-01-02"
    assert records[0]["eligibility"] == "eligible"


def test_gas_preserves_all_fields_and_distinguishes_zero_unknown_missing_invalid():
    source = gas_row(domesticosm3="0", terziariosm3="-1", industriasm3="", autotrazionesm3="-2")
    calls = []

    def fetch(url):
        calls.append(url)
        return csv_bytes([source])

    records, coverage, issues = sources.parse_gas(fetch, registry(), [2025, 2024])
    assert calls == [sources.GAS_ENDPOINT] and len(records) == len(coverage) == 54
    row = next(row for row in records if row["istat"] == "001001" and row["anno"] == "2025")
    assert all(row[key] == value for key, value in source.items())
    assert row["domesticosm3_value"] == 0 and row["domesticosm3_state"] == "source_zero"
    assert row["terziariosm3_value"] is None and row["terziariosm3_state"] == "unknown"
    assert row["industriasm3_value"] is None and row["industriasm3_state"] == "missing"
    assert row["autotrazionesm3_value"] is None and row["autotrazionesm3_state"] == "invalid"
    assert row["totale_value"] == 1 and row["totale_state"] == "observed"
    assert row["data_aggiornamento_state"] == "observed"
    assert any("unknown_integer" in issue for issue in issues)
    assert any("missing_integer" in issue for issue in issues)
    assert any("invalid_integer" in issue for issue in issues)
    missing = records[0]
    assert missing["coverage_state"] == "missing_source_row" and missing["domesticosm3_value"] is None
    assert missing["domesticosm3_state"] == "missing_source_row"
    assert all(not isinstance(value, (dict, list)) for row in records + coverage for value in row.values())


@pytest.mark.parametrize("value,state", [("", "missing"), ("-1", "unknown"), ("0", "source_zero"),
                                        ("125", "observed"), ("-7", "invalid"), ("1.5", "invalid"),
                                        ("NaN", "invalid"), (" 2", "invalid")])
def test_gas_numeric_contract(value, state):
    records, _, _ = sources.parse_gas(lambda url: csv_bytes([gas_row(totale=value)]), registry(), [2025])
    assert records[0]["totale_state"] == state
    assert records[0]["totale"] == value


@pytest.mark.parametrize("payload,match", [
    (b'anno;anno\n2025;2025\n', "schema"),
    (csv_bytes([gas_row()]).replace(b';data_aggiornamento', b';unexpected'), "schema"),
    (csv_bytes([gas_row(), gas_row()]), "Duplicate gas"),
    (csv_bytes([gas_row(comune="WRONG TOWN")]), "code/name mismatch"),
    (csv_bytes([gas_row(istat="999999")]), "code/name mismatch"),
    (csv_bytes([gas_row(istat="1001")]), "identity"),
    (csv_bytes([gas_row(anno="20x5")]), "identity"),
    (csv_bytes([gas_row()]) + b'2025;001001\n', "Malformed"),
    (csv_bytes([gas_row()]).replace(b'2026-11-30T00:00:00.000Z\n', b'2026-11-30T00:00:00.000Z;EXTRA\n'), "Malformed"),
])
def test_gas_structural_errors_are_fatal(payload, match):
    with pytest.raises(ValueError, match=match):
        sources.parse_gas(lambda url: payload, registry(), [2025])


@pytest.mark.parametrize("timestamp", ["", "not date", "2026-11-30", "2026-11-30T00:00:00"])
def test_gas_bad_update_timestamp_is_preserved_and_flagged(timestamp):
    records, _, issues = sources.parse_gas(lambda url: csv_bytes([gas_row(data_aggiornamento=timestamp)]),
                                          registry(), [2025])
    assert records[0]["data_aggiornamento"] == timestamp
    assert records[0]["data_aggiornamento_state"] in {"missing", "invalid"}
    assert any("data_aggiornamento" in issue for issue in issues)


@pytest.mark.parametrize("years", [[], [2025, 2025], [True], ["2025"], [0]])
def test_invalid_year_requests_fail_before_retrieval(years):
    def unexpected(url):
        raise AssertionError("must not fetch")
    with pytest.raises(ValueError, match="years"):
        sources.parse_gas(unexpected, registry(), years)


def test_normalized_aliases_and_registry_integrity():
    assert sources.normalize_name("Cuorgnè") == sources.normalize_name("CUORGNE'")
    assert sources.normalize_name("Pont Canavese") == sources.normalize_name("PONT-CANAVESE")
    towns = registry()
    towns[1]["municipality"] = "CUORGNE'"
    with pytest.raises(ValueError, match="duplicate municipality"):
        sources.parse_gas(lambda url: b"", towns, [2025])
