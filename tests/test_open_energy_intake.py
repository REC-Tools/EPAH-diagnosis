"""Synthetic, offline acquisition receipts and independent replay regressions."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request

import pytest

from epah_diagnosis import open_energy_intake as intake
from epah_diagnosis import open_energy_sources as sources


CLOCK = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
METADATA_URL = "https://api.smartdatanet.it/metadataapi/api/v02/detail/"


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def metadata(source):
    code = intake.SOURCE_CODES[source]
    return {
        "dataset": {"code": code, "datasetId": int(code.rsplit("_", 1)[1])},
        "visibility": "public", "license": "CC BY 4.0", "opendata": {"isOpendata": True},
        "components": [{"name": field} for field in sorted(intake.FIELDS[source] - {"internalId"})],
    }


@pytest.fixture
def registry(tmp_path):
    rows = [{"municipality": f"SYNTHETIC COMUNE {index:02d}", "istat_code": f"001{index:03d}"}
            for index in range(1, 28)]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["municipality", "istat_code"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path = tmp_path / "synthetic-registry.csv"
    path.write_bytes(stream.getvalue().encode("utf-8"))
    return path, rows


def source_bytes(source, municipalities, *, gas_states=False):
    if source == "ape":
        records = [{
            "internalId": f"{index:024x}", "id_certificato": f"SYNTHETIC-{index}",
            "desc_comune": row["municipality"], "codice_comune_catastale": f"A{index:03d}",
            "flg_residenziale": "S", "classe_energetica": "G", "flg_attivo": 1,
            "data_invio_file": "/Date(1735686000000+0120)/",
            "data_scadenza": "/Date(2051218800000+0120)/",
        } for index, row in enumerate(municipalities, 1)]
        return encoded({"d": {"__count": str(len(records)), "results": records}})
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=sources.GAS_FIELDS, delimiter=";", lineterminator="\n")
    writer.writeheader()
    for index, row in enumerate(municipalities):
        record = {field: "" for field in sources.GAS_FIELDS}
        record.update(anno="2025", istat=row["istat_code"], comune=row["municipality"],
                      citygatesnam="SI", data_aggiornamento="2026-11-30T00:00:00.000Z")
        record.update({field: "1" for field in sources.GAS_NUMERIC})
        record["domesticosm3"] = ("0", "-1", "")[index % 3] if gas_states else "0"
        writer.writerow(record)
    return stream.getvalue().encode("utf-8")


def acquisition(tmp_path, registry, source="gas", *, absent_last=False, gas_states=False):
    registry_path, municipalities = registry
    payload = source_bytes(source, municipalities[:-1] if absent_last else municipalities, gas_states=gas_states)
    calls = []

    def fetch(url):
        calls.append(url)
        if url == METADATA_URL + intake.SOURCE_CODES[source]:
            return encoded(metadata(source))
        assert url.startswith("https://api.smartdatanet.it/api/" + intake.SOURCE_CODES[source] + "/")
        return payload

    destination = tmp_path / f"synthetic-{source}-review"
    result = intake.acquire(source, registry_path, destination,
                            years=[2025] if source == "gas" else None, fetch=fetch, now=CLOCK)
    return destination, result, calls


def load_manifest(run):
    return json.loads((run / "run.json").read_bytes())


def save_manifest(run, manifest):
    (run / "run.json").write_bytes(encoded(manifest))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_table(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"), newline="")))


@pytest.mark.parametrize("source", ["ape", "gas"])
def test_real_adapters_produce_hashed_evidence_and_offline_replay(tmp_path, registry, monkeypatch, source):
    run, result, calls = acquisition(tmp_path, registry, source)
    assert result == 0 and len(calls) == 2
    manifest = load_manifest(run)
    assert manifest["phase"] == "ready_for_source_review"
    assert manifest["status"] == "technical_draft_do_not_publish"
    assert manifest["scientific_approval"] is manifest["canonical_modified"] is False
    assert manifest["acquired_at"] == "2026-12-01T23:30:00+00:00"
    assert manifest["as_of"] == "2026-12-02"  # Italy's date differs from UTC here.
    assert (run / "registry.csv").read_bytes() == registry[0].read_bytes()
    assert manifest["registry_sha256"] == sha(registry[0].read_bytes())
    for request in manifest["requests"]:
        raw = (run / request["path"]).read_bytes()
        assert request["sha256"] == sha(raw) and request["bytes"] == len(raw)
    for name, checksum in manifest["outputs"].items():
        assert sha((run / name).read_bytes()) == checksum
    assert len(read_table(run / "records.csv")) == len(read_table(run / "coverage.csv")) == 27
    before = {path.relative_to(run).as_posix(): path.read_bytes() for path in run.rglob("*") if path.is_file()}

    def no_network(*args, **kwargs):
        pytest.fail("Offline audit must never acquire a live response")

    monkeypatch.setattr(intake, "fetch_public", no_network)
    assert intake.audit(run) == 0
    assert before == {path.relative_to(run).as_posix(): path.read_bytes() for path in run.rglob("*") if path.is_file()}


def test_gas_csv_preserves_unknown_missing_and_verified_zero(tmp_path, registry):
    run, result, _ = acquisition(tmp_path, registry, gas_states=True)
    assert result == 2  # Unknown or missing source cells require review, unlike zero.
    records = read_table(run / "records.csv")
    assert records[0]["domesticosm3_value"] == "0" and records[0]["domesticosm3_state"] == "source_zero"
    assert records[1]["domesticosm3_value"] == "" and records[1]["domesticosm3_state"] == "unknown"
    assert records[2]["domesticosm3_value"] == "" and records[2]["domesticosm3_state"] == "missing"
    assert records[1]["domesticosm3"] == "'-1"  # Literal source text, safe when opened in a spreadsheet.
    assert b";-1;" in (run / "raw/00001.response").read_bytes()


@pytest.mark.parametrize("source", ["ape", "gas"])
def test_source_gaps_are_incomplete_but_remain_auditable(tmp_path, registry, source):
    run, result, _ = acquisition(tmp_path, registry, source, absent_last=True)
    assert result == 2 and load_manifest(run)["phase"] == "incomplete_source_review"
    qa = json.loads((run / "qa.json").read_bytes())
    assert qa["complete"] is False and qa["issues"]
    coverage = read_table(run / "coverage.csv")
    assert coverage[-1]["coverage_state"] in {"source_absent", "missing_source_row"}
    assert intake.audit(run) == 0


def test_empty_ape_result_is_explicit_incomplete_coverage_not_a_transport_failure(tmp_path, registry):
    destination = tmp_path / "empty-ape-review"

    def fetch(url):
        return (encoded(metadata("ape")) if url == METADATA_URL + intake.SOURCE_CODES["ape"]
                else encoded({"d": {"__count": "0", "results": []}}))

    assert intake.acquire("ape", registry[0], destination, now=CLOCK, fetch=fetch) == 2
    assert load_manifest(destination)["phase"] == "incomplete_source_review"
    assert read_table(destination / "records.csv") == []
    coverage = read_table(destination / "coverage.csv")
    assert len(coverage) == 27 and {row["coverage_state"] for row in coverage} == {"source_absent"}
    assert intake.audit(destination) == 0


@pytest.mark.parametrize("name", ["records.csv", "coverage.csv", "qa.json"])
def test_rehashed_output_tampering_is_rejected_by_semantic_replay(tmp_path, registry, name):
    run, _, _ = acquisition(tmp_path, registry)
    path = run / name
    if name == "qa.json":
        document = json.loads(path.read_bytes())
        document["limitations"] = []
        path.write_bytes(encoded(document))
    else:
        rows = read_table(path)
        rows[0]["municipality"] = "TAMPERED SYNTHETIC NAME"
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        path.write_bytes(stream.getvalue().encode("utf-8"))
    manifest = load_manifest(run)
    manifest["outputs"][name] = sha(path.read_bytes())
    save_manifest(run, manifest)
    with pytest.raises(ValueError, match="Offline replay differs"):
        intake.audit(run)


@pytest.mark.parametrize("field,value", [
    ("phase", "running"), ("status", "published"), ("scientific_approval", True),
    ("canonical_modified", True), ("as_of", "2025-01-01"),
    ("acquired_at", "2026-12-01T23:30:00"),
])
def test_audit_rejects_altered_completion_safeguards_and_clock(tmp_path, registry, field, value):
    run, _, _ = acquisition(tmp_path, registry)
    manifest = load_manifest(run)
    manifest[field] = value
    save_manifest(run, manifest)
    with pytest.raises(ValueError):
        intake.audit(run)


def test_rehashed_raw_change_cannot_hide_semantic_difference(tmp_path, registry):
    run, _, _ = acquisition(tmp_path, registry)
    manifest = load_manifest(run)
    request = manifest["requests"][1]
    path = run / request["path"]
    raw = path.read_bytes().replace(b";0;1;1;1;1;1;", b";9;1;1;1;1;1;", 1)
    assert raw != path.read_bytes()
    path.write_bytes(raw)
    request.update(sha256=sha(raw), bytes=len(raw))
    save_manifest(run, manifest)
    with pytest.raises(ValueError, match="Offline replay differs"):
        intake.audit(run)


def test_no_overwrite_before_any_source_request(tmp_path, registry):
    destination = tmp_path / "prior-evidence"
    destination.mkdir()
    marker = destination / "keep.txt"
    marker.write_bytes(b"prior evidence")
    with pytest.raises(FileExistsError):
        intake.acquire("gas", registry[0], destination, years=[2025], now=CLOCK,
                       fetch=lambda url: pytest.fail("Existing destination must be refused before downloading"))
    assert list(destination.iterdir()) == [marker] and marker.read_bytes() == b"prior evidence"


@pytest.mark.parametrize("change", [
    lambda value: value.update(visibility="private"),
    lambda value: value.update(license="unknown"),
    lambda value: value["dataset"].update(code=intake.SOURCE_CODES["ape"]),
    lambda value: value["opendata"].update(isOpendata=False),
    lambda value: value["components"].pop(),
])
def test_unexpected_identity_licence_or_schema_blocks_before_data_request(tmp_path, registry, change):
    destination = tmp_path / "metadata-blocked"
    document = metadata("gas")
    change(document)
    calls = []

    def fetch(url):
        calls.append(url)
        return encoded(document)

    with pytest.raises(ValueError):
        intake.acquire("gas", registry[0], destination, years=[2025], now=CLOCK, fetch=fetch)
    manifest = load_manifest(destination)
    assert manifest["phase"] == "blocked" and len(calls) == len(manifest["requests"]) == 1
    assert not (destination / "records.csv").exists()


@pytest.mark.parametrize("failure,phase", [(ValueError, "blocked"), (KeyboardInterrupt, "interrupted")])
def test_failed_download_keeps_prior_response_and_terminal_receipt(tmp_path, registry, failure, phase):
    destination = tmp_path / "interrupted-review"
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 1:
            return encoded(metadata("gas"))
        raise failure("synthetic sensitive text must not enter the receipt")

    with pytest.raises(failure):
        intake.acquire("gas", registry[0], destination, years=[2025], now=CLOCK, fetch=fetch)
    manifest = load_manifest(destination)
    assert manifest["phase"] == phase and manifest["error_type"] == failure.__name__
    assert len(manifest["requests"]) == 1 and manifest["outputs"] == {}
    assert (destination / "raw/00000.response").is_file()
    assert b"sensitive" not in (destination / "run.json").read_bytes()
    with pytest.raises(ValueError, match="completed"):
        intake.audit(destination)


@pytest.mark.parametrize("source,years", [("gas", None), ("gas", [2025, 2025]), ("gas", [True]),
                                         ("gas", [2027]), ("ape", [2025])])
def test_invalid_year_contracts_fail_before_writing(tmp_path, registry, source, years):
    destination = tmp_path / "not-started"
    with pytest.raises(ValueError):
        intake.acquire(source, registry[0], destination, years=years, now=CLOCK,
                       fetch=lambda url: pytest.fail("Invalid request must not download"))
    assert not destination.exists()


@pytest.mark.parametrize("mutation", ["missing_row", "duplicate_code", "duplicate_name", "invalid_code", "unicode_code", "missing_name", "extra_cell"])
def test_registry_identity_is_validated_before_writing(tmp_path, registry, mutation):
    path, rows = registry
    if mutation == "missing_row":
        rows.pop()
    elif mutation == "duplicate_code":
        rows[-1]["istat_code"] = rows[0]["istat_code"]
    elif mutation == "duplicate_name":
        rows[-1]["municipality"] = rows[0]["municipality"].lower()
    elif mutation == "invalid_code":
        rows[-1]["istat_code"] = "1001"
    elif mutation == "unicode_code":
        rows[-1]["istat_code"] = "٠٠١٠٢٧"
    elif mutation == "missing_name":
        rows[-1]["municipality"] = "   "
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["municipality", "istat_code"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode("utf-8")
    if mutation == "extra_cell":
        raw = raw.replace(b"SYNTHETIC COMUNE 01,001001\n", b"SYNTHETIC COMUNE 01,001001,extra\n")
    path.write_bytes(raw)
    destination = tmp_path / "not-started"
    with pytest.raises(ValueError):
        intake.acquire("gas", path, destination, years=[2025], now=CLOCK,
                       fetch=lambda url: pytest.fail("Invalid registry must not download"))
    assert not destination.exists()


@pytest.mark.parametrize("document", [[], None, {"schema_version": 1, "phase": "ready_for_source_review", "requests": [None]}])
def test_cli_blocks_malformed_receipt_shapes_without_traceback(tmp_path, capsys, document):
    run = tmp_path / "bad-receipt"
    run.mkdir()
    save_manifest(run, document)
    args = SimpleNamespace(sources_command="audit-open", run=run)
    assert intake.run_cli(args) == 2
    assert "blocked" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("arguments,expected", [
    (["sources", "acquire", "gas", "--years", "2024", "2025", "--out-dir", "work/synthetic"], "acquire"),
    (["sources", "audit-open", "--run", "work/synthetic"], "audit-open"),
])
def test_unified_cli_delegates_to_source_service(monkeypatch, arguments, expected):
    from epah_diagnosis import workflow_cli
    calls = []
    monkeypatch.setattr(intake, "run_cli", lambda args: calls.append(args) or 2)
    assert workflow_cli.main(arguments) == 2
    assert len(calls) == 1 and calls[0].sources_command == expected
    if expected == "acquire":
        assert calls[0].source == "gas" and calls[0].years == [2024, 2025]
        assert calls[0].out_dir == Path("work/synthetic")


def test_source_cli_returns_interrupted_exit_code_without_claiming_success(monkeypatch, tmp_path, capsys):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(intake, "acquire", interrupted)
    args = SimpleNamespace(sources_command="acquire", source="gas", years=[2025],
                           registry=tmp_path / "registry.csv", out_dir=tmp_path / "review")
    assert intake.run_cli(args) == 130
    assert "interrupted" in capsys.readouterr().out.lower()


class Response:
    def __init__(self, raw, *, status=200, length=None):
        self.raw, self.status = raw, status
        self.headers = {} if length is None else {"Content-Length": str(length)}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size):
        return self.raw[:size]


def mock_http(monkeypatch, response):
    calls = []

    def open_request(request, timeout):
        calls.append((request, timeout))
        return response

    monkeypatch.setattr(intake, "build_opener", lambda *handlers: SimpleNamespace(open=open_request))
    return calls


def test_public_transport_is_anonymous_and_retains_exact_bytes(monkeypatch):
    raw = b'{"synthetic": true}\r\n'
    calls = mock_http(monkeypatch, Response(raw, length=len(raw)))
    assert intake.fetch_public(sources.GAS_ENDPOINT) == raw
    request, timeout = calls[0]
    assert request.full_url == sources.GAS_ENDPOINT and timeout == 60
    assert request.get_header("Authorization") is None
    assert request.get_header("Accept-encoding") == "identity"


@pytest.mark.parametrize("raw,status,length", [
    (b"{}", 503, None), (b"{}", 200, 3), (b"{}", 200, -1),
    (b"", 200, 0), (b" \n<html>error</html>", 200, None),
    (b"<!DOCTYPE HTML><body>error", 200, None),
])
def test_public_transport_rejects_error_html_and_truncated_bodies(monkeypatch, raw, status, length):
    mock_http(monkeypatch, Response(raw, status=status, length=length))
    with pytest.raises(ValueError):
        intake.fetch_public(sources.GAS_ENDPOINT)


def test_public_transport_bounds_stream_even_without_content_length(monkeypatch):
    monkeypatch.setattr(intake, "MAX_BYTES", 8)
    mock_http(monkeypatch, Response(b"123456789"))
    with pytest.raises(ValueError, match="size limit"):
        intake.fetch_public(sources.GAS_ENDPOINT)


@pytest.mark.parametrize("url", [
    "http://api.smartdatanet.it/api/" + intake.SOURCE_CODES["gas"] + "/download",
    "https://example.com/api/" + intake.SOURCE_CODES["gas"] + "/download",
    "https://api.smartdatanet.it/api/unrelated/download",
    "https://user:password@api.smartdatanet.it/api/" + intake.SOURCE_CODES["gas"] + "/download",
    sources.GAS_ENDPOINT + "#fragment",
])
def test_official_transport_and_redirects_refuse_unapproved_urls(monkeypatch, url):
    monkeypatch.setattr(intake, "build_opener", lambda *args: pytest.fail("Reject URL before opening a connection"))
    with pytest.raises(ValueError):
        intake.fetch_public(url)
    with pytest.raises(ValueError):
        intake._Redirects().redirect_request(Request(sources.GAS_ENDPOINT), None, 302, "Found", {}, url)
