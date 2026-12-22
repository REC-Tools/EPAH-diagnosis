"""Cut downloads: a real local server declares more bytes than it sends. Synthetic data only."""
from __future__ import annotations

import http.client
import importlib.util
import io
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import urlopen

import pytest

from epah_diagnosis import bus_frequency_v0_5 as bus
from epah_diagnosis import bus_stops_1km_v0_5 as bus_1km
from epah_diagnosis import bus_stops_v0_5 as stops
from epah_diagnosis import fonte_anziani_80_v0_5 as anziani
from epah_diagnosis import fonte_consumi_elettrici_v0_5 as consumi
from epah_diagnosis import fonte_decessi_stagionali_v0_5 as decessi
from epah_diagnosis import fonte_redditi_mef_v0_5 as redditi
from epah_diagnosis import fonte_tensione_abitativa_v0_5 as tensione
from epah_diagnosis import fonte_urbanizzazione_v0_5 as urbanizzazione
from epah_diagnosis import housing_sections_bridge_v0_5 as housing
from epah_diagnosis import istat_household_intake_v0_5 as famiglie
from epah_diagnosis import download as dl

URL = "https://fonte.example/file.zip"


def _zip(size: int = 5000) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("dati.csv", "x" * size)
    return buffer.getvalue()


@pytest.fixture
def server():
    """`serve(body, cut)` gives an opener whose answer declares `body` and sends `cut` bytes fewer."""
    class Handler(BaseHTTPRequestHandler):
        body, cut, calls = b"", 0, 0

        def do_GET(self):
            Handler.calls += 1
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.body)))
            self.end_headers()
            self.wfile.write(self.body[:len(self.body) - self.cut])

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def serve(body, cut=0):
        Handler.body, Handler.cut, Handler.calls = body, cut, 0
        opener = lambda request, timeout=None: urlopen(f"http://127.0.0.1:{httpd.server_port}/", timeout=10)  # noqa: E731
        opener.calls = lambda: Handler.calls
        return opener
    yield serve
    httpd.shutdown()
    httpd.server_close()


def _h46(target, opener, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "acquire_h46_istat_sdmx_v0_3.py"
    spec = importlib.util.spec_from_file_location("acquire_h46", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "urlopen", opener)
    module.fetch_one(URL, target, "text/csv", 10)


SOURCES = {
    "anziani-80": lambda t, o, m: anziani.download(URL, opener=o),
    "redditi-mef": lambda t, o, m: redditi.download(URL, opener=o),
    "urbanizzazione": lambda t, o, m: urbanizzazione.download(URL, opener=o),
    "tensione-abitativa": lambda t, o, m: tensione.fetch(URL, o),
    "consumi-elettrici": lambda t, o, m: consumi.download(URL, t, opener=o),
    "decessi-stagionali": lambda t, o, m: decessi.download(URL, t, o),
    "frequenza-bus": lambda t, o, m: bus.download(URL, t, o),
    "istat-famiglie": lambda t, o, m: famiglie._fetch(URL, t, "text/csv", 10, o),
    "h46": _h46,
}


@pytest.mark.parametrize("name", SOURCES)
def test_every_source_refuses_a_file_cut_by_one_byte(name, server, tmp_path, monkeypatch):
    target = tmp_path / "file.zip"
    SOURCES[name](target, server(_zip()), monkeypatch)
    target.unlink(missing_ok=True)
    body = _zip()
    with pytest.raises(dl.IncompleteDownload, match=f"ricevuti {len(body) - 1} byte su {len(body)}"):
        SOURCES[name](target, server(body, cut=1), monkeypatch)
    assert list(tmp_path.iterdir()) == []  # no half file left behind


@pytest.mark.parametrize("module", [stops, bus_1km, housing])
def test_commands_that_download_inside_build_leave_no_output(module, server, tmp_path, monkeypatch):
    out = tmp_path / "out"
    if module is bus_1km:
        monkeypatch.setattr(module, "_stop_pages", lambda *args: ([], {}))
    with pytest.raises(dl.IncompleteDownload):
        module.build(out, opener=server(_zip(), cut=1))
    assert list(tmp_path.iterdir()) == []


def test_damaged_cache_is_downloaded_again_and_a_good_one_is_kept(server, tmp_path, capsys):
    target = tmp_path / "file.zip"
    target.write_bytes(_zip()[:2000])
    opener = server(_zip())
    consumi.download(URL, target, opener=opener)
    assert target.read_bytes() == _zip() and opener.calls() == 1
    assert "guasto, lo riscarico" in capsys.readouterr().out
    consumi.download(URL, target, opener=opener)
    assert opener.calls() == 1


def test_regional_bus_feed_retries_a_cut_answer(server, tmp_path):
    waits, opener = [], server(_zip(), cut=1)
    with pytest.raises(dl.IncompleteDownload):
        bus.download_regional(tmp_path / "feed.zip", opener, attempts=3, sleep=waits.append)
    assert len(waits) == 2 and list(tmp_path.iterdir()) == []


def test_size_limit_and_broken_connection():
    class Answer(io.BytesIO):
        headers = {}

    with pytest.raises(ValueError, match="oltre 1 MB"):
        dl.read_all(Answer(b"x" * (dl.CHUNK + 1)), URL, dl.CHUNK)
    declared = Answer(b"")
    declared.headers = {"Content-Length": str(dl.CHUNK + 1)}
    with pytest.raises(ValueError, match="oltre 1 MB"):
        dl.read_all(declared, URL, dl.CHUNK)

    class Dropped(Answer):
        def read(self, size=-1):
            raise http.client.IncompleteRead(b"", 10)

    with pytest.raises(OSError, match="connessione caduta"):
        dl.read_all(Dropped(), URL, dl.CHUNK)
    assert dl.read_all(Answer(b"senza lunghezza dichiarata"), URL, dl.CHUNK) == b"senza lunghezza dichiarata"
