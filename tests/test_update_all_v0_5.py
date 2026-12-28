from __future__ import annotations

import io
from pathlib import Path

from epah_diagnosis import update_all_v0_5 as update
from epah_diagnosis.pages_site_v0_5 import PUBLISH_HINT


def _fake(codes: dict[str, int]):
    calls = []

    def cli_main(args):
        calls.append(args)
        key = " ".join(args[:2])
        code = codes.get(key, 0)
        if code == 2 and key == "dashboard comuni":
            raise SystemExit(2)  # like parser.exit in the real CLI
        return code
    return cli_main, calls


def test_default_chain_order_without_sources(tmp_path):
    cli_main, calls = _fake({})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=False, with_site=True, out=out) == 0
    assert [c[:2] for c in calls] == [["dati", "inventario"], ["outputs", "run"],
                                      ["dashboard", "comuni"], ["sito", "prepara"]]
    assert "--allow-incomplete" in calls[1] and str(tmp_path) in calls[1]
    # one command per line, the same text as `epah sito prepara`
    lines = [line.strip() for line in out.getvalue().splitlines()]
    assert lines[-3:] == ["git add site", 'git commit -m "sito: aggiorna"', "git push"]
    assert PUBLISH_HINT in out.getvalue() and "; git" not in out.getvalue()


def test_online_sources_are_optional_and_never_block(tmp_path):
    cli_main, calls = _fake({"fonti gas": 2})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=True, with_site=False, out=out) == 0
    assert ["fonti", "gas"] in calls and ["sito", "prepara"] not in calls
    assert "tranne le fonti online: Fonte online: gas" in out.getvalue()


def test_blocking_step_stops_the_chain_and_names_it(tmp_path):
    cli_main, calls = _fake({"dashboard comuni": 2})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=False, with_site=True, out=out) == 2
    assert ["sito", "prepara"] not in calls
    assert "BLOCKED al passo 3 (Dashboard per Comune)" in out.getvalue()


def test_cli_entry_is_registered():
    from epah_diagnosis import workflow_cli as cli
    assert "aggiorna" in cli._DAILY
    assert "epah aggiorna" in cli._HELP_EPILOG


def test_climate_is_skipped_by_choice_without_mask(tmp_path):
    cli_main, calls = _fake({})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=True, with_site=False, out=out) == 0
    assert not any(c[:2] == ["fonti", "clima"] for c in calls)
    text = out.getvalue()
    assert "Saltata per scelta: clima, manca --maschera" in text
    assert "tranne le fonti online" not in text  # a skip is not a failure


def test_climate_gets_the_mask_and_is_never_installed(tmp_path):
    mask = tmp_path / "maschera_NWIOI.nc"
    cli_main, calls = _fake({})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=True, with_site=False,
                      mask=mask, out=out) == 0
    clima = [c for c in calls if c[:2] == ["fonti", "clima"]]
    assert clima == [["fonti", "clima", "--maschera", str(mask)]]
    assert "--installa" not in clima[0]
    assert "Saltata per scelta" not in out.getvalue()


def test_failed_climate_is_reported_like_other_sources(tmp_path):
    cli_main, _ = _fake({"fonti clima": 2})
    out = io.StringIO()
    assert update.run(cli_main, data_dir=tmp_path, with_sources=True, with_site=False,
                      mask=tmp_path / "m.nc", out=out) == 0
    assert "tranne le fonti online: Fonte online: clima" in out.getvalue()


def test_mask_option_is_checked_before_running(tmp_path, capsys):
    import pytest
    with pytest.raises(SystemExit) as stop:
        update.main(["--maschera", str(tmp_path / "m.nc")])
    assert stop.value.code == 2 and "--con-fonti" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        update.main(["--con-fonti", "--maschera", str(tmp_path / "assente.nc")])
    assert stop.value.code == 2 and "maschera non trovata" in capsys.readouterr().err
