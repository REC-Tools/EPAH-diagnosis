"""Home page of the site: map, search, indicators and documents."""
from __future__ import annotations

import json
import re

import pytest

from epah_diagnosis import (atlas_accessibility_v0_4 as accessibility, pages_site_v0_5 as site,
                            site_home_v0_7 as home, unioni_v0_6 as unioni,
                            visual_atlas_v0_3 as atlas)
from epah_diagnosis.map_boundaries_v0_6 import ASSET
from test_municipal_dashboard_v0_5 import _run, _snapshot


def _real_towns() -> dict[str, str]:
    return {f["properties"]["municipality_code"]: f["properties"]["municipality"]
            for f in json.loads(ASSET.read_text(encoding="utf-8"))["features"]}


def _real_run(tmp_path, towns: dict[str, str] | None = None):
    """A run on the 27 Comuni with invented values."""
    run = _run(tmp_path, "20261203-100000", "technical_review_incomplete")
    hub = run / "hub"
    payload = {**_snapshot(27), "synthetic_fixture": False}
    for town, (code, name) in zip(payload["municipalities"], (towns or _real_towns()).items()):
        town.update(code=code, name=name)
    (hub / "atlas" / "atlas_data.json").write_text(json.dumps(payload), encoding="utf-8")
    (hub / "index.html").write_text(
        '<html><body><main><p>inventario</p><a href="manifest.json">Manifest SHA-256 del pacchetto</a>'
        "</main></body></html>", encoding="utf-8")
    (hub / "atlas" / "index.html").write_text("<html><body><p>atlante</p></body></html>", encoding="utf-8")
    (hub / "sintesi.pdf").unlink(missing_ok=True)
    return run


def _prepare(tmp_path, run):
    return site.prepare(run, tmp_path / "site", repo_root=tmp_path, fonti_dir=None)


def test_every_comune_is_linked_from_the_map_and_from_its_unione(tmp_path):
    out = _prepare(tmp_path, _real_run(tmp_path))
    page = (out / "index.html").read_text(encoding="utf-8")
    towns = _real_towns()
    links = re.findall(r'<a href="comuni\.html#(\d{6})"', page)
    assert sorted(links) == sorted([*towns, *towns])  # one in the map, one in the list
    drawing, groups = page.index("<svg"), page.index('class="enti"')
    assert groups < drawing
    for body in set(unioni.load().values()):
        label = body.removeprefix("Unione Montana ") if body.startswith("Unione") else "Fuori dalle Unioni"
        assert f"<h2>{label}</h2>" in page
    assert not re.search(r"__[A-Z_]+__", page)
    # Invented values of the fixture: the home never shows or draws a value.
    assert "Indicatore B" not in page  # not available in the run
    assert '<a href="atlas/index.html#A">Indicatore A</a>' in page


def test_home_links_only_files_of_the_site_and_calls_no_other_address(tmp_path):
    out = _prepare(tmp_path, _real_run(tmp_path))
    page = (out / "index.html").read_text(encoding="utf-8")
    for href in re.findall(r'<a [^>]*href="([^"#]+)[^"]*"', page):
        assert (out / href).is_file(), href
    assert "sintesi.pdf" not in page  # missing in this run
    assert not re.search(r'(?:src|href)="https?:|url\(https?:', page)


def test_a_click_on_the_map_leaves_no_frame_and_no_drag(tmp_path):
    page = (_prepare(tmp_path, _real_run(tmp_path)) / "index.html").read_text(encoding="utf-8")
    assert "svg a:focus{outline:none}" in page
    assert "querySelector('svg').addEventListener('mousedown',ev=>ev.preventDefault())" in page
    assert "addEventListener('pageshow'" in page


def test_package_page_keeps_inventory_welcome_and_manifests(tmp_path):
    run = _real_run(tmp_path)
    out = _prepare(tmp_path, run)
    page, package = ((out / name).read_text(encoding="utf-8") for name in ("index.html", home.PACKAGE_PAGE))
    assert "inventario" in package and 'href="site-manifest.json"' in package
    assert package.count(f'id="{site.WELCOME_ID}"') == 1 and site.WELCOME_ID in page
    assert f'href="{home.PACKAGE_PAGE}#{site.WELCOME_ID}" lang="en"' in page
    assert f'href="{home.PACKAGE_PAGE}" aria-current="page"' in package  # same menu, own page marked
    assert "body>header{" in package and "body>header{" not in page  # the home has its own header
    assert site._banner_count(page) == site._banner_count(package) == 1
    assert "Content-Security-Policy" in page
    # A second preparation gives the same pages.
    _prepare(tmp_path, run)
    assert (out / "index.html").read_text(encoding="utf-8") == page


def test_names_are_escaped(tmp_path):
    towns = _real_towns()
    first = next(iter(towns))
    towns[first] = "<b>&\"x"
    out = _prepare(tmp_path, _real_run(tmp_path, towns))
    page = (out / "index.html").read_text(encoding="utf-8")
    assert "<b>" not in page and "&lt;b&gt;&amp;&quot;x" in page


def test_other_towns_keep_the_package_page_as_home(tmp_path):
    towns = {f"001{i:03d}": f"Comune {i}" for i in range(500, 527)}
    out = _prepare(tmp_path, _real_run(tmp_path, towns))
    assert "inventario" in (out / "index.html").read_text(encoding="utf-8")
    assert not (out / home.PACKAGE_PAGE).exists()


def test_a_run_with_the_same_file_name_is_refused(tmp_path):
    run = _real_run(tmp_path)
    (run / "hub" / home.PACKAGE_PAGE).write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ValueError, match="documenti.html"):
        _prepare(tmp_path, run)


def test_atlas_opens_the_indicator_named_in_the_address():
    page = accessibility.enhance_atlas_html(atlas._atlas_html(_snapshot(27)))
    assert "location.hash.slice(1)" in page and "addEventListener('hashchange',openLinked)" in page
    assert page.index("draw();openLinked();") > page.index("function openLinked()")
