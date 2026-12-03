from epah_diagnosis import brand_v0_5 as brand


def test_brand_css_goes_inside_the_last_style_block_once():
    page = "<html><head><style>a{}</style><style>b{}</style></head><body><header>x</header></body></html>"
    once = brand.apply(page)
    assert once.index(brand.MARKER) > once.index("b{}") and once.endswith("</style></head><body><header>x</header></body></html>")
    assert brand.apply(once) == once
    assert brand.apply("<p>no style</p>") == "<p>no style</p>"


def test_brand_css_is_offline_and_csp_safe():
    assert "url(" not in brand.CSS and "@import" not in brand.CSS and "http" not in brand.CSS


def test_rendered_pages_carry_the_brand(tmp_path):
    from epah_diagnosis import workflow_cli as cli
    assert cli.main(["examples", "synthetic", "--out-dir", str(tmp_path / "prova")]) == 0
    pages = list((tmp_path / "prova").rglob("*.html"))
    assert pages and all(brand.MARKER in p.read_text(encoding="utf-8") for p in pages)
