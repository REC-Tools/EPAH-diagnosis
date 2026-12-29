from epah_diagnosis import brand_v0_5 as brand


def test_brand_css_goes_inside_the_last_style_block_once():
    page = "<html><head><style>a{}</style><style>b{}</style></head><body><header>x</header></body></html>"
    once = brand.apply(page)
    assert once.index(brand.MARKER) > once.index("b{}") and once.endswith("</style></head><body><header>x</header></body></html>")
    assert brand.apply(once) == once
    assert brand.apply("<p>no style</p>") == "<p>no style</p>"


def test_brand_css_is_offline_and_csp_safe():
    assert brand.CSS.count("url(") == brand.CSS.count("url(data:image/png;base64,") == 1  # img-src data:
    assert "@import" not in brand.CSS and "http" not in brand.CSS


def test_rendered_pages_carry_the_brand(tmp_path):
    from epah_diagnosis import workflow_cli as cli
    assert cli.main(["examples", "synthetic", "--out-dir", str(tmp_path / "prova")]) == 0
    pages = list((tmp_path / "prova").rglob("*.html"))
    assert pages and all(brand.MARKER in p.read_text(encoding="utf-8") for p in pages)


def test_published_outputs_name_the_project_version_and_draft_status(tmp_path):
    from pypdf import PdfReader
    from epah_diagnosis import __version__, workflow_cli as cli
    out = tmp_path / "prova"
    assert cli.main(["examples", "synthetic", "--out-dir", str(out)]) == 0
    assert brand.VERSION_LABEL == "v" + __version__ and brand.LOGO.is_file()
    pages = [p.read_text(encoding="utf-8") for p in (out / "hub").rglob("*.html")]
    for text in pages:
        assert "NON PUBBLICARE" not in text and "Uso interno" not in text and "uso interno" not in text
    for path in (out / "hub" / "sintesi.pdf", out / "hub" / "sheets" / "pdf" / "001001.pdf",
                 out / "review" / "review.pdf"):
        text = " ".join(page.extract_text() for page in PdfReader(str(path)).pages)
        assert "26-IT-Unione-TA26" in text and "v0.4" not in text and "NON PUBBLICARE" not in text
        assert PdfReader(str(path)).pages[0].images  # EPAH logos in the header


def test_printed_pages_are_readable_and_say_draft_on_every_sheet():
    printed = brand.CSS[brand.CSS.index("@media print"):]
    # The project line above the title is white on screen: on white paper it must turn dark.
    assert f"header::before,header h1,header h2,header p,header small,header a{{color:{brand.INK}}}" in printed
    assert ".controls,.skip,.skip-link{display:none}" in printed
    page_rule = brand.CSS[brand.CSS.index("@page{"):brand.CSS.index("@media print")]
    assert brand.DRAFT in page_rule and "counter(page)" in page_rule
    assert "size:" not in page_rule  # the Signals page chooses A4 landscape
