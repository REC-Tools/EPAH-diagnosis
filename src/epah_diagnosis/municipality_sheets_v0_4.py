"""A4 municipal briefs (values by theme, then sources) from ONE checked v0.4 review snapshot.

A brief is a technical navigation aid: it never ranks municipalities, assigns
energy-poverty severity, imputes missing data or grants publication approval.
The same verified observations that feed HTML/CSV/PDF feed all 27 sheets.
"""
from __future__ import annotations

from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
from html import escape as html_escape
import json
from epah_diagnosis.directory_publication import publish_directory
from pathlib import Path
import re
import shutil
import tempfile
from xml.sax.saxutils import escape as xml_escape

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, TextStringObject
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from epah_diagnosis.atlas_observations_v0_4 import check_caution
from epah_diagnosis.review_pack_v0_4 import STATUS, _sha
from epah_diagnosis.editorial_catalog_v0_4 import snapshot
from epah_diagnosis.evidence_ledger_v0_4 import FILES
from epah_diagnosis.brand_v0_5 import branded
from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis import brand_pdf_v0_5 as brand_pdf
from epah_diagnosis import atlas_registry_v0_6 as atlas_registry
from epah_diagnosis import sheet_graphics_v0_7 as graphics
from epah_diagnosis import sheet_text_v0_6 as sheet_text
from epah_diagnosis.sheet_text_v0_6 import pages_per_sheet

INK = brand_pdf.INK
NAVY = brand_pdf.NAVY
MUTED = brand_pdf.MUTED
ACCENT = brand_pdf.SKY
RULE = brand_pdf.LINE
SURFACE = brand_pdf.PALE
WARNING = brand.DRAFT
WIDTH, HEIGHT = A4
def _para(c: canvas.Canvas, text: str, x: float, y: float, width: float,
          *, size: float = 9, leading: float = 12,
          bold: bool = False, color: colors.Color = INK) -> float:
    style = ParagraphStyle(
        name="sheet", fontName="Helvetica-Bold" if bold else "Helvetica",
        fontSize=size, leading=leading, textColor=color, spaceAfter=0,
    )
    paragraph = Paragraph(xml_escape(str(text)), style)
    _, height = paragraph.wrap(width, 600)
    paragraph.drawOn(c, x, y - height)
    return y - height


def _frame(c: canvas.Canvas, name: str, code: str, page: int, *, synthetic_fixture: bool = False,
           total: int = 2) -> float:
    brand_pdf.draw_header(c, WIDTH, HEIGHT)
    c.setFont("Helvetica", 8.4)
    c.setFillColor(MUTED)
    c.drawString(42, HEIGHT - 47, "ESEMPIO SINTETICO - VALORI FITTIZI" if synthetic_fixture
                 else "EPAH DIAGNOSIS  |  SINERGIE IN CANAVESE")
    c.drawRightString(WIDTH - 42, HEIGHT - 47, "PROFILO COMUNALE  " + brand.VERSION_LABEL)
    c.setStrokeColor(RULE)
    c.line(42, 55, WIDTH - 42, 55)
    c.setFont("Helvetica", 8.2)
    c.drawString(42, 42, "Analisi descrittiva non approvata")
    c.drawRightString(WIDTH - 42, 42, f"ISTAT {code}  |  {page}/{total}")
    return HEIGHT - 78


def _read(payload: dict, csv_path: Path) -> tuple[list[dict], list[dict], dict[str, list[dict]]]:
    metrics = payload.get("indicators")
    towns = payload.get("municipalities")
    if not isinstance(metrics, list) or not isinstance(towns, list):
        raise ValueError("Missing atlas indicators or municipality inventory")
    ids = [metric.get("id") for metric in metrics]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("The municipal sheets require at least one indicator and unique IDs")
    if len(towns) != 27 or len({t.get("code") for t in towns}) != 27:
        raise ValueError("Expected 27 unique municipalities in the atlas")
    towns_by_code = {}
    for town in towns:
        code = town.get("code")
        if (not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code)
                or not town.get("name") or not isinstance(town.get("values"), dict)):
            raise ValueError("Invalid municipal code, label or atlas observations")
        towns_by_code[code] = town
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        required = {
            "indicator_id", "municipality", "municipality_code",
            "indicator_name", "family", "unit", "source", "reference_period",
            "value", "missing_reason", "numerator", "denominator",
            "universe", "publication_allowed",
        }
        if not required <= set(fields) or len(set(fields)) != len(fields):
            raise ValueError("Review CSV has missing or duplicate headers")
        observations = list(reader)
    if len(observations) != 27 * len(metrics) or any(None in row for row in observations):
        raise ValueError("Review CSV is incomplete or malformed")
    # Open-source categorical series (config/atlas_indicators.json) may have explicit gaps; SNAI may not.
    open_ids = set(atlas_registry.open_ids())
    by_code: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in observations:
        code, mid = row["municipality_code"], row["indicator_id"]
        if (code not in towns_by_code or mid not in ids or mid in by_code[code]
                or row["municipality"] != towns_by_code[code]["name"]
                or row["publication_allowed"] != "false"):
            raise ValueError("Review CSV contains an unknown, duplicate or approved observation")
        metric = metrics[ids.index(mid)]
        if any(row.get(key, "") != metric.get(source_key, "") for key, source_key in (
            ("indicator_name", "name"), ("family", "family"),
            ("unit", "unit"), ("source", "source"),
            ("data_nature", "data_nature"), ("spatial_detail", "spatial_detail"),
        )):
            raise ValueError(f"Review and atlas indicator metadata differ for {mid}")
        original = towns_by_code[code]["values"].get(mid)
        if (metric.get("available") is True and original is None
                and row["missing_reason"] == "no_source_record"
                and (metric.get("unit") != "categoria" or mid in open_ids)):
            if row["value"] or row["reference_period"] or row["numerator"]:
                raise ValueError(f"Missing observation falsely presented for {code}/{mid}")
        elif metric.get("available") is True:
            if (not isinstance(original, dict) or not row["value"]
                    or row["missing_reason"] or row["reference_period"] != original.get("year")):
                raise ValueError(f"Available observation mismatch for {code}/{mid}")
            if metric.get("unit") == "categoria":
                if row["value"] != original.get("value"):
                    raise ValueError(f"Categorical observation mismatch for {code}/{mid}")
            else:
                try:
                    read_value = Decimal(row["value"])
                    atlas_value = Decimal(str(original.get("value")))
                except (InvalidOperation, ValueError, TypeError) as exc:
                    raise ValueError(f"Invalid numeric observation for {code}/{mid}") from exc
                if not read_value.is_finite() or read_value != atlas_value:
                    raise ValueError(f"Numeric observation differs from atlas for {code}/{mid}")
        elif metric.get("available") is False:
            if (original is not None or row["value"] or row["reference_period"]
                    or row["missing_reason"] != "not_acquired"):
                raise ValueError(f"Missing observation falsely presented for {code}/{mid}")
        else:
            raise ValueError("Invalid indicator availability status")
        if bool(row["numerator"]) != bool(row["denominator"]):
            raise ValueError("Incomplete observation counts")
        check_caution(row, original)
        by_code[code][mid] = row
    if any(set(data) != set(ids) for data in by_code.values()) or len(by_code) != 27:
        raise ValueError("Every municipality requires all indicator slots")
    for metric in metrics:
        observed = sum(1 for code in by_code if not by_code[code][metric["id"]]["missing_reason"])
        if (metric.get("count") != (observed if metric.get("available") else 0)
                or metric.get("available") and metric.get("unit") == "categoria" and observed != 27
                and metric["id"] not in open_ids
                or metric.get("years") != sorted({by_code[code][metric["id"]]["reference_period"]
                                                   for code in by_code
                                                   if by_code[code][metric["id"]]["reference_period"]})):
            raise ValueError("Review coverage or reference-period inventory mismatch")
    return metrics, sorted(towns, key=lambda t: t["code"]), {
        code: [by_code[code][mid] for mid in ids] for code in towns_by_code
    }


def _footnotes(c: canvas.Canvas) -> None:
    brand_pdf.draw_warning_box(c, WARNING, 42, 62, WIDTH - 84, size=9, height=18)


def _draw_values_page(c: canvas.Canvas, town: dict, rows: list[tuple], *, page: int, total: int,
                      strips: list[dict | None] | None = None, shapes: dict | None = None,
                      synthetic_fixture: bool = False) -> None:
    name, code = town["name"], town["code"]
    top = _frame(c, name, code, page, synthetic_fixture=synthetic_fixture, total=total)
    text_width = WIDTH - 84
    if shapes:
        text_width -= graphics.MAP_SIZE[0] + 14
        graphics.draw_locator(c, shapes, code, WIDTH - 42 - graphics.MAP_SIZE[0], HEIGHT - 56 - graphics.MAP_SIZE[1])
    top = _para(c, name, 42, top, text_width, size=19.5, leading=24, bold=True, color=NAVY) - 3
    top = _para(c, f"Comune ISTAT {code}  |  Il valore del Comune accanto agli altri Comuni dell'area. "
                "Non è una graduatoria.", 42, top, text_width, size=9, color=MUTED) - 1
    top = _para(c, "Nella striscia: punto blu = questo Comune, punti grigi = gli altri, tacca = mediana.",
                42, top, text_width, size=8, leading=10, color=MUTED) - 8
    if shapes:
        top = min(top, HEIGHT - 56 - graphics.MAP_SIZE[1] - 14)
    _para(c, "Indicatore", 42, top, 240, size=7.8, leading=10, bold=True, color=MUTED)
    _para(c, "Comune", 298, top, 100, size=7.8, leading=10, bold=True, color=MUTED)
    top = _para(c, "Tra i Comuni: minimo · mediana · massimo", 402, top, WIDTH - 444,
                size=7.8, leading=9.4, bold=True, color=MUTED) - 4
    for (theme, label, detail, note, value, comparison), strip in zip(rows, strips or [None] * len(rows), strict=True):
        if theme:
            top = _para(c, theme, 42, top - 3, WIDTH - 84, size=11, leading=14, bold=True, color=NAVY) - 3
        start = top
        left = _para(c, label, 42, start - 3, 248, size=8.8, leading=10.6, bold=True)
        left = _para(c, detail, 42, left - 1, 248, size=7.2, leading=8.8, color=MUTED)
        if note:
            left = _para(c, note, 42, left - 1, 248, size=7.2, leading=8.8, bold=True)
        middle = _para(c, value, 298, start - 3, 98, size=10.2, leading=12.4, bold=True)
        below = start - 3
        if strip:
            graphics.draw_strip(c, strip, 406, start - 9, WIDTH - 452)
            below = start - 15
        right = _para(c, comparison, 402, below, WIDTH - 444, size=8.2, leading=10.4)
        top = min(left, middle, right, start - 31) - 3
        c.setStrokeColor(RULE)
        c.line(42, top, WIDTH - 42, top)
    if top < 84:
        raise ValueError("A4 layout cannot accommodate the indicator values")
    _footnotes(c)
    c.showPage()


def _draw_sources_page(c: canvas.Canvas, town: dict, entries: list[tuple], *, page: int, total: int,
                       first: bool, has_evidence: bool = False, synthetic_fixture: bool = False) -> None:
    name, code = town["name"], town["code"]
    top = _frame(c, name, code, page, synthetic_fixture=synthetic_fixture, total=total)
    top = _para(c, "Fonti e limiti" + ("" if first else " (segue)"), 42, top, WIDTH - 84,
                size=17.2, leading=22, bold=True, color=NAVY) - 2
    top = _para(c, f"{name} ({code})", 42, top, WIDTH - 84, size=9.5, leading=12, color=MUTED) - 10
    for note in (
        "Fonti, anni e universi cambiano da un indicatore all'altro: leggere ogni riga per sé.",
        "Dato mancante non significa zero; nessun valore mancante viene stimato.",
        "Il profilo non misura famiglie in povertà energetica e non determina priorità di intervento.",
        "La mediana è il valore centrale tra i Comuni, senza pesi per popolazione.",
    ):
        top = _para(c, "• " + note, 42, top, WIDTH - 84, size=8.4, leading=10.8) - 1
    top -= 10
    per_column = (len(entries) + 1) // 2
    width = (WIDTH - 98) / 2
    row_height = min(60, (top - 108) / per_column)
    for i, (label, text) in enumerate(entries):
        column, position = divmod(i, per_column)
        x = 42 + column * (width + 14)
        y = top - position * row_height
        bottom = _para(c, label, x, y, width - 6, size=7.8, leading=9.4, bold=True)
        bottom = _para(c, text, x, bottom - 1, width - 6, size=7, leading=8.4, color=MUTED)
        if bottom < y - row_height:
            raise ValueError(f"A4 layout cannot accommodate the source of: {label}")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(42, 90, "Definizioni complete: catalogo_editoriale.json allegato.")
    if has_evidence:
        c.drawString(42, 100, "Provenienza e stato di ogni dato: evidence_ledger.html allegato.")
        c.linkURL("../evidence_ledger.html", (42, 97, WIDTH - 42, 107), relative=0)
    _footnotes(c)
    c.showPage()


def _one_pdf(path: Path, town: dict, metrics: list[dict], records: list[dict], *,
             summaries: dict[str, dict], shapes: dict | None = None, has_evidence: bool = False,
             synthetic_fixture: bool = False) -> None:
    c = canvas.Canvas(str(path), pagesize=A4, pageCompression=1)
    c.setTitle(f"EPAH {brand.VERSION_LABEL} - Profilo {town['name']} (bozza tecnica)")
    total = pages_per_sheet(len(records))
    values = sheet_text.value_pages(records, summaries)
    strips = graphics.strip_pages(records, summaries)
    for number, (rows, row_strips) in enumerate(zip(values, strips, strict=True), 1):
        _draw_values_page(c, town, rows, page=number, total=total, strips=row_strips,
                          shapes=shapes if number == 1 else None, synthetic_fixture=synthetic_fixture)
    for index, entries in enumerate(sheet_text.source_pages(records, universes(metrics), summaries)):
        _draw_sources_page(c, town, entries, page=len(values) + 1 + index, total=total, first=index == 0,
                           has_evidence=has_evidence, synthetic_fixture=synthetic_fixture)
    c.save()
    if len(PdfReader(str(path)).pages) != total:
        raise ValueError(f"Municipal PDF must contain exactly {total} pages")


def universes(metrics: list[dict]) -> dict[str, str]:
    return {m["id"]: (m.get("editorial") or {}).get("short_population_reference", "") for m in metrics}


@branded
def _index(towns: list[dict], *, has_catalog: bool = False, synthetic_fixture: bool = False,
           pages: int = 2) -> str:
    links = "\n".join(
        '<li><a href="pdf/' + t["code"] + '.pdf">' +
        html_escape(t["name"], quote=True) + ' <small>ISTAT ' + t["code"] +
        '</small></a></li>' for t in sorted(towns, key=lambda t: t["name"].casefold())
    )
    return """<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EPAH __VERSION__ | Schede dei 27 Comuni</title>
<style>
:root{font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#17354a;background:#f4f7f8}
body{margin:0}header{background:#17354a;color:white;padding:28px 5%}
main{max-width:960px;margin:auto;padding:18px}h1{margin:0 0 7px}
p{line-height:1.55}ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;padding:0;list-style:none}
li{background:white;border:1px solid #d9e4e8;padding:13px;border-radius:6px}
a{color:#115a70;text-decoration-thickness:1.5px;text-underline-offset:3px}
a:focus-visible{outline:3px solid #bc7035;outline-offset:4px}
small{display:block;color:#526879;margin-top:4px}
.warning{border-left:4px solid #bd854b;background:#fff8eb;padding:14px}
@media print{ul{grid-template-columns:repeat(3,1fr);gap:4px}li{padding:3px 8px}p{margin:6px 0}}
</style></head><body><header><h1>Le 27 schede comunali</h1>
<p>Profili A4 di __PAGES_WORD__ pagine · Revisione tecnica __VERSION__</p></header>
<main><p class="warning"><strong>__DRAFT__.</strong>
Questi profili non misurano direttamente la povertà energetica delle famiglie.
Gli indicatori mancanti non equivalgono a zero.</p>
<p><a href="schede_27_comuni.pdf">Scarica il fascicolo unico: __BOOK_PAGES__ pagine</a></p>
<p>Per fonte, metodo e provenienza consultare anche il rapporto tecnico, i CSV
e i manifest del pacchetto integrato.</p>__CATALOG__<ul>__LIST__</ul></main></body></html>""".replace(
    "__LIST__", links).replace(
    "__VERSION__", brand.VERSION_LABEL).replace("__DRAFT__", brand.DRAFT).replace(
    "__PAGES_WORD__", "due" if pages == 2 else str(pages)).replace(
    "__BOOK_PAGES__", str(27 * pages)).replace(
    "__CATALOG__", '<p><a href="catalogo_editoriale.json">Catalogo editoriale: universi e limiti</a></p>'
    if has_catalog else "").replace("Le 27 schede comunali",
        "ESEMPIO SINTETICO - Comuni e valori fittizi" if synthetic_fixture else "Le 27 schede comunali")


def render_verified(atlas_payload: dict, review_csv: Path, out_dir: Path,
                    *, atlas_sha256: str, observations_sha256: str,
                    evidence_dir: Path | None = None) -> Path:
    """Render from a validated atlas/review pair into a new staging directory."""
    if out_dir.exists():
        raise FileExistsError("Municipal sheets cannot overwrite an existing directory")
    metrics, towns, per_code = _read(atlas_payload, review_csv)
    catalog = snapshot(metrics)
    out_dir.mkdir(parents=True)
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir()
    per_sheet = pages_per_sheet(len(metrics))
    book_pages = 27 * per_sheet
    summaries = sheet_text.comparisons(per_code)
    shapes = graphics.boundaries({town["code"] for town in towns})
    combined = PdfWriter()
    for town in towns:
        sheet = pdf_dir / (town["code"] + ".pdf")
        _one_pdf(sheet, town, metrics, per_code[town["code"]], summaries=summaries,
                 shapes=shapes, has_evidence=evidence_dir is not None,
                 synthetic_fixture=atlas_payload.get("synthetic_fixture") is True)
        combined.append(str(sheet))
        if evidence_dir is not None:
            for page in combined.pages[-(per_sheet - 1):]:
                for annotation in page.get("/Annots", []):
                    action = annotation.get_object().get("/A")
                    if action and action.get("/URI") == "../evidence_ledger.html":
                        action[NameObject("/URI")] = TextStringObject("evidence_ledger.html")
    if len(combined.pages) != book_pages:
        raise ValueError(f"The combined book must have {book_pages} A4 pages")
    with (out_dir / "schede_27_comuni.pdf").open("wb") as handle:
        combined.write(handle)
    combined.close()
    (out_dir / "catalogo_editoriale.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "index.html").write_text(
        _index(towns, has_catalog=bool(catalog["indicators"]),
               synthetic_fixture=atlas_payload.get("synthetic_fixture") is True,
               pages=per_sheet), encoding="utf-8")
    metadata = {
        "schema_version": "0.6-readable-sheets",
        "status": STATUS, "scientific_approval": False, "publication_allowed": False,
        "municipalities": 27, "indicator_slots": len(metrics),
        "pages_per_municipality": per_sheet, "combined_book_pages": book_pages,
        "reference_atlas_data_sha256": atlas_sha256,
        "reference_observations_csv_sha256": observations_sha256,
        "municipality_codes": [t["code"] for t in towns],
        "limitations": [
            "Technical descriptions, not measured household energy-poverty prevalence.",
            "Rounded for reading; the comparison is minimum, unweighted median and maximum among municipalities.",
            "No rank, score, missing value imputation, or source approval.",
            "Visual layout must be reviewed on original territorial inputs before sharing.",
        ],
    }
    if evidence_dir is not None:
        for name in FILES:
            shutil.copy2(evidence_dir / name, out_dir / name)
        metadata["evidence_ledger"] = FILES[0]
        index = out_dir / "index.html"
        index.write_text(index.read_text(encoding="utf-8").replace(
            "</main>", '<p><a href="evidence_ledger.html">Registro delle evidenze</a></p></main>'), encoding="utf-8")
    (out_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hashes = {p.relative_to(out_dir).as_posix(): _sha(p)
              for p in sorted(out_dir.rglob("*")) if p.is_file()}
    (out_dir / "manifest.json").write_text(
        json.dumps({
            "status": STATUS, "publication_allowed": False,
            "scientific_approval": False, "outputs_sha256": hashes,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_dir


def build(atlas_dir: Path, review_dir: Path, out_dir: Path) -> Path:
    """Standalone entry point: check the source pair before rendering sheets."""
    if out_dir.exists():
        raise FileExistsError("Choose a new output directory")
    if any(out_dir.resolve().is_relative_to(p.resolve()) or
           p.resolve().is_relative_to(out_dir.resolve())
           for p in (atlas_dir, review_dir)):
        raise ValueError("Outputs must be separate from atlas and review inputs")
    # Local import avoids a cycle with the integrated output hub.
    from epah_diagnosis.output_hub_v0_4 import _validate_inputs
    atlas_payload, _ = _validate_inputs(atlas_dir, review_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".epah-v04-municipal-", dir=out_dir.parent) as temp:
        stage = Path(temp) / "sheets"
        render_verified(
            atlas_payload, review_dir / "observations.csv", stage,
            atlas_sha256=_sha(atlas_dir / "atlas_data.json"),
            observations_sha256=_sha(review_dir / "observations.csv"),
            evidence_dir=review_dir if (review_dir / FILES[0]).is_file() else None,
        )
        if out_dir.exists():
            raise FileExistsError("Destination appeared concurrently")
        publish_directory(stage, out_dir)
    return out_dir
