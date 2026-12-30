"""Pure, bounded adapters for public Piemonte APE and municipal gas sources.

The caller supplies retrieval and preserves every response. These adapters do
not acquire credentials, approve sources, estimate buildings, or update data.
APE eligibility describes the current source snapshot at a declared date; it
cannot reconstruct historical active/inactive states or certify deduplication
by building. Gas unknowns and absent rows never become consumption zeroes.
"""
from __future__ import annotations

from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
import io
import json
import re
import unicodedata
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

APE_CODE = "Sicee_v_datigen_energetici_v2_8407"
GAS_CODE = "Gan_vista_compl_comune_13662"
APE_FIELDS = (
    "internalId", "id_certificato", "desc_comune", "codice_comune_catastale",
    "flg_residenziale", "classe_energetica", "flg_attivo", "data_invio_file", "data_scadenza",
)
GAS_FIELDS = (
    "anno", "istat", "comune", "citygatesnam", "denomdistrib1", "denomdistrib2", "denomdistrib3",
    "domesticosm3", "terziariosm3", "industriasm3", "autotrazionesm3", "totale_civile", "totale",
    "data_aggiornamento",
)
GAS_NUMERIC = GAS_FIELDS[7:13]
REQUIRED_FIELDS = {"ape": set(APE_FIELDS), "gas": set(GAS_FIELDS)}
ENERGY_CLASSES = ("A4", "A3", "A2", "A1", "B", "C", "D", "E", "F", "G")
CADASTRAL = {  # official cadastral code -> ISTAT code of the 27 Comuni
    "A221": "001007", "B003": "001029", "B510": "001288", "B605": "001052", "C133": "001066", "C241": "001067",
    "C505": "001073", "C629": "001079", "C711": "001084", "C867": "001091", "D208": "001098", "D725": "001107",
    "D781": "001108", "E301": "001121", "E566": "001133", "E635": "001134", "F906": "001165", "G477": "001187",
    "G826": "001199", "G988": "001206", "G997": "001207", "H270": "001212", "H338": "001216", "H539": "001224",
    "H804": "001238", "I886": "001267", "L644": "001287",
}
APE_PAGE_SIZE = 1000
MAX_APE_PAGES = 100
APE_ENDPOINT = f"https://api.smartdatanet.it/api/{APE_CODE}/DataEntities"
GAS_ENDPOINT = f"https://api.smartdatanet.it/api/{GAS_CODE}/download/13662/all"


def _normal(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isalnum())


def normalize_name(value: str) -> str:
    """Normalize declared municipal name variants without inferring identity."""
    if not isinstance(value, str):
        raise ValueError("Municipal name must be a string")
    return _normal(value)


def _registry(municipalities: list[dict]) -> tuple[dict, dict]:
    if not isinstance(municipalities, list) or len(municipalities) != 27:
        raise ValueError("Exactly 27 municipalities are required")
    by_code, by_name = {}, {}
    for row in municipalities:
        if not isinstance(row, dict):
            raise ValueError("Invalid municipality registry row")
        code, name = row.get("istat_code"), row.get("municipality")
        if (not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code)
                or not isinstance(name, str) or not name.strip() or not _normal(name)
                or code in by_code or _normal(name) in by_name):
            raise ValueError("Invalid or duplicate municipality identity")
        by_code[code] = name
        by_name[_normal(name)] = code
    return by_code, by_name


def _aliases(name: str) -> set[str]:
    upper = name.upper()
    ascii_name = "".join(c for c in unicodedata.normalize("NFKD", upper)
                         if not unicodedata.combining(c))
    aliases = {upper, ascii_name}
    if _normal(name) == "cuorgne":
        aliases.add("CUORGNE'")
    if _normal(name) == "pontcanavese":
        aliases.add("PONT-CANAVESE")
    return aliases


def _json(raw: bytes) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key in APE response")
            result[key] = value
        return result

    try:
        result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                            parse_constant=lambda value: (_ for _ in ()).throw(
                                ValueError("Nonfinite JSON value in APE response")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("APE response is not valid UTF-8 JSON") from exc
    if not isinstance(result, dict):
        raise ValueError("APE response must be a JSON object")
    return result


def _integer(value, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f"Invalid {label}")
    text = str(value)
    if not re.fullmatch(r"[0-9]+", text):
        raise ValueError(f"Invalid {label}")
    return int(text)


def _ape_date(value) -> date | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"/Date\((-?[0-9]+)(?:[+-][0-9]{4})?\)/", value)
    if not match:
        return None
    try:
        # The suffix is source serialization metadata, not an adjustment to the
        # UTC epoch. Italy's local date follows its actual historical timezone.
        instant = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(match[1]))
        return instant.astimezone(ZoneInfo("Europe/Rome")).date()
    except (ValueError, OverflowError):
        return None


def parse_ape(fetch, municipalities: list[dict], as_of: date) -> tuple[list[dict], list[dict], list[str]]:
    """Read all target certificates, including excluded and quarantined records.

    Strict count, shape, ordering and uniqueness checks fail closed on a changing
    or truncated OData traversal. Equal counts cannot prove a snapshot immutable;
    the caller must retain retrieval times, responses and source limitations.
    """
    by_code, by_name = _registry(municipalities)
    if type(as_of) is not date:
        raise ValueError("APE as_of must be a date")
    names = sorted({alias for name in by_code.values() for alias in _aliases(name)})
    filters = " or ".join("desc_comune eq '" + name.replace("'", "''") + "'" for name in names)
    rows, seen_ids, certificates, cadastral_codes = [], set(), set(), {}
    count, previous = None, None
    for page in range(MAX_APE_PAGES):
        skip = page * APE_PAGE_SIZE
        url = APE_ENDPOINT + "?" + urlencode({
            "$select": ",".join(APE_FIELDS), "$filter": filters,
            "$orderby": "internalId asc", "$top": APE_PAGE_SIZE, "$skip": skip,
            "$inlinecount": "allpages", "$format": "json",
        }, quote_via=quote)
        result = _json(fetch(url)).get("d")
        if not isinstance(result, dict) or not isinstance(result.get("results"), list):
            raise ValueError("APE response lacks OData d/results")
        observed_count = _integer(result.get("__count"), "APE __count")
        if observed_count > APE_PAGE_SIZE * MAX_APE_PAGES:
            raise ValueError("APE result exceeds bounded pagination limit")
        if count is None:
            count = observed_count
        if observed_count != count:
            raise ValueError("APE __count changed during pagination")
        batch = result["results"]
        if len(batch) != min(APE_PAGE_SIZE, count - skip):
            raise ValueError("APE page length differs from declared __count")
        for source in batch:
            if not isinstance(source, dict) or not REQUIRED_FIELDS["ape"] <= set(source):
                raise ValueError("APE certificate has missing required fields")
            if any(isinstance(source[key], (dict, list)) for key in APE_FIELDS):
                raise ValueError("APE certificate has nonscalar fields")
            internal_id = source["internalId"]
            if not isinstance(internal_id, str) or not internal_id or internal_id != internal_id.strip():
                raise ValueError("Invalid APE internalId string")
            if internal_id in seen_ids or (previous is not None and internal_id <= previous):
                raise ValueError("APE internalId is duplicate or not strictly ordered")
            seen_ids.add(internal_id)
            previous = internal_id
            certificate = source["id_certificato"]
            if isinstance(certificate, str) and certificate.strip():
                if certificate in certificates:
                    raise ValueError("Duplicate APE certificate identifier")
                certificates.add(certificate)
            name = source["desc_comune"]
            if not isinstance(name, str) or _normal(name) not in by_name:
                raise ValueError("APE response municipality is outside the requested registry")
            code = by_name[_normal(name)]
            cadastral = source["codice_comune_catastale"]
            if isinstance(cadastral, str) and re.fullmatch(r"[A-Z][0-9]{3}", cadastral):
                cadastral_codes.setdefault(cadastral, set()).add(code)
            rows.append({**{key: source[key] for key in APE_FIELDS},
                         "municipality_code": code, "municipality": by_code[code]})
        if len(rows) == count:
            break
    else:
        raise ValueError("APE pagination exceeded its page limit")

    issues = []
    for row in rows:
        invalid, excluded = [], []
        certificate = row["id_certificato"]
        if not isinstance(certificate, str) or not certificate.strip():
            invalid.append("missing_certificate_identifier")
        if (not isinstance(row["codice_comune_catastale"], str)
                or not re.fullmatch(r"[A-Z][0-9]{3}", row["codice_comune_catastale"])):
            invalid.append("invalid_cadastral_code")
        elif len(cadastral_codes[row["codice_comune_catastale"]]) > 1:
            # Name and code disagree in some record. Records of the Comune that owns the
            # code are consistent: only the others are quarantined, on every page. When
            # the owner is not among them, no record can be told apart.
            if row["municipality_code"] != CADASTRAL.get(row["codice_comune_catastale"]):
                invalid.append("ambiguous_cadastral_identity")
        residential = row["flg_residenziale"]
        if residential not in ("S", "N"):
            invalid.append("unknown_residential_flag")
        elif residential == "N":
            excluded.append("nonresidential")
        active = row["flg_attivo"]
        if type(active) not in (int, str) or active not in (0, 1, "0", "1"):
            invalid.append("unknown_active_flag")
        elif str(active) == "0":
            excluded.append("inactive")
        if row["classe_energetica"] not in ENERGY_CLASSES:
            invalid.append("invalid_energy_class")
        submitted, expires = _ape_date(row["data_invio_file"]), _ape_date(row["data_scadenza"])
        if submitted is None:
            invalid.append("invalid_submission_date")
        if expires is None:
            invalid.append("invalid_expiry_date")
        if submitted is not None and expires is not None:
            if expires < submitted:
                invalid.append("expiry_before_submission")
            if submitted > as_of:
                invalid.append("submission_after_reference_date")
            if expires < as_of:
                excluded.append("expired")
        row.update(as_of=as_of.isoformat(), submission_date=submitted.isoformat() if submitted else None,
                   expiry_date=expires.isoformat() if expires else None,
                   eligibility="quarantined" if invalid else "excluded" if excluded else "eligible",
                   eligibility_reasons="|".join(invalid + excluded))
        if invalid:
            issues.append(f"APE internalId={row['internalId']}: " + ", ".join(invalid))
    coverage = []
    for code, name in sorted(by_code.items()):
        selected = [row for row in rows if row["municipality_code"] == code]
        states = Counter(row["eligibility"] for row in selected)
        classes = Counter(row["classe_energetica"] for row in selected if row["eligibility"] == "eligible")
        state = ("source_absent" if not selected else "eligible_records_present" if states["eligible"]
                 else "no_eligible_certificates")
        coverage.append({"municipality_code": code, "municipality": name, "as_of": as_of.isoformat(),
                         "source_records": len(selected), "eligible_records": states["eligible"],
                         "excluded_records": states["excluded"], "quarantined_records": states["quarantined"],
                         "coverage_state": state,
                         **{f"class_{key}": classes[key] if selected else None for key in ENERGY_CLASSES}})
        if not selected:
            issues.append(f"APE {code}: source_absent; no certificate absence or building count inferred")
        elif not states["eligible"]:
            issues.append(f"APE {code}: no_eligible_certificates; source exclusions require review")
    return rows, coverage, issues


def _gas_number(raw: str) -> tuple[int | None, str]:
    if raw == "":
        return None, "missing"
    if not re.fullmatch(r"-?[0-9]+", raw):
        return None, "invalid"
    value = int(raw)
    if value == -1:
        return None, "unknown"
    if value < 0:
        return None, "invalid"
    return value, "source_zero" if value == 0 else "observed"


def parse_gas(fetch, municipalities: list[dict], years: list[int]) -> tuple[list[dict], list[dict], list[str]]:
    """Preserve the source columns and explicit numeric states for 27 x years."""
    by_code, by_name = _registry(municipalities)
    if (not isinstance(years, list) or not years or len(years) != len(set(years))
            or any(type(year) is not int or not 1 <= year <= 9999 for year in years)):
        raise ValueError("Gas years must be distinct integer years")
    try:
        reader = csv.DictReader(io.StringIO(fetch(GAS_ENDPOINT).decode("utf-8-sig")), delimiter=";", strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or set(fields) != REQUIRED_FIELDS["gas"]:
            raise ValueError("Gas CSV schema is missing, duplicate or unexpected")
        source_rows = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("Gas source is not well-formed UTF-8 semicolon CSV") from exc
    if not source_rows:
        raise ValueError("Gas source contains no data rows")
    selected, seen = {}, set()
    for row in source_rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed gas CSV row")
        code, name, year = row["istat"], row["comune"], row["anno"]
        if (not re.fullmatch(r"[0-9]{6}", code) or not name.strip()
                or not re.fullmatch(r"[0-9]{4}", year) or int(year) == 0):
            raise ValueError("Invalid gas municipality or year identity")
        if (code, year) in seen:
            raise ValueError("Duplicate gas municipality/year")
        seen.add((code, year))
        if ((code in by_code and _normal(name) != _normal(by_code[code]))
                or (_normal(name) in by_name and by_name[_normal(name)] != code)):
            raise ValueError("Gas municipality code/name mismatch")
        if code in by_code and int(year) in years:
            selected[code, int(year)] = row
    records, coverage, issues = [], [], []
    for code, name in sorted(by_code.items()):
        for year in sorted(years):
            source = selected.get((code, year))
            row = ({**source} if source else {key: None for key in GAS_FIELDS})
            row.update(municipality_code=code, municipality=name,
                       coverage_state="source_row_present" if source else "missing_source_row")
            if not source:
                row.update(anno=str(year), istat=code)
                issues.append(f"GAS {code}/{year}: missing_source_row")
            numeric_states = Counter()
            for key in GAS_NUMERIC:
                value, state = _gas_number(source[key]) if source else (None, "missing_source_row")
                row[key + "_value"], row[key + "_state"] = value, state
                numeric_states[state] += 1
                if state in {"unknown", "missing", "invalid"}:
                    issues.append(f"GAS {code}/{year}/{key}: {state}_integer")
            records.append(row)
            timestamp = source["data_aggiornamento"] if source else None
            update_state = "missing_source_row" if source is None else "observed"
            if source:
                try:
                    updated = datetime.fromisoformat(timestamp)
                    if updated.tzinfo is None:
                        raise ValueError("Missing timezone")
                except ValueError:
                    update_state = "missing" if not timestamp else "invalid"
                    issues.append(f"GAS {code}/{year}/data_aggiornamento: {update_state}_timestamp")
            row["data_aggiornamento_state"] = update_state
            coverage.append({"municipality_code": code, "municipality": name, "anno": year,
                             "source_records": 1 if source else 0, "coverage_state": row["coverage_state"],
                             **{state + "_fields": numeric_states[state]
                                for state in ("observed", "source_zero", "unknown", "missing", "invalid")}})
    return records, coverage, issues
