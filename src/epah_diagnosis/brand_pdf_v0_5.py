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
BAND_HEIGHT = 32
RULE_HEIGHT = 3


def draw_header(c, width: float, height: float, margin: float = 43) -> float:
    """EPAH logos, project line and template stripes. Returns the header's bottom y."""
    c.saveState()
    logo_height = 22
    c.drawImage(str(brand.LOGO), margin - 2, height - BAND_HEIGHT + 2,
                width=logo_height * 504 / 108, height=logo_height, mask=None)
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 7)
    c.drawRightString(width - margin, height - 17, BRAND_LINE.upper())
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7)
    c.drawRightString(width - margin, height - 27, brand.PROJECT)
    stripe = width / len(brand.STRIPES)
    for index, color in enumerate(brand.STRIPES):
        c.setFillColor(colors.HexColor(color))
        c.rect(index * stripe, height - BAND_HEIGHT - RULE_HEIGHT, stripe, RULE_HEIGHT, fill=1, stroke=0)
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
