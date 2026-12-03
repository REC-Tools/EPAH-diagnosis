"""PDF counterpart of `brand_v0_5` (CERS FERVORES x EPAH visual identity).

Only drawing helpers: colours come from `brand_v0_5`, fonts are the built-in
Helvetica family (no font files, no network). Text and values stay with the
callers; this module only draws the frame around them.
"""

from __future__ import annotations

from reportlab.lib import colors

from epah_diagnosis import brand_v0_5 as brand

NAVY = colors.HexColor(brand.NAVY)
BLUE = colors.HexColor(brand.BLUE)
SKY = colors.HexColor(brand.SKY)
INK = colors.HexColor(brand.INK)
MUTED = colors.HexColor(brand.MUTED)
AMBER = colors.HexColor(brand.AMBER)
AMBER_BG = colors.HexColor(brand.AMBER_BG)
PALE = colors.HexColor(brand.PALE)
LINE = colors.HexColor(brand.LINE)

BRAND_LINE = "CERS FERVORES · Comunità Energetica Rinnovabile e Solidale"
BAND_HEIGHT = 26
RULE_HEIGHT = 3


def draw_header(c, width: float, height: float, margin: float = 43) -> float:
    """Navy band, sky-blue rule and small-caps brand line. Returns the band's bottom y."""
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(0, height - BAND_HEIGHT, width, BAND_HEIGHT, fill=1, stroke=0)
    c.setFillColor(SKY)
    c.rect(0, height - BAND_HEIGHT - RULE_HEIGHT, width, RULE_HEIGHT, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 8)
    c.setFillColor(colors.white)
    text = c.beginText(margin, height - 17)
    text.setFont("Helvetica-Bold", 8)
    text.setCharSpace(1.1)
    text.textOut(BRAND_LINE.upper())
    c.drawText(text)
    c.restoreState()
    return height - BAND_HEIGHT - RULE_HEIGHT


def draw_warning_box(c, text: str, x: float, y: float, width: float, *,
                     size: float = 9.5, height: float = 24) -> None:
    """Amber-background box with an amber left bar; `y` is the box's bottom."""
    c.saveState()
    c.setFillColor(AMBER_BG)
    c.rect(x, y, width, height, fill=1, stroke=0)
    c.setFillColor(AMBER)
    c.rect(x, y, 5, height, fill=1, stroke=0)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", size)
    c.drawString(x + 15, y + (height - size) / 2 + 1.5, text)
    c.restoreState()


def draw_footer_rule(c, x0: float, x1: float, y: float) -> None:
    c.saveState()
    c.setStrokeColor(LINE)
    c.setLineWidth(0.8)
    c.line(x0, y, x1, y)
    c.restoreState()
