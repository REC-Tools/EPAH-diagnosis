"""Shared visual identity for the HTML outputs (CERS FERVORES × EPAH).

Palette taken from fervores.it (navy header, deep blue, sky-blue wordmark;
Montserrat headings, Open Sans text) and from the Energy Poverty Advisory Hub
site (ink, amber highlight, pale blue panels; Inter). No web fonts are loaded:
the pages stay offline and CSP-clean, so the stacks fall back to system fonts.

`branded` appends one stylesheet after each page's own CSS. It restyles the
shell (header, links, panels, buttons, warnings, tables) and leaves data marks
and values untouched.
"""

from __future__ import annotations

from base64 import b64encode
from functools import wraps
from pathlib import Path

from epah_diagnosis import __version__

VERSION_LABEL = "v" + __version__
PROJECT = "Assistenza tecnica EPAH 26-IT-Unione-TA26 · Sinergie in Canavese"
DRAFT = "BOZZA TECNICA · dati non validati, non usare per decisioni"
# EU Energy Poverty Advisory Hub + Technical Assistance lockup (see assets/NOTICE.md).
LOGO = Path(__file__).parent / "assets" / "epah_technical_assistance.png"
_LOGO_URI = "data:image/png;base64," + b64encode(LOGO.read_bytes()).decode("ascii")
STRIPES = ("#F9AD32", "#F96476", "#9FC34E", "#6183CE")  # EPAH TA template accents

NAVY = "#083B4C"      # EPAH TA template dark teal
BLUE = "#0D47A1"      # fervores.it links / EPAH deep blue family
SKY = "#6183CE"       # EPAH TA template blue (decorative rules)
INK = "#242438"       # EPAH TA template ink
MUTED = "#4A5B70"
AMBER = "#F9AD32"     # EPAH TA template amber
AMBER_BG = "#FFF6E5"
PALE = "#F2F6FF"      # EPAH panel tint
LINE = "#D1D9F1"      # EPAH divider
SURFACE = "#FFFFFF"
MISSING = "#E5E7EB"   # no data: grey + "///" hatch, never a ramp colour

# Sequential ramp for magnitude maps: one blue hue, light -> dark. OKLab
# lightness falls monotonically 0.91 -> 0.25 with hue within 9 degrees.
SEQUENTIAL = ("#CFE2FB", "#6FAAF0", BLUE, "#0B1F45")


def _sequential_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("fervores_epah_blue", SEQUENTIAL)

HEADING_FONT = "Montserrat, Inter, 'Segoe UI', system-ui, sans-serif"
TEXT_FONT = "Inter, 'Open Sans', 'Segoe UI', system-ui, sans-serif"

CSS = f"""
/* brand: CERS FERVORES x EPAH */
:root{{--navy:{NAVY};--accent:{BLUE};--ink:{INK};--muted:{MUTED};--line:{LINE};
--pale:{PALE};--bg:{PALE};--warn:{AMBER};--brand-sky:{SKY}}}
body{{font-family:{TEXT_FONT};color:{INK};background:{PALE}}}
h1,h2,h3{{font-family:{HEADING_FONT};color:inherit;letter-spacing:.01em}}
header{{background:{NAVY};color:#fff;border-bottom:4px solid {SKY}}}
header h1,header h2,header p,header a{{color:#fff}}
header::before{{content:"CERS FERVORES \\00B7  26-IT-Unione-TA26 \\00B7  EPAH";display:block;
font:700 11px/1.6 {HEADING_FONT};letter-spacing:.18em;text-transform:uppercase;color:#fff;margin-bottom:4px}}
main a,footer a,section a{{color:{BLUE}}}
a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible{{outline:3px solid {AMBER};outline-offset:2px}}
.panel,.card,article,.stat,.statgrid>div{{border-color:{LINE};border-radius:10px}}
button,.button,.btn{{background:{NAVY};color:#fff;border:1px solid {NAVY};border-radius:6px}}
button:hover,.button:hover,.btn:hover{{background:{BLUE};border-color:{BLUE}}}
.banner,.warning,.warn,.notice,.draft{{background:{AMBER_BG};border-left:6px solid {AMBER};color:{INK}}}
table{{border-collapse:collapse}}
th{{background:{PALE};color:{INK};border-bottom:2px solid {LINE}}}
td{{border-bottom:1px solid {LINE}}}
footer{{color:{MUTED}}}
header::after{{content:"";display:block;width:252px;max-width:100%;height:54px;margin-top:10px;
border-radius:6px;background:#fff url({_LOGO_URI}) center/contain no-repeat;
-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.print-only{{display:none}}
/* Paper: no `size` here, some pages choose landscape. Browsers without margin boxes skip only the footer. */
@page{{margin:10mm;
@bottom-left{{content:"{DRAFT}";font:7.5pt {TEXT_FONT};color:{MUTED}}}
@bottom-right{{content:"Pagina " counter(page) " di " counter(pages);font:7.5pt {TEXT_FONT};color:{MUTED}}}}}
@media print{{body{{background:#fff;margin:0;padding:0;max-width:none;font-size:10pt;line-height:1.4}}
header{{background:#fff;color:{INK};border-bottom:2px solid {NAVY};padding:0 0 8px;margin:0 0 10px}}
header::before,header h1,header h2,header p,header small,header a{{color:{INK}}}
header h1{{font-size:17pt;margin:0}}header p{{margin:2px 0 0}}header::after{{width:168px;height:36px;margin-top:6px}}
header,main,footer{{max-width:none}}main,footer{{margin:0;padding:0}}
.controls,.skip,.skip-link{{display:none}}.print-only{{display:block}}
h1,h2,h3{{break-after:avoid}}tr{{break-inside:avoid}}thead{{display:table-header-group}}
table{{font-size:8.5pt}}th,td{{padding:2px 6px}}
.banner,.warning,.warn,.notice,.draft,.note{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
"""

MARKER = "/* brand: CERS FERVORES x EPAH */"


def apply(page: str) -> str:
    """Insert the brand stylesheet just before the page's last </style>."""
    if MARKER in page:
        return page
    index = page.rfind("</style>")
    if index < 0:
        return page
    return page[:index] + CSS + page[index:]


def branded(render):
    @wraps(render)
    def wrapper(*args, **kwargs):
        return apply(render(*args, **kwargs))
    return wrapper


def __getattr__(name):
    # Lazy: matplotlib is only imported by the map builders.
    if name == "SEQUENTIAL_CMAP":
        return _sequential_cmap()
    raise AttributeError(name)
