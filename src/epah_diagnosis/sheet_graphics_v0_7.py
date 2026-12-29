"""Small drawings of the municipal sheets: dot strip and locator map.

Same strip as the municipal dashboard: one dot per Comune, the sheet's Comune in
blue, a tick at the unweighted median. It shows a position, never a rank or a
threshold. The map only says where the Comune is: no indicator is drawn on it.
"""
from __future__ import annotations

from decimal import Decimal
import json
import math
from statistics import median

from epah_diagnosis import brand_pdf_v0_5 as brand_pdf
from epah_diagnosis import sheet_text_v0_6 as sheet_text
from epah_diagnosis.map_boundaries_v0_6 import ASSET

MAP_SIZE = (112, 72)
MAP_CREDIT = "Confini: ISTAT 2026, semplificati"


def strip(row: dict, summary: dict) -> dict | None:
    """Positions from 0 (minimum) to 1 (maximum); None for categories and single values."""
    if summary["unit"] == sheet_text.CATEGORY or len(summary["values"]) < 2:
        return None
    numbers = [Decimal(value) for value in summary["values"]]
    low, span = min(numbers), max(numbers) - min(numbers)

    def position(number: Decimal) -> float:
        return float((number - low) / span) if span else .5

    return {"dots": [position(number) for number in numbers], "median": position(median(numbers)),
            "own": None if row["missing_reason"] else position(Decimal(row["value"]))}


def strip_pages(records: list[dict], summaries: dict[str, dict]) -> list[list[dict | None]]:
    """Strips in the same pages and order as `sheet_text.value_pages`."""
    strips = [strip(row, summaries[row["indicator_id"]]) for _, row in sheet_text.ordered(records)]
    size = sheet_text.VALUE_ROWS
    return [strips[start:start + size] for start in range(0, len(strips), size)]


def draw_strip(c, data: dict, x: float, y: float, width: float) -> None:
    """Strip centred on `y`, about 10 points high."""
    c.saveState()
    c.setStrokeColor(brand_pdf.LINE)
    c.setLineWidth(1)
    c.line(x, y, x + width, y)
    c.setFillColor(brand_pdf.MUTED)
    c.setFillAlpha(.55)
    for dot in data["dots"]:
        c.circle(x + dot * width, y, 1.7, stroke=0, fill=1)
    c.setFillAlpha(1)
    c.setStrokeColor(brand_pdf.NAVY)
    c.setLineWidth(1.2)
    c.line(x + data["median"] * width, y - 4.5, x + data["median"] * width, y + 4.5)
    if data["own"] is not None:
        c.setFillColor(brand_pdf.BLUE)
        c.setStrokeColorRGB(1, 1, 1)
        c.setLineWidth(.7)
        c.circle(x + data["own"] * width, y, 3.4, stroke=1, fill=1)
    c.restoreState()


def boundaries(codes: set[str]) -> dict[str, list] | None:
    """Rings by municipal code, or None when the towns are not the mapped ones (synthetic examples)."""
    features = json.loads(ASSET.read_text(encoding="utf-8"))["features"]
    shapes = {}
    for feature in features:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        shapes[feature["properties"]["municipality_code"]] = [ring for rings in polygons for ring in rings]
    return shapes if set(shapes) == codes else None


def draw_locator(c, shapes: dict[str, list], code: str, x: float, y: float) -> None:
    """Map of the 27 Comuni with one in blue; (x, y) is the lower left corner."""
    points = [point for rings in shapes.values() for ring in rings for point in ring]
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    south, north = min(p[1] for p in points), max(p[1] for p in points)
    shrink = math.cos(math.radians((south + north) / 2))  # degrees of longitude are shorter here
    width, height = MAP_SIZE
    scale = min(width / ((east - west) * shrink), height / (north - south))
    left = x + width - (east - west) * shrink * scale  # flush with the right margin
    c.saveState()
    c.setLineWidth(.35)
    c.setLineJoin(1)
    for current in sorted(shapes, key=lambda item: item == code):  # the chosen one last, on top
        path = c.beginPath()
        for ring in shapes[current]:
            for index, (lon, lat, *_) in enumerate(ring):
                place = (left + (lon - west) * shrink * scale, y + (lat - south) * scale)
                (path.lineTo if index else path.moveTo)(*place)
            path.close()
        c.setFillColor(brand_pdf.BLUE if current == code else brand_pdf.LINE)
        c.setStrokeColorRGB(1, 1, 1)
        c.drawPath(path, stroke=1, fill=1, fillMode=0)
    c.setFillColor(brand_pdf.MUTED)
    c.setFont("Helvetica", 5.6)
    c.drawRightString(x + width, y - 7, MAP_CREDIT)
    c.restoreState()
