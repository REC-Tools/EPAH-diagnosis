from epah_diagnosis import source_monitor


def test_check_source_detects_new_version(monkeypatch):
    source = {
        "id": "demo",
        "name": "Demo",
        "data_url": "https://example.test/current.zip",
        "reference_year": 2024,
        "next_url_template": "https://example.test/data_{year}.zip",
    }

    def fake_probe(url, timeout=25):
        if "2025" in url:
            return True, 200
        return True, 200

    monkeypatch.setattr(source_monitor, "_probe_url", fake_probe)

    result = source_monitor.check_source(source)

    assert result.status == "update_available"
    assert result.next_version_found is True
    assert result.next_version_year == 2025


def test_check_source_reports_unreachable(monkeypatch):
    source = {
        "id": "demo",
        "name": "Demo",
        "data_url": "https://example.test/current.zip",
        "reference_year": 2024,
    }

    monkeypatch.setattr(source_monitor, "_probe_url", lambda *args, **kwargs: (False, 404))

    result = source_monitor.check_source(source)

    assert result.status == "error"
    assert result.current_reachable is False


def _manual_source(**extra):
    source = {
        "id": "demo_manual",
        "name": "Demo manuale",
        "data_url": "https://example.test/blocca-la-ci.html",
        "reference_year": 1993,
        "checks": ["manual"],
    }
    source.update(extra)
    return source


def _no_probe(*args, **kwargs):
    raise AssertionError("una fonte a verifica manuale non va interrogata dalla CI")


def test_manual_source_is_not_probed_and_not_an_error(monkeypatch):
    # Regressione #175: il sito del DPR 412 blocca i server di GitHub ma si apre
    # dall'Italia; la fonte va riportata come verifica manuale, non come errore.
    monkeypatch.setattr(source_monitor, "_probe_url", _no_probe)
    result = source_monitor.check_source(
        _manual_source(last_manual_check="2026-12-13"),
        today=source_monitor.date(2027, 3, 1))
    assert result.status == "manual"
    assert result.current_reachable is None
    assert "2026-12-13" in result.message
    assert "| Demo manuale | manual | manuale |" in source_monitor.render_markdown([result])


def test_manual_source_without_recent_check_is_an_error(monkeypatch):
    monkeypatch.setattr(source_monitor, "_probe_url", _no_probe)
    stale = source_monitor.check_source(
        _manual_source(last_manual_check="2025-12-01"), today=source_monitor.date(2027, 1, 1))
    missing = source_monitor.check_source(_manual_source(), today=source_monitor.date(2027, 1, 1))
    assert stale.status == "error" and "scaduta" in stale.message
    assert missing.status == "error" and "manca" in missing.message


def test_reachable_check_still_default(monkeypatch):
    calls = []
    monkeypatch.setattr(source_monitor, "_probe_url",
                        lambda url, timeout=25: calls.append(url) or (True, 200))
    source = _manual_source(checks=["reachable"])
    assert source_monitor.check_source(source).status == "ok"
    source.pop("checks")
    assert source_monitor.check_source(source).status == "ok"
    assert len(calls) == 2
