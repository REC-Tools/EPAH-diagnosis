"""Anonymous open-source acquisition, immutable evidence and offline replay.

These are source review packages, never canonical indicators or approvals.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from http.client import HTTPException
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from .csv_cells import spreadsheet_safe_cell

HOST = "api.smartdatanet.it"
STATUS = "technical_draft_do_not_publish"
MAX_BYTES = 64 * 1024 * 1024
SOURCE_CODES = {"ape": "Sicee_v_datigen_energetici_v2_8407", "gas": "Gan_vista_compl_comune_13662"}
FIELDS = {
    "ape": {"internalId", "id_certificato", "desc_comune", "codice_comune_catastale",
            "flg_residenziale", "classe_energetica", "flg_attivo", "data_invio_file", "data_scadenza"},
    "gas": {"anno", "istat", "comune", "citygatesnam", "denomdistrib1", "denomdistrib2",
            "denomdistrib3", "domesticosm3", "terziariosm3", "industriasm3",
            "autotrazionesm3", "totale_civile", "totale", "data_aggiornamento"},
}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def strict_json(raw):
    def reject(value):
        raise ValueError(f"Invalid JSON constant: {value}")
    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=reject)


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _allowed_url(url):
    parsed = urlsplit(url)
    prefixes = ("/api/" + code + "/" for code in SOURCE_CODES.values())
    metadata = tuple("/metadataapi/api/v02/detail/" + code for code in SOURCE_CODES.values())
    if (parsed.scheme != "https" or parsed.hostname != HOST or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment
            or not (parsed.path in metadata or any(parsed.path.startswith(p) for p in prefixes))):
        raise ValueError("Source URL is outside the anonymous API allowlist")


class _Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _allowed_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public(url):
    """Bound every response and disallow redirects outside the public source API."""
    _allowed_url(url)
    request = Request(url, headers={"User-Agent": "EPAH-diagnosis/source-review", "Accept-Encoding": "identity"})
    with build_opener(_Redirects()).open(request, timeout=60) as response:
        if response.status != 200:
            raise ValueError(f"API returned HTTP {response.status}")
        length = response.headers.get("Content-Length")
        expected = int(length) if length is not None else None
        if expected is not None and not 0 <= expected <= MAX_BYTES:
            raise ValueError("API response exceeds size limit")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES or (expected is not None and len(raw) != expected):
            raise ValueError("API response is truncated or exceeds size limit")
        if not raw or raw.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise ValueError("API returned an empty response or HTML")
        return raw


def read_registry(raw):
    from .open_energy_sources import normalize_name
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("Missing or duplicate registry headers")
    if not {"municipality", "istat_code"} <= set(reader.fieldnames):
        raise ValueError("Registry requires municipality and istat_code")
    rows = list(reader)
    if len(rows) != 27:
        raise ValueError("Registry must contain exactly 27 municipalities")
    codes, names = set(), set()
    for row in rows:
        code, name = row.get("istat_code"), row.get("municipality")
        if (None in row or any(value is None for value in row.values())
                or not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code)):
            raise ValueError("Invalid registry row or six-digit ISTAT code")
        if not isinstance(name, str) or not normalize_name(name):
            raise ValueError("Missing municipality name")
        normalized = normalize_name(name)
        if code in codes or normalized in names:
            raise ValueError("Duplicate municipality code or normalized name")
        codes.add(code)
        names.add(normalized)
    return [{"municipality": row["municipality"], "istat_code": row["istat_code"]} for row in rows]


def _metadata(raw, source):
    value = strict_json(raw)
    if not isinstance(value, dict):
        raise ValueError("Metadata must be an object")
    dataset = value.get("dataset", {})
    if (not isinstance(dataset, dict) or dataset.get("code") != SOURCE_CODES[source]
            or str(dataset.get("datasetId")) != SOURCE_CODES[source].rsplit("_", 1)[1]
            or value.get("visibility") != "public" or value.get("license") != "CC BY 4.0"
            or not isinstance(value.get("opendata"), dict)
            or value["opendata"].get("isOpendata") is not True):
        raise ValueError("Unexpected source identity, public access or licence")
    components = value.get("components")
    if not isinstance(components, list) or not all(isinstance(item, dict) for item in components):
        raise ValueError("Missing source schema")
    names = [item.get("name") for item in components]
    if any(not isinstance(name, str) for name in names) or len(names) != len(set(names)):
        raise ValueError("Invalid or duplicated metadata fields")
    # internalId is the OData entity key, not a component in the catalogue.
    if not (FIELDS[source] - {"internalId"}) <= set(names):
        raise ValueError("Required source schema fields have changed")


def _csv_bytes(rows, empty_fields=None):
    if not rows and not empty_fields:
        raise ValueError("Empty review table requires an explicit schema")
    fields = list(rows[0]) if rows else list(empty_fields)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if set(row) != set(fields):
            raise ValueError("Inconsistent review table schema")
        writer.writerow({key: spreadsheet_safe_cell(value) if isinstance(value, str) else value
                         for key, value in row.items()})
    return stream.getvalue().encode("utf-8")


def _receipt(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(_json_bytes(value))
    os.replace(temporary, path)


def _new_destination(destination):
    destination = Path(destination).absolute()
    root = Path(__file__).resolve().parents[2]
    protected = [root / name for name in ("data", "config", "outputs", "docs/releases", ".git")]
    resolved = destination.resolve()
    if any(resolved == item or item in resolved.parents for item in protected):
        raise ValueError("Choose a new working directory outside protected repository paths")
    if any(parent.is_symlink() for parent in (destination, *destination.parents)):
        raise ValueError("Acquisition destination cannot traverse symbolic links")
    destination.mkdir(parents=True, exist_ok=False)
    return destination


def acquire(source, registry, out_dir, *, years=None, fetch=None, now=None):
    """Write new evidence only. Incomplete source data returns 2, never success."""
    from .open_energy_sources import APE_FIELDS, parse_ape, parse_gas
    if source not in SOURCE_CODES:
        raise ValueError("Unknown open source")
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("Acquisition clock must include a timezone")
    clock = clock.astimezone(timezone.utc)
    as_of = clock.astimezone(ZoneInfo("Europe/Rome")).date()
    years = list(years or [])
    if source == "gas" and (not years or len(years) != len(set(years))
                            or any(type(year) is not int or not 1900 <= year <= as_of.year for year in years)):
        raise ValueError("Gas requires distinct explicit reference years between 1900 and the current year")
    if source == "ape" and years:
        raise ValueError("APE is a current snapshot; historical years are unsupported")
    registry_raw = Path(registry).read_bytes()
    municipalities = read_registry(registry_raw)
    destination = _new_destination(out_dir)
    (destination / "raw").mkdir()
    (destination / "registry.csv").write_bytes(registry_raw)
    manifest = {"schema_version": 1, "source": source, "status": STATUS,
                "scientific_approval": False, "canonical_modified": False,
                "acquired_at": clock.isoformat(), "as_of": as_of.isoformat(), "years": years,
                "registry_sha256": _sha(registry_raw), "phase": "running", "requests": [], "outputs": {}}
    receipt = destination / "run.json"
    _receipt(receipt, manifest)
    actual_fetch = fetch or fetch_public

    def capture(url):
        _allowed_url(url)
        raw = actual_fetch(url)
        if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
            raise ValueError("Invalid or oversized API response")
        name = f"raw/{len(manifest['requests']):05d}.response"
        (destination / name).write_bytes(raw)
        manifest["requests"].append({"url": url, "path": name, "sha256": _sha(raw), "bytes": len(raw)})
        _receipt(receipt, manifest)
        return raw

    try:
        _metadata(capture("https://" + HOST + "/metadataapi/api/v02/detail/" + SOURCE_CODES[source]), source)
        records, coverage, issues = (parse_ape(capture, municipalities, as_of) if source == "ape"
                                     else parse_gas(capture, municipalities, years))
        qa = {"status": STATUS, "source": source, "as_of": as_of.isoformat(),
              "years": years, "records": len(records), "coverage_rows": len(coverage),
              "issues": sorted(set(issues)), "complete": not issues,
              "scientific_approval": False, "canonical_modified": False,
              "limitations": (["Certificates are not unique buildings or households.",
                               "Current active flags cannot reconstruct historical snapshots."] if source == "ape" else
                              ["Unit review pending: field aliases and dataset description differ.",
                               "Sector allocation is estimated by the producer.",
                               "Source zero does not establish absence of network or households."])}
        empty_ape = (*APE_FIELDS, "municipality_code", "municipality", "as_of", "submission_date",
                     "expiry_date", "eligibility", "eligibility_reasons")
        products = {"records.csv": _csv_bytes(records, empty_ape if source == "ape" else None), "coverage.csv": _csv_bytes(coverage),
                    "qa.json": _json_bytes(qa)}
        for name, raw in products.items():
            (destination / name).write_bytes(raw)
            manifest["outputs"][name] = _sha(raw)
        manifest["phase"] = "incomplete_source_review" if issues else "ready_for_source_review"
        _receipt(receipt, manifest)
        return 2 if issues else 0
    except BaseException as exc:
        manifest["phase"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "blocked"
        # Do not echo URLs, response content, machine paths or credentials into receipts.
        manifest["error_type"] = type(exc).__name__
        _receipt(receipt, manifest)
        raise


def audit(run):
    """Verify hashes AND replay transformations from archived responses offline."""
    run = Path(run)
    if run.is_symlink() or any(parent.is_symlink() for parent in run.parents):
        raise ValueError("Audit cannot traverse symbolic links")
    if any(path.is_symlink() for path in run.rglob("*")):
        raise ValueError("Run cannot contain symbolic links")
    manifest = strict_json((run / "run.json").read_bytes())
    if not isinstance(manifest, dict):
        raise ValueError("Run receipt must be an object")
    if manifest.get("schema_version") != 1 or manifest.get("phase") not in {
            "ready_for_source_review", "incomplete_source_review"}:
        raise ValueError("Run is not a completed source review")
    expected_names = {"run.json", "registry.csv", "records.csv", "coverage.csv", "qa.json"}
    requests = manifest.get("requests")
    if not isinstance(requests, list) or not requests or len(requests) > 102:
        raise ValueError("Invalid request manifest")
    archived = []
    for i, request in enumerate(requests):
        name = f"raw/{i:05d}.response"
        if not isinstance(request, dict) or request.get("path") != name:
            raise ValueError("Invalid raw response path")
        expected_names.add(name)
        path = run / name
        if path.is_symlink():
            raise ValueError("Raw response cannot be a symbolic link")
        raw = path.read_bytes()
        if _sha(raw) != request.get("sha256") or len(raw) != request.get("bytes"):
            raise ValueError("Archived response checksum mismatch")
        archived.append((request.get("url"), raw))
    found = {path.relative_to(run).as_posix() for path in run.rglob("*") if path.is_file()}
    if found != expected_names:
        raise ValueError("Run contains missing or undeclared evidence files")
    if _sha((run / "registry.csv").read_bytes()) != manifest.get("registry_sha256"):
        raise ValueError("Registry checksum mismatch")
    outputs = manifest.get("outputs")
    if not isinstance(outputs, dict) or set(outputs) != {"records.csv", "coverage.csv", "qa.json"}:
        raise ValueError("Invalid output manifest")
    for name, checksum in outputs.items():
        if _sha((run / name).read_bytes()) != checksum:
            raise ValueError("Review output checksum mismatch")
    index = 0

    def replay(url):
        nonlocal index
        if index >= len(archived) or archived[index][0] != url:
            raise ValueError("Archived requests do not match the acquisition plan")
        raw = archived[index][1]
        index += 1
        return raw

    with tempfile.TemporaryDirectory(prefix="epah-open-replay-") as temporary:
        replay_dir = Path(temporary) / "review"
        acquire(manifest["source"], run / "registry.csv", replay_dir, years=manifest["years"],
                now=datetime.fromisoformat(manifest["acquired_at"]), fetch=replay)
        rebuilt = strict_json((replay_dir / "run.json").read_bytes())
        for name in outputs:
            if (run / name).read_bytes() != (replay_dir / name).read_bytes():
                raise ValueError("Offline replay differs from saved review outputs: edited files, or a run "
                                 "acquired with earlier rules (APE before 2026-12-30). Acquire it again")
        if index != len(archived) or rebuilt != manifest:
            raise ValueError("Offline replay differs from the acquisition receipt")
    return 0


def run_cli(args):
    try:
        result = (audit(args.run) if args.sources_command == "audit-open" else
                  acquire(args.source, args.registry, args.out_dir, years=args.years))
        print("Offline verification passed." if args.sources_command == "audit-open" else
              "Source review saved. " + ("Missing data require review." if result else "Technical checks passed; scientific review remains required."))
        return result
    except KeyboardInterrupt:
        print("Acquisition interrupted; saved evidence retained.")
        return 130
    except (ValueError, OSError, KeyError, TypeError, HTTPException, csv.Error) as exc:
        print(f"Open-source operation blocked ({type(exc).__name__}): {exc}")
        return 2
