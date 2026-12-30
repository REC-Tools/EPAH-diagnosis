"""What every page of the published site shares: notice, menu, typefaces, header and footer.

Used only by the site build (`epah sito prepara`). The pages of a local run keep
the plain look of `brand_v0_5`, and so does paper: the shell is for the screen.
"""
from __future__ import annotations

from base64 import b64encode
from pathlib import Path

from epah_diagnosis import brand_v0_5 as brand

BAR_ID, FOOT_ID = "epah-bozza", "epah-piede"
_ASSETS = Path(__file__).with_name("assets")
# One left edge for bar, header and footer: the content is at most 1192px wide.
_EDGE = "max(24px,calc((100% - 1192px)/2))"


def _font(name: str) -> str:
    return b64encode((_ASSETS / name).read_bytes()).decode("ascii")


def _fonts() -> str:
    return (
        "/* Montserrat, Copyright 2024 The Montserrat.Git Project Authors; Open Sans, Copyright 2020 The Open Sans "
        "Project Authors. SIL Open Font License 1.1, https://openfontlicense.org */"
        '@font-face{font-family:Montserrat;font-weight:100 900;src:url(data:font/woff2;base64,'
        f'{_font("montserrat-latin-wght-normal.woff2")}) format("woff2")}}'
        '@font-face{font-family:"Open Sans";font-weight:300 800;src:url(data:font/woff2;base64,'
        f'{_font("open-sans-latin-wght-normal.woff2")}) format("woff2")}}')


# The id selectors beat the global styles of the host pages. The links must never
# get `display` here: the print CSS of the Signals page hides them
# with `#epah-bozza a{display:none}`, which comes earlier in that page.
# scroll-padding-top keeps the target of an in-page link below the sticky bar.
_BAR_CSS = (
    "html{scroll-padding-top:90px}"
    f"#{BAR_ID}{{position:sticky;top:0;z-index:9999;box-sizing:border-box;margin:0;padding:0;background:{brand.AMBER};"
    f'color:{brand.INK};font:14px/1.4 "Open Sans","Segoe UI",sans-serif;text-align:left}}'
    f"#{BAR_ID} strong{{display:block;margin:0;padding:6px {_EDGE};font:inherit;font-weight:700;color:inherit}}"
    f"#{BAR_ID} nav{{display:flex;flex-wrap:wrap;gap:0 24px;margin:0;padding:6px {_EDGE};background:{brand.NAVY}}}"
    f"#{BAR_ID} a{{color:#fff;font-size:15px;font-weight:600;padding:6px 0;text-decoration:none}}"
    f"#{BAR_ID} a:hover{{text-decoration:underline}}"
    f'#{BAR_ID} a[aria-current="page"]{{text-decoration:underline;text-decoration-color:{brand.AMBER};'
    "text-decoration-thickness:3px;text-underline-offset:6px}"
    # The atlas sets its own focus outline with !important.
    f"#{BAR_ID} a:focus-visible{{outline:3px solid {brand.AMBER}!important;outline-offset:2px!important}}"
    "@media (max-width:600px){"
    # All the pages must be visible: long labels are shortened and the menu may wrap.
    f"#{BAR_ID} strong{{padding:4px 16px;font-size:12px}}#{BAR_ID} nav{{gap:0 16px;padding:2px 16px}}"
    f"#{BAR_ID} a{{white-space:nowrap;font-size:14px;padding:5px 0}}#{BAR_ID} span{{display:none}}"
    "}"
    # On paper the bar stays (the notice must be visible) but the menu is useless.
    f"@media print{{#{BAR_ID}{{position:static;margin-bottom:8px;-webkit-print-color-adjust:exact;"
    f"print-color-adjust:exact}}#{BAR_ID} strong{{padding:6px 14px}}#{BAR_ID} nav{{display:none}}}}"
)

_PAGE_CSS = (
    "@media screen{"
    'body{font-family:"Open Sans","Segoe UI",sans-serif;background:#fff;margin:0;padding:0;max-width:none}'
    "h1,h2,h3{font-family:Montserrat,\"Segoe UI\",sans-serif;letter-spacing:0}"
    f"body>header{{background:{brand.NAVY};border:0;max-width:none;margin:0;padding:24px {_EDGE} 32px}}"
    "body>header::before,body>header::after{content:none}body>header>small{display:none}"
    "body>header h1{font-size:clamp(28px,3vw,38px);font-weight:700;line-height:1.15;margin:0;text-wrap:balance}"
    "body>header p{margin:10px 0 0;font-size:16px;color:#DCE8EC;opacity:1;max-width:70ch}"
    f"body>main{{box-sizing:border-box;width:auto;max-width:none;margin:0;padding:28px {_EDGE} 0}}"
    "main p:not(.banner,.warning,.warn,.notice,.draft),main li{max-width:90ch}"
    "main>h1:first-child{margin-top:0}main h1,main h2{overflow-wrap:anywhere}"
    f"main h2{{color:{brand.NAVY}}}"
    "@media (max-width:600px){body>header{padding:16px 16px 22px}body>main{padding:20px 16px 0}}}"
)

_FOOT_CSS = (
    f"#{FOOT_ID}{{background:{brand.NAVY};color:#DCE8EC;font:14px/1.55 \"Open Sans\",\"Segoe UI\",sans-serif;display:flex;"
    f"flex-wrap:wrap;gap:16px 32px;align-items:center;margin:48px 0 0;padding:24px {_EDGE};max-width:none;text-align:left}}"
    f"#{FOOT_ID} img{{width:auto;height:48px;background:#fff;border-radius:4px;padding:2px 6px}}"
    f"#{FOOT_ID} p{{margin:0;flex:1 1 280px}}"
    f"@media (max-width:600px){{#{FOOT_ID}{{padding:24px 16px}}}}@media print{{#{FOOT_ID}{{display:none}}}}"
)


def bar(links: list[tuple[str, str, str]], current: str = "", *, home: bool = False,
        italian: bool = False) -> str:
    """Style, notice and menu; `links` are (address, label, extra attributes).

    `italian` marks the language of the bar on a page written in another one.
    """
    menu = "".join(
        f'<a href="{href}"{extra}{MARK if page == current else ""}>{label}</a>'
        for href, label, extra, page in ((*link, link[0].replace("../", "")) for link in links))
    # No nested <div>: the welcome block takes the first </div> as the end of the bar.
    return (
        f"<style>{_fonts()}{_BAR_CSS}{'' if home else _PAGE_CSS}{_FOOT_CSS}</style>"
        f'<div id="{BAR_ID}"{MARK_IT if italian else ""}>'
        "<strong>BOZZA TECNICA · dati non validati<span> scientificamente</span>, non usare per decisioni</strong>"
        f'<nav aria-label="Pagine del sito">{menu}</nav></div>')


MARK, MARK_IT = ' aria-current="page"', ' lang="it"'


def foot() -> str:
    logo = b64encode(brand.LOGO.read_bytes()).decode("ascii")
    return (
        f'<footer id="{FOOT_ID}"><img width="504" height="108" src="data:image/png;base64,{logo}" '
        'alt="EU Energy Poverty Advisory Hub, Technical Assistance"><p>CERS Fervores, Comunità Energetica Rinnovabile e '
        "Solidale. Assistenza tecnica EPAH 26-IT-Unione-TA26, Sinergie in Canavese.</p></footer>")
