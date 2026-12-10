"""`epah fonti` lists every source and interrupted downloads end with BLOCKED (synthetic, no network)."""
from __future__ import annotations

import functools
import http.client
import io
import zipfile

import pytest

from epah_diagnosis import fonte_consumi_elettrici_v0_5 as consumi
from epah_diagnosis import fonte_decessi_stagionali_v0_5 as decessi
from epah_diagnosis import fonte_impianti_termici_v0_5 as impianti
from epah_diagnosis import fonte_tensione_abitativa_v0_5 as tensione
from epah_diagnosis import fonte_urbanizzazione_v0_5 as urbanizzazione
from epah_diagnosis import fonti_registry_v0_5 as registry
from epah_diagnosis import workflow_cli as cli

TOWNS = {"001007": "Alpette", "001029": "Borgiallo", "001133": "Levone"}


# --- elenco e help -----------------------------------------------------------------------------

def test_fonti_without_name_lists_all_sources_and_exits_0(capsys):
    assert cli.main(["fonti"]) == 0
    captured = capsys.readouterr()
    names = registry.sources()
    assert len(names) == 16 and captured.err == ""
    assert f"Fonti pubbliche disponibili ({len(names)})" in captured.out
    for command, text in registry.descriptions().items():
        assert text, command
        assert any(line.split()[:1] == [command] and line.endswith(text) for line in captured.out.splitlines())
    assert "Esempio:  epah fonti istat-famiglie" in captured.out and "BLOCKED" not in captured.out


def test_fonti_help_lists_every_source_with_description(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["fonti", "--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert "istat-famiglie [--out-dir" not in out and "NOME [opzioni]" in out
    for command, text in registry.descriptions().items():
        assert command in out and text in out


def test_unknown_source_is_blocked_with_list(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["fonti", "inesistente"])
    err = capsys.readouterr().err
    assert stop.value.code == 2 and err.startswith("BLOCKED: fonte sconosciuta 'inesistente'")
    assert "consumi-elettrici" in err and "Esempio:" in err
    # scripts/smoke_daily_commands.py (CI smoke, Windows) looks for this phrase.
    assert "fonti disponibili" in err


def test_builtin_descriptions_match_main_help():
    assert set(registry.BUILTIN_HELP) == set(registry.BUILTIN)
    for command, text in registry.BUILTIN_HELP.items():
        assert any(line.startswith(f"  epah fonti {command} ") and line.endswith(text)
                   for line in cli._HELP_EPILOG.splitlines()), command


# --- download interrotti -------------------------------------------------------------------------

class _Cut:
    """Response that sends a few bytes, then breaks like a dropped connection."""
    headers = {}

    def __init__(self, good_reads=1):
        self.calls, self.good_reads = 0, good_reads

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        self.calls += 1
        if self.calls <= self.good_reads:
            return b"PK\x03\x04parziale"
        raise http.client.IncompleteRead(b"", 1000)


def _cut_opener(request, timeout):
    return _Cut()


def _cut_at_once(request, timeout):
    """For commands that read the whole answer with a single read()."""
    return _Cut(good_reads=0)


def _blocked(capsys, call):
    with pytest.raises(SystemExit) as stop:
        call()
    err = capsys.readouterr().err
    assert stop.value.code == 2 and err.startswith("BLOCKED: ") and "Traceback" not in err
    return err


def test_consumi_elettrici_interrupted_download_leaves_no_partial_file(tmp_path, capsys, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(consumi, "build", functools.partial(consumi.build, opener=_cut_opener, cache=cache,
                                                            municipalities=TOWNS))
    err = _blocked(capsys, lambda: consumi.main(["--anno", "2024", "--out-dir", str(tmp_path / "out")]))
    assert "download interrotto (IncompleteRead)" in err and "--file" in err
    assert list(cache.iterdir()) == [] and not (tmp_path / "out").exists()


def test_decessi_interrupted_download_is_blocked_and_cleaned(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(decessi, "build", functools.partial(decessi.build, opener=_cut_opener, municipalities=TOWNS))
    err = _blocked(capsys, lambda: decessi.main(["--out-dir", str(tmp_path / "out")]))
    assert "download interrotto (IncompleteRead)" in err and "--file" in err
    assert list(tmp_path.iterdir()) == []  # no output folder and no hidden stage


def test_urbanizzazione_interrupted_download_is_blocked(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(urbanizzazione, "run", functools.partial(urbanizzazione.run, opener=_cut_at_once,
                                                                 municipalities=TOWNS))
    err = _blocked(capsys, lambda: urbanizzazione.main(["--anno", "2021", "--out-dir", str(tmp_path / "out")]))
    assert "download interrotto (IncompleteRead)" in err and "--file" in err
    assert not (tmp_path / "out").exists()


def test_tensione_abitativa_interrupted_download_is_blocked(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(tensione, "build", functools.partial(tensione.build, opener=_cut_opener,
                                                             municipalities=TOWNS))
    err = _blocked(capsys, lambda: tensione.main(["--out-dir", str(tmp_path / "out")]))
    assert "download interrotto (IncompleteRead)" in err and "--file-ata" in err
    assert not (tmp_path / "out").exists()


def test_impianti_termici_interrupted_download_is_blocked(tmp_path, capsys):
    err = _blocked(capsys, lambda: impianti.main(["--out-dir", str(tmp_path / "out")], urlopen=_cut_at_once))
    assert "IncompleteRead" in err and "--file-combustibili" in err
    assert not (tmp_path / "out").exists()


# --- consumi elettrici: ultimo anno completo -----------------------------------------------------

def _archive(year, *, torino_months=range(1, 13), with_torino=True) -> bytes:
    lines = ["Anno;Mese;Regione;Provincia;Residenza;Classe potenza;Mercato;Numero clienti;Prelievo medio mensile"]
    for month in range(1, 13):
        lines.append(f"{year};{month};Piemonte;Cuneo;Residente;Totale;Totale;;150,0")
        lines.append(f"{year};{month};Italia;Italia;Residente;Totale;Totale;;220,0")
        if with_torino and month in torino_months:
            lines.append(f"{year};{month};Piemonte;Torino;Residente;Totale;Totale;;200,0")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("prelievi.csv", "\n".join(lines) + "\n")
    return buffer.getvalue()


class _Ok(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _opener_for(archives, calls):
    def opener(request, timeout):
        name = request.full_url.rsplit("/", 1)[1]
        calls.append(name)
        return _Ok(archives[name])
    return opener


def _archives(latest_months):
    latest, previous = max(consumi.URLS), max(consumi.URLS) - 1
    return {consumi.URLS[latest]["regione"][0]: _archive(latest, with_torino=False),
            consumi.URLS[latest]["provincia"][0]: _archive(latest, torino_months=latest_months),
            consumi.URLS[previous]["regione"][0]: _archive(previous, with_torino=False),
            consumi.URLS[previous]["provincia"][0]: _archive(previous)}


def test_incomplete_latest_year_falls_back_one_year(tmp_path, capsys):
    latest = max(consumi.URLS)
    calls = []
    manifest = consumi.build(tmp_path / "out", municipalities=TOWNS, cache=tmp_path / "cache",
                             opener=_opener_for(_archives(range(1, 10)), calls))
    out = capsys.readouterr().out
    assert f"Anno {latest} incompleto per Torino" in out and f"provo l'anno precedente {latest - 1}" in out
    assert manifest["result"]["year"] == latest - 1 and manifest["year_fallback_from"] == latest
    assert manifest["result"]["torino_kwh"] == pytest.approx(2400)
    assert calls[-1] == consumi.URLS[latest - 1]["provincia"][0]


def test_complete_latest_year_is_used_without_fallback(tmp_path, capsys):
    latest = max(consumi.URLS)
    calls = []
    manifest = consumi.build(tmp_path / "out", municipalities=TOWNS, cache=tmp_path / "cache",
                             opener=_opener_for(_archives(range(1, 13)), calls))
    assert manifest["result"]["year"] == latest and manifest["year_fallback_from"] is None
    assert "incompleto" not in capsys.readouterr().out and len(calls) == 2


def test_explicit_incomplete_year_is_still_blocked(tmp_path):
    latest = max(consumi.URLS)
    with pytest.raises(consumi.Blocked, match=f"anno {latest} incompleto"):
        consumi.build(tmp_path / "out", year=latest, municipalities=TOWNS, cache=tmp_path / "cache",
                      opener=_opener_for(_archives(range(1, 10)), []))
    assert not (tmp_path / "out").exists()
