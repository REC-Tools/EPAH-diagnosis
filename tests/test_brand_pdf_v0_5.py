"""The v0.4 PDFs carry the CERS FERVORES x EPAH identity (synthetic data only)."""
import re

import pytest
from pypdf import PdfReader

from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis import workflow_cli as cli


def _rgb(hex_color: str) -> tuple[float, float, float]:
    return tuple(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _fills(reader: PdfReader) -> list[tuple[float, float, float]]:
    found = []
    for page in reader.pages:
        stream = page.get_contents().get_data().decode("latin-1")
        for r, g, b in re.findall(r"([\d.]+) ([\d.]+) ([\d.]+) (?:rg|RG)", stream):
            found.append((float(r), float(g), float(b)))
    return found


def _has(found, hex_color: str) -> bool:
    target = _rgb(hex_color)
    return any(all(abs(a - b) < 0.005 for a, b in zip(color, target)) for color in found)


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    out = tmp_path_factory.mktemp("pdf") / "prova"
    assert cli.main(["examples", "synthetic", "--out-dir", str(out)]) == 0
    return out


def test_brand_palette_is_drawn_in_every_pdf(bundle):
    paths = [bundle / "hub" / "sintesi.pdf", bundle / "review" / "review.pdf",
             *sorted((bundle / "hub" / "sheets" / "pdf").glob("*.pdf"))[:3]]
    for path in paths:
        found = _fills(PdfReader(str(path)))
        for color in (brand.NAVY, brand.SKY, brand.AMBER, brand.AMBER_BG):
            assert _has(found, color), (path.name, color)
    assert _has(_fills(PdfReader(str(bundle / "hub" / "sintesi.pdf"))), brand.PALE)


def test_brand_line_is_in_every_page(bundle):
    for path in (bundle / "hub" / "sintesi.pdf", bundle / "review" / "review.pdf",
                 bundle / "hub" / "sheets" / "pdf" / "001001.pdf"):
        for page in PdfReader(str(path)).pages:
            text = page.extract_text().replace(" ", "").upper()
            assert "CERSFERVORES" in text and "COMUNITAENERGETICARINNOVABILEESOLIDALE" in text.replace("À", "A")


def test_page_counts_and_fonts_unchanged(bundle):
    assert len(PdfReader(str(bundle / "hub" / "sintesi.pdf")).pages) == 2
    sheets = sorted((bundle / "hub" / "sheets" / "pdf").glob("*.pdf"))
    assert len(sheets) == 27 and all(len(PdfReader(str(p)).pages) == 3 for p in sheets)
    review = PdfReader(str(bundle / "review" / "review.pdf"))
    assert len(review.pages) == 17
    for page in review.pages:
        fonts = {str(f.get_object()["/BaseFont"]) for f in page["/Resources"]["/Font"].values()}
        assert all(name.lstrip("/").startswith("Helvetica") for name in fonts)


def test_warning_text_still_present(bundle):
    for path in (bundle / "hub" / "sintesi.pdf", bundle / "hub" / "sheets" / "pdf" / "001001.pdf"):
        assert any("BOZZA TECNICA" in p.extract_text() for p in PdfReader(str(path)).pages)
