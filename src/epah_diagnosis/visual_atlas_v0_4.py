"""v0.4 technical atlas extension, leaving the stable v0.3 builder untouched.

The verified v0.3 atlas is regenerated from its original inputs into a private
temporary directory. Three v0.4 slots are appended. Missing previews remain
explicitly unavailable; no synthetic municipal values are created.

Since v0.6 ("atlante unico", decision of 2026-12-10) the open-source
indicators of `config/atlas_indicators.json` follow the core, in registry
order, when the maintainer approved them for the atlas and their preview in
`work/fonti/` is the one examined (`fonti_atlante_v0_6`). Those without such a
preview do not enter and are listed as not acquired in the manifest.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis.directory_publication import publish_directory
from pathlib import Path
import shutil
import sys
import tempfile

from epah_diagnosis import pochi_casi_v0_9
from epah_diagnosis import visual_atlas_v0_3 as v3
from epah_diagnosis.editorial_catalog_v0_4 import CATALOG, annotate_v04, snapshot, VERSION
from epah_diagnosis.atlas_observations_v0_4 import build as export_observations
from epah_diagnosis.evidence_ledger_v0_4 import FILES
from epah_diagnosis.atlas_accessibility_v0_4 import enhance_atlas_html
from epah_diagnosis.distribution_charts_v0_4 import render_distribution
from epah_diagnosis.thematic_map_labels_v0_4 import (
    MAX_LABELS, select_map_labels, render_thematic_map,
)

ROOT = Path(__file__).resolve().parents[2]

STATUS = "technical_draft_do_not_publish"
NEW = (
    v3.Metric("H04", "CDD climatici annui stimati 2025", "°C·giorno",
              "reference_year", "cdd_eurostat_estimated_c_days", "numeric", "Clima",
              "Stima Eurostat 24/21 su Tmin/Tmax ARPA; non misura discomfort, consumi o ondate di calore.",
              "ARPA NWIOI 2025 · anteprima tecnica"),
    v3.Metric("H05", "APE residenziali validi in classe F/G", "%",
              "reference_date", "value_pct", "numeric", "Edifici",
              "Quota fra soli APE residenziali validi forniti nella fonte, non fra tutte le abitazioni.",
              "Piemonte SICEE/SIPEE o SIAPE · fonte da verificare"),
    v3.Metric("ADD-HOUSING-01", "Abitazioni non occupate da residenti", "%",
              "reference_date", "value_pct", "numeric", "Edifici",
              "Abitazioni non occupate da persone residenti: non equivale a case vuote o seconde case.",
              "ISTAT Censimento 2023 · fonte da verificare"),
)
HOUSING = {"H05": "h05_ape_fg", "ADD-HOUSING-01": "dwellings_not_occupied_by_residents"}


@dataclass(frozen=True)
class OpenMetric(v3.Metric):
    """An open-source indicator of config/atlas_indicators.json (declared categories if categorical)."""
    categories: tuple = ()


def open_metrics(indicators: list[dict]) -> tuple[OpenMetric, ...]:
    """Rendering metrics for the open-source indicators of an atlas payload."""
    return tuple(OpenMetric(
        m["id"], m["name"], m["unit"], "year", "value",
        "categorical" if m.get("categories") else "numeric", m["family"], m["description"],
        m["source"], tuple(m.get("categories") or ())) for m in indicators if m.get("origin") == "fonte_aperta")


def _decimal(raw: str, *, integer: bool = False) -> Decimal:
    if (not isinstance(raw, str) or not raw or raw != raw.strip() or not raw.isascii()
            or raw.count(".") > 1 or not raw.replace(".", "", 1).isdigit()
            or integer and not raw.isdigit()):
        raise ValueError("Preview requires an explicit nonnegative finite decimal")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal observation") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid or negative observation")
    return value


def _review(path: Path, filename: str, indicator: str, registry_path: Path,
            *, climate: bool) -> tuple[list[dict[str, str]], dict]:
    candidate, qa_file, manifest_file = (path / filename, path / "qa.json", path / "manifest.json")
    data = candidate.read_bytes()
    qa_bytes = qa_file.read_bytes()
    qa = json.loads(qa_bytes)
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if (qa.get("status") != STATUS or manifest.get("status") != STATUS
            or manifest.get("scientific_approval") is not False
            or manifest.get("canonical_data_modified") is not False
            or manifest.get("municipality_registry_sha256") != v3.file_sha(registry_path)
            or manifest.get("outputs_sha256", {}).get(filename) != v3.byte_sha(data)
            or manifest.get("outputs_sha256", {}).get("qa.json") != v3.byte_sha(qa_bytes)):
        raise ValueError(f"{indicator}: candidate QA, registry or manifest mismatch")
    if climate:
        if (qa.get("epah_inventory_id") != "H04"
                or manifest.get("source_to_municipality_mapping_verified") is not False
                or manifest.get("indicator_id") != "H04"):
            raise ValueError("H04: expected unapproved source mapping")
    else:
        if (manifest.get("indicator_id") != indicator
                or manifest.get("source_mapping_verified") is not False
                or qa.get("qa", {}).get("source_mapping_verified") is not False):
            raise ValueError(f"{indicator}: expected unreviewed source mapping")
        if indicator == "h05_ape_fg" and qa.get("qa", {}).get("residential_filter_verified") is not False:
            raise ValueError("H05: residential filter may not be assumed validated")
    for key in (("original_tmin_netcdf_sha256", "original_tmax_netcdf_sha256",
                 "normalized_daily_csv_sha256") if climate
                else ("original_export_sha256", "normalized_csv_sha256")):
        digest = manifest.get(key)
        if (not isinstance(digest, str) or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError(f"{indicator}: source identity digest missing")
    rows = v3.read_csv_bytes(data)
    if len(rows) != 27:
        raise ValueError(f"{indicator}: expected 27 municipal observations")
    receipt = {"preview_sha256": v3.byte_sha(data),
               "manifest_sha256": v3.file_sha(manifest_file),
               "evidence_level": "technical_candidate_unreviewed_source_mapping",
               "input_location": str(path),
               "original_source_sha256": manifest.get("original_export_sha256"),
               "normalized_daily_csv_sha256": manifest.get("normalized_daily_csv_sha256")}
    return rows, {"receipt": receipt, "manifest": manifest, "qa": qa}


def _check_scope(rows: list[dict], registry: dict[str, str]) -> dict[str, dict]:
    indexed = {}
    for row in rows:
        code = row.get("municipality_code")
        if (code not in registry or code in indexed
                or v3.norm_name(row.get("municipality", "")) != v3.norm_name(registry[code])):
            raise ValueError("Duplicate or mismatched municipality in candidate preview")
        if row.get("status") != STATUS:
            raise ValueError("Candidate is not marked as technical-only")
        indexed[code] = row
    if set(indexed) != set(registry):
        raise ValueError("Candidate does not cover all 27 registered municipalities")
    return indexed


def load_h04(path: Path, h03_dir: Path, registry: dict[str, str],
             registry_path: Path) -> tuple[dict, dict]:
    rows, info = _review(path, "cdd_eurostat_annual_preview.csv", "H04",
                         registry_path, climate=True)
    h03_manifest = json.loads((h03_dir / "manifest.json").read_text(encoding="utf-8"))
    h04_manifest = info["manifest"]
    keys = ("normalized_daily_csv_sha256", "original_tmin_netcdf_sha256",
            "original_tmax_netcdf_sha256")
    if any(h03_manifest.get(key) != h04_manifest.get(key) for key in keys):
        raise ValueError("H03/H04 must use the exact same normalized daily Tmin/Tmax inputs")
    h03_rows = _check_scope(v3.read_csv_bytes(
        (h03_dir / "hdd_eurostat_annual_preview.csv").read_bytes()), registry)
    h04_rows = _check_scope(rows, registry)
    values = {}
    for code, row in h04_rows.items():
        h03 = h03_rows[code]
        if (row.get("reference_year") != "2025"
                or h03.get("reference_year") != row.get("reference_year")
                or row.get("temperature_days") != "365"
                or any(row.get(field) != h03.get(field) for field in (
                    "temperature_days", "grid_cell_id", "grid_latitude", "grid_longitude"))):
            raise ValueError(f"H03/H04 {code}: year, coverage or cell selection mismatch")
        amount = _decimal(row.get("cdd_eurostat_estimated_c_days"))
        values[code] = {"value": float(amount), "year": "2025"}
    return values, info["receipt"]


def load_housing(path: Path, kind: str, registry: dict[str, str],
                 registry_path: Path) -> tuple[dict, dict]:
    source_id = HOUSING[kind]
    rows, info = _review(path, source_id + "_preview.csv", source_id,
                         registry_path, climate=False)
    indexed = _check_scope(rows, registry)
    values = {}
    periods = set()
    for code, row in indexed.items():
        if row.get("indicator_id") != source_id:
            raise ValueError(f"{kind}: mismatching candidate indicator ID")
        period = row.get("reference_date")
        try:
            parsed = date.fromisoformat(period)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{kind}/{code}: invalid reference date") from exc
        if parsed.isoformat() != period or kind == "ADD-HOUSING-01" and period != "2023-12-31":
            raise ValueError(f"{kind}/{code}: incorrect reference period")
        periods.add(period)
        if (kind == "H05" and row.get("numerator") == "" and row.get("value_pct") == ""
                and row.get("denominator") == "0"):
            continue  # explicit gap: no valid residential EPC, shown as "dato mancante"
        numerator = _decimal(row.get("numerator"), integer=True)
        denominator = _decimal(row.get("denominator"), integer=True)
        percent = _decimal(row.get("value_pct"))
        if (denominator <= 0 or numerator > denominator or percent > 100
                or abs(percent - Decimal(100) * numerator / denominator) > Decimal("0.011")):
            raise ValueError(f"{kind}/{code}: numerator/denominator reconciliation mismatch")
        values[code] = {
            "value": float(percent), "year": period,
            "numerator": row["numerator"], "denominator": row["denominator"],
            "universe": ("valid_residential_ape_certificates" if kind == "H05"
                         else "census_dwellings_2023"),
        }
    if len(periods) != 1:
        raise ValueError(f"{kind}: mixed municipal reference dates")
    return values, info["receipt"]


def append_open_indicators(payload: dict, manifest: dict, registry: dict[str, str],
                           fonti_dir: Path | None, decisions_path: Path | None = None
                           ) -> tuple[tuple[OpenMetric, ...], dict]:
    """After the core: append the approved open-source indicators to ``payload`` (in place).

    Values come from `fonti_atlante_v0_6.atlas_series` (same discovery, same
    fingerprint check, same `item_values` as the former integrativi page). A
    Comune without a value stays absent, never zero. Indicators of the registry
    that cannot enter are recorded in payload and manifest under
    ``open_indicators_not_acquired``. Returns the rendering metrics and the
    input evidence of the appended indicators.
    """
    from .fonti_atlante_v0_6 import atlas_series
    from .online_previews_v0_5 import DECISIONS_PATH
    opened, values, evidence, not_acquired = atlas_series(
        fonti_dir, decisions_path or DECISIONS_PATH, registry)
    for item in payload["municipalities"]:
        for identifier, by_code in values.items():
            if item["code"] in by_code:  # missing stays absent, never zero
                item["values"][identifier] = by_code[item["code"]]
    payload["indicators"].extend(opened)
    payload["open_indicators_not_acquired"] = not_acquired
    manifest["open_indicators_not_acquired"] = not_acquired
    return open_metrics(opened), evidence


def _render_atlas(stage: Path, payload: dict, manifest: dict, registry_path: Path,
                  geometry: dict, *, metrics: tuple, evidence: dict) -> None:
    """Render an assembled snapshot; source validation remains in build()."""
    registry = v3.read_registry(registry_path)
    payload["indicators"] = annotate_v04(payload["indicators"])
    # Open-source indicators of config/atlas_indicators.json after the core (none today).
    extra = sum(1 for m in payload["indicators"] if m["id"] not in CATALOG)
    payload["editorial_catalog_version"] = VERSION
    payload["schema_version"] = "0.4-technical-atlas"
    payload["no_composite_score"] = True
    v3.check_source_crs(geometry)
    v3.check_geojson(geometry, {name: code for code, name in registry.items()}, enriched=True)
    from epah_diagnosis import map_boundaries_v0_6
    geometry = map_boundaries_v0_6.for_drawing(geometry)  # drawing only: values never depend on it
    if "source_url" in geometry:
        payload["map_boundaries"] = {key: geometry[key] for key in (
            "source", "source_url", "simplification_tolerance_m")}
    labels = select_map_labels(geometry)
    payload["map_label_policy"] = {
        "method": "top_5_projected_geographic_polygon_area_EPSG32632",
        "max_labels": MAX_LABELS,
        "selected": [{"code": item.code, "name": item.name} for item in labels],
        "collision_handling": "suppress_any_overlapping_or_off_axes_label",
        "meaning": "Cartographic legibility only, NOT population size or priority",
        "full_municipality_directory": "atlas_data.json / HTML municipality table",
    }
    # Regenerate ONLY v0.4 copies of the historical thematic maps;
    # the stable v0.3 chart renderer and its outputs are never modified.
    label_visibility = {}
    distribution_policy = {}
    from epah_diagnosis import unioni_v0_6
    enti = unioni_v0_6.for_codes(
        [f.get("properties", {}).get("municipality_code") for f in geometry["features"]])
    for metric in metrics:
        series = {town["code"]: town["values"][metric.id]
                  for town in payload["municipalities"]
                  if metric.id in town["values"]}
        if not series:
            continue
        partial_ok = metric.category == "numeric" or bool(getattr(metric, "categories", ()))
        if len(series) != 27 and (not partial_ok or len(series) > 27):
            raise ValueError(f"Map {metric.id}: expected 27 municipal values")
        label_visibility[metric.id] = {}
        for suffix in ("png", "svg"):
            shown = render_thematic_map(
                geometry, metric, series,
                stage / "charts" / f"{metric.id}_map.{suffix}", suffix, labels,
                **({"enti": enti} if enti else {}))
            label_visibility[metric.id][suffix] = shown
        # Re-render v0.4 distributions for ALL available indicators, without
        # changing the stable v0.3 chart builder or original data bundle.
        for suffix in ("png", "svg"):
            result = render_distribution(
                metric, series, registry,
                stage / "charts" / f"{metric.id}_distribution.{suffix}", suffix)
            if metric.id in distribution_policy and distribution_policy[metric.id] != result:
                raise ValueError(f"{metric.id}: PNG and SVG distribution policies diverge")
            distribution_policy[metric.id] = result
    payload["map_label_policy"]["rendered_label_codes"] = label_visibility
    payload["distribution_policy"] = {
        "numeric": "27 municipality names, ascending ISTAT code, independent of values",
        "categorical": "SNAI classes A-F, raw municipality counts (sum=27); open-source categorical "
                       "indicators: counts per declared category plus missing (sum=27)",
        "median": "unweighted descriptive statistic, never a risk threshold",
        "chart_profiles": distribution_policy,
        "no_composite_score": True,
    }
    html = v3._atlas_html(payload)
    # Keep v0.3's unchanged template while exposing the v0.4 editorial
    # interpretation as plain text, never as executable HTML.
    old_note = '<p id="source-note" class="note"></p></section>'
    new_note = ('<p id="source-note" class="note"></p>'
                '<p id="editorial-note" class="note"></p></section>')
    if old_note not in html:
        raise ValueError("Atlas template lacks the source note anchor")
    html = html.replace(old_note, new_note)
    old_script = "const graphs=$('graphs');graphs.replaceChildren();"
    new_script = ("const note=item.editorial;"
                  "$('editorial-note').textContent=note?"
                  "'Ruolo: '+note.role+' | Universo: '+note.population_reference+"
                  "' | Definizione: '+note.operational_meaning+"
                  "' | Limiti: '+note.interpretation_limit:"
                  "'Metadati editoriali non disponibili.';"
                  + old_script)
    if old_script not in html:
        raise ValueError("Atlas template lacks the chart rendering anchor")
    html = html.replace(old_script, new_script)
    html = html.replace(
        '<h2>Mappe e distribuzione</h2>',
        '<h2>Mappe e distribuzione</h2><p class="note">'
        'Sulle mappe sono indicati solo alcuni dei Comuni con superfici '
        'cartografiche più estese, quando le etichette non si sovrappongono. '
        'La scelta non dipende dai valori degli indicatori e non indica priorità. '
        'Tutti i 27 nomi e valori restano nella tabella comunale.</p>'
        '<p class="note">Nei grafici numerici di confronto compaiono '
        'tutti i 27 nomi ordinati per codice ISTAT, non per valore o priorità. '
        'La mediana è descrittiva, non una soglia di rischio. '
        'Per SNAI e per gli altri indicatori a categorie sono mostrati conteggi per '
        'categoria, non punteggi: i colori indicano categorie, non priorità.</p>')
    html = html.replace("Atlante territoriale v0.3", "Atlante territoriale " + brand.VERSION_LABEL)
    html = html.replace('Indicatori previsti<strong id="total">13</strong>',
                        f'Indicatori previsti<strong id="total">{len(payload["indicators"])}</strong>')
    html = html.replace("EPAH v0.3 · Uso interno FERVORES / Unione Montana",
                        f"EPAH {brand.VERSION_LABEL} · {brand.PROJECT}")
    html = html.replace("<strong>BOZZA TECNICA — NON PUBBLICARE.</strong>", f"<strong>{brand.DRAFT}.</strong>")
    if 'Indicatori previsti<strong id="total">13</strong>' in html:
        raise ValueError("Atlas HTML inventory was not updated")
    # Step 7 applies exclusively to the v0.4 rendered HTML. The v0.3
    # template, source observations, and integrity checks are unchanged.
    html = enhance_atlas_html(html)
    # Per-Comune detail and caution of open-source values, under the value (plain text).
    row_end, draw = "body.append(tr);matches++}", "function draw("
    if html.count(row_end) != 1 or html.count(draw) != 1:
        raise ValueError("Atlas template lacks the table row anchor")
    html = html.replace(row_end, "caution(tr.lastChild,v);" + row_end)
    html = html.replace(draw, "function caution(cell,v){if(!v||!(v.detail||v.note||v.flag))return;"
                        "const add=t=>{const n=document.createElement('small');n.style.display='block';"
                        "n.textContent=t;cell.append(n)};"
                        "if(v.detail)add('Calcolo: '+v.detail);"
                        "if(v.flag)add('Attenzione: '+(v.note||'valore da leggere con cautela.'));"
                        "else if(v.note)add('Nota: '+v.note)}\n" + draw)
    if payload.get("synthetic_fixture") is True:
        html = html.replace('<section class="intro">', '<section class="intro">'
                            '<p class="note" id="synthetic-notice">'
                            '<strong>ESEMPIO SINTETICO: Comuni, geometrie e valori fittizi.</strong> '
                            'Nessuna verifica di fonti territoriali.</p>', 1)
    html = html.replace('</main>',
        '<p class="note"><a href="evidence_ledger.html">Registro delle evidenze: '
        'fonti, periodi, universi e motivi di assenza</a>. '
        '<a href="atlas_manifest.json">Manifest SHA-256</a></p></main>')
    (stage / "index.html").write_text(html, encoding="utf-8")
    (stage / "catalogo_editoriale.json").write_text(
        json.dumps(snapshot(payload["indicators"]), ensure_ascii=False,
                   indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (stage / "atlas_data.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    manifest.update({
        "schema_version": "0.4-technical-atlas", "municipalities": len(payload["municipalities"]),
        "indicator_slots": len(payload["indicators"]),
        "indicators_available": [m["id"] for m in payload["indicators"] if m["available"]],
        "indicators_pending": [m["id"] for m in payload["indicators"] if not m["available"]],
        "input_evidence": {**manifest["input_evidence"], **evidence},
        "new_candidate_review_status": "technical_only_mapping_not_scientifically_approved",
        "no_composite_score": True, "publication_allowed": False,
    })
    manifest["output_sha256"] = {p.relative_to(stage).as_posix(): v3.file_sha(p)
                                  for p in sorted(stage.rglob("*"))
                                  if p.is_file() and p.name not in {"atlas_manifest.json", "README_REVIEW.txt"}}
    (stage / "atlas_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    # Produce the common evidence view through the checked observation exporter.
    # The ledger binds atlas_data, while the enclosing manifest binds the ledger;
    # it deliberately does not hash its own enclosing manifest.
    with tempfile.TemporaryDirectory(prefix=".epah-evidence-", dir=stage.parent) as scratch:
        evidence_export = Path(scratch) / "observations"
        export_observations(stage, registry_path, evidence_export)
        for name in FILES:
            (stage / name).write_bytes((evidence_export / name).read_bytes())
    manifest["output_sha256"].update({name: v3.file_sha(stage / name) for name in FILES})
    (stage / "atlas_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (stage / "README_REVIEW.txt").write_text(
        f"EPAH {brand.VERSION_LABEL} ATLANTE TECNICO — {brand.DRAFT}\n{brand.PROJECT}\n"
        f"{len(payload['indicators'])} slot: 9 indicatori pilota, 4 candidati v0.3, "
        "3 slot nuovi H04/H05/ADD-HOUSING-01"
        + (f", {extra} indicatori da fonti aperte di config/atlas_indicators.json" if extra else "")
        + ".\n"
        "Assenza fonte significa dato non acquisito; nessuna imputazione o approvazione scientifica.\n"
        "H04 richiede stesso dato giornaliero di H03; le classi APE non rappresentano l'intero patrimonio.\n"
        "Eseguire revisione delle fonti originali, geometria, periodo e limiti prima di condividere risultati.\n",
        encoding="utf-8")


def build(bundle: Path, out_dir: Path, *, registry_path: Path = v3.REGISTRY,
          release_config: Path = v3.RELEASE_CONFIG, h47_zip: Path | None = None,
          h50_dir: Path | None = None, h46_dir: Path | None = None,
          h03_dir: Path | None = None, h04_dir: Path | None = None,
          h05_dir: Path | None = None, housing_dir: Path | None = None,
          fonti_dir: Path | None = None, decisions_path: Path | None = None) -> Path:
    """Build the atlas; ``fonti_dir`` (usually work/fonti) adds the approved open-source indicators.

    ``decisions_path`` is the maintainer's register (default
    docs/v0_5_decisioni_indicatori.json). Without ``fonti_dir`` every
    open-source indicator of the registry is listed as not acquired.
    """
    if out_dir.exists():
        raise FileExistsError("Choose a fresh v0.4 atlas output directory")
    if h04_dir is not None and h03_dir is None:
        raise ValueError("H04 requires the H03 review directory from the same source")
    sources = (bundle, registry_path, release_config, h47_zip, h50_dir, h46_dir,
               h03_dir, h04_dir, h05_dir, housing_dir, fonti_dir)
    if any(out_dir.resolve().is_relative_to(p.resolve()) for p in sources if p is not None):
        raise ValueError("Output directory must not be nested in the source folders")
    registry = v3.read_registry(registry_path)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".epah-v04-atlas-", dir=out_dir.parent) as temporary:
        work = Path(temporary)
        old = work / "v03"
        v3.build(bundle, old, registry_path=registry_path, release_config=release_config,
                 h47_zip=h47_zip, h50_dir=h50_dir, h46_dir=h46_dir, h03_dir=h03_dir)
        payload = json.loads((old / "atlas_data.json").read_text(encoding="utf-8"))
        manifest = json.loads((old / "atlas_manifest.json").read_text(encoding="utf-8"))
        if (manifest.get("registry_sha256") != v3.file_sha(registry_path)
                or manifest.get("output_sha256", {}).get("atlas_data.json") != v3.file_sha(old / "atlas_data.json")
                or payload.get("publication_allowed") is not False):
            raise ValueError("Generated v0.3 atlas integrity check failed")
        optional = {"H04": h04_dir, "H05": h05_dir, "ADD-HOUSING-01": housing_dir}
        new_values, evidence = {}, {}
        for metric in NEW:
            location = optional[metric.id]
            if location is None:
                continue
            values, proof = (load_h04(location, h03_dir, registry, registry_path)
                             if metric.id == "H04"
                             else load_housing(location, metric.id, registry, registry_path))
            new_values[metric.id] = values
            evidence[metric.id] = proof
        for item in payload["municipalities"]:
            for identifier, by_code in new_values.items():
                # A Comune absent from a partial series (e.g. H05 without valid EPC,
                # decision of 2026-12-03) stays without a value: "dato mancante", never zero.
                if item["code"] in by_code:
                    item["values"][identifier] = by_code[item["code"]]
        for metric in NEW:
            series = new_values.get(metric.id, {})
            payload["indicators"].append({
                "id": metric.id, "name": metric.name, "unit": metric.unit,
                "family": metric.family, "description": metric.description,
                "source": metric.source, "available": bool(series), "count": len(series),
                "years": sorted({r["year"] for r in series.values()}),
                "evidence": "technical_v0_4_candidate_unreviewed" if series else "not_available",
            })
        pochi_casi_v0_9.apply_core(payload["municipalities"], {"H46": h46_dir, "H47": h47_zip, "H50": h50_dir})
        if len(payload["indicators"]) != len(v3.METRICS) + len(NEW):
            raise ValueError("Unexpected atlas inventory")
        extra_metrics, open_evidence = append_open_indicators(
            payload, manifest, registry, fonti_dir, decisions_path)
        evidence.update(open_evidence)
        stage = work / "atlas"
        shutil.copytree(old, stage)
        geometry = json.loads((bundle / "municipality_profile.geojson").read_text(encoding="utf-8"))
        _render_atlas(stage, payload, manifest, registry_path, geometry,
                      metrics=(*v3.METRICS, *NEW, *extra_metrics), evidence=evidence)
        if out_dir.exists():
            raise FileExistsError("Output created concurrently")
        publish_directory(stage, out_dir)
    return out_dir


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "outputs/v0.1.0-pilot")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=v3.REGISTRY)
    parser.add_argument("--release-config", type=Path, default=v3.RELEASE_CONFIG)
    parser.add_argument("--h47-zip", type=Path)
    parser.add_argument("--h50-dir", type=Path)
    parser.add_argument("--h46-dir", type=Path)
    parser.add_argument("--h03-dir", type=Path)
    parser.add_argument("--h04-dir", type=Path)
    parser.add_argument("--h05-dir", type=Path)
    parser.add_argument("--housing-dir", type=Path)
    parser.add_argument("--fonti-dir", type=Path,
                        help="Anteprime 'epah fonti' (di solito work/fonti): aggiunge gli indicatori da "
                             "fonti aperte approvati per l'atlante")
    parser.add_argument("--decisions", type=Path,
                        help="Registro delle decisioni (predefinito docs/v0_5_decisioni_indicatori.json)")
    args = parser.parse_args(argv)
    try:
        out = build(args.bundle, args.out_dir, registry_path=args.registry,
                    release_config=args.release_config, h47_zip=args.h47_zip,
                    h50_dir=args.h50_dir, h46_dir=args.h46_dir,
                    h03_dir=args.h03_dir, h04_dir=args.h04_dir,
                    h05_dir=args.h05_dir, housing_dir=args.housing_dir,
                    fonti_dir=args.fonti_dir, decisions_path=args.decisions)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(f"v0.4 technical atlas (NOT for publication): {out / 'index.html'}")
    from .fonti_atlante_v0_6 import fingerprint_reminder
    manifest = json.loads((out / "atlas_manifest.json").read_text(encoding="utf-8"))
    for line in fingerprint_reminder(
            manifest.get("input_evidence", {}),
            fonti_dir=str(args.fonti_dir) if args.fonti_dir and
            args.fonti_dir.resolve() != (ROOT / "work" / "fonti").resolve() else None,
            registro=str(args.decisions) if args.decisions else None):
        print(line, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
