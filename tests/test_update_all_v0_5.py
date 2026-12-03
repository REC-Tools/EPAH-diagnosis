from __future__ import annotations

import io
from pathlib import Path

from epah_diagnosis import update_all_v0_5 as update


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
    assert "git push" in out.getvalue()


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
