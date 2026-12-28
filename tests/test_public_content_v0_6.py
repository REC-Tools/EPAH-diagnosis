from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request

import pytest

from epah_diagnosis import https_open, sheet_review_v0_6
from epah_diagnosis.public_content import text_problems
from epah_diagnosis.questionnaire.check import check_rows
from epah_diagnosis.questionnaire.schema import columns, load_municipalities, load_schema

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_public_content", ROOT / "scripts/check_public_content.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


@pytest.mark.parametrize("text, kind", [
    ("RSSMRA80A01H501U", "codice fiscale"), ("rssmra80a01h50mu", "codice fiscale"),
    ("id_RSSMRAULA01H501U", "codice fiscale"),
    ("IT60X0542811101000000123456", "IBAN"), ("IT60 X054 2811 1010 0000 0123 456", "IBAN"),
    ("mario@posta.it", "indirizzo e-mail"), ("+39 333 1234567", "numero di telefono"),
    ("0039 06 12345678", "numero di telefono"), ("tel.0039 333 1234567", "numero di telefono"),
    ("2.+39 333 1234567", "numero di telefono"),
    ("sk-" + "ant-api03-" + "a" * 30, "chiave di accesso"),
    ("-----BEGIN " + "RSA PRIVATE KEY-----", "chiave di accesso"),
])
def test_private_content_is_recognised(text, kind):
    assert text_problems(f"prima {text} dopo") == [kind]


@pytest.mark.parametrize("text", [
    "protocollo@atc.torino.it", "nome@example.org", "001003;333.123;2024", "a" * 64,
    "550e8400-e29b-41d4-a716-446655440000", "responsabilmente",
    "L 362.003906 276.159656 \nL 324.003977 197.665535",  # coordinates of a map
    '<img src="data:image/png;base64,/RSSMRA80A01H501U/">',
])
def test_ordinary_content_is_accepted(text):
    assert text_problems(text) == []


def _answer(response_id):
    schema, towns = load_schema(), load_municipalities()
    row = {q["id"]: q["values"][0]["value"] if q.get("values") else "" for q in schema["questions"]}
    row |= {"response_id": response_id, "municipality_istat": min(towns)}
    return check_rows(columns(schema), [[row[c] for c in columns(schema)]], schema, towns)


@pytest.mark.parametrize("value", ["id_RSSMRA80A01H501U", "RSSMRA80A01H50MU", "IT60X0542811101000000123456"])
def test_questionnaire_refuses_an_identifier_that_names_a_person(value):
    result = _answer(value)
    assert result["blocked"] and value not in str(result["blocked"] + result["errors"])


@pytest.mark.parametrize("value", ["a8f3-xyz", "550e8400-e29b-41d4-a716-446655440000"])
def test_questionnaire_accepts_random_identifiers(value):
    result = _answer(value)
    assert not result["blocked"] and not result["errors"]


@pytest.mark.parametrize("url", ["http://www.istat.it/x.zip", "file:///etc/passwd", "ftp://example.org/x"])
def test_only_https_addresses_are_opened(url):
    for opener in (https_open.urlopen, https_open.urlopen_with_key):
        with pytest.raises(URLError, match="non HTTPS"):
            opener(Request(url))


def _redirect(handler, target):
    request = Request("https://example.org/a", headers={"x-api-key": "finta"})
    return handler.redirect_request(request, None, 302, "Found", {}, target)


def test_redirects_stay_on_https_and_never_carry_a_key():
    assert _redirect(https_open._HttpsRedirects(), "https://example.com/b").full_url == "https://example.com/b"
    with pytest.raises(URLError, match="non HTTPS"):
        _redirect(https_open._HttpsRedirects(), "http://example.com/b")
    with pytest.raises(URLError, match="chiave"):
        _redirect(https_open._NoRedirects(), "https://example.com/b")


def test_sheet_review_uses_the_opener_without_redirects(monkeypatch):
    def refuse(request, timeout):
        raise URLError("reindirizzamento rifiutato")
    monkeypatch.setattr(sheet_review_v0_6, "urlopen_with_key", refuse)
    with pytest.raises(ValueError, match="reindirizzamento rifiutato"):
        sheet_review_v0_6.http_call("GET", "https://example.org/", "finta")


def test_modules_do_not_open_addresses_without_the_https_check():
    # These four check the final address themselves, or restrict the redirects.
    own_check = {"https_open.py", "open_energy_intake.py", "priority_source_audit.py",
                 "accessibility_source_intake.py", "building_stock_source_audit.py"}
    direct = [p.name for p in (ROOT / "src").rglob("*.py") if p.name not in own_check
              and any(s in p.read_text(encoding="utf-8")
                      for s in ("urllib.request.urlopen", "import Request, urlopen", "request import urlopen"))]
    assert direct == []


def test_repository_has_no_private_content():
    assert guard.scan(ROOT) == {}


def test_guard_names_the_file_but_not_the_value(tmp_path, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    files = {"nota.md": "RSSMRA80A01H501U", "riservato/a.csv": "x", ".env": "A=1", "export.xlsx": "PK",
             "conteggi.csv": "istat_code,domanda_id\n1,2\n", "ok.md": "testo"}
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert guard.main(["--root", str(tmp_path)]) == 0  # nothing staged yet
    subprocess.run(["git", "-C", str(tmp_path), "add", "-f", "."], check=True)
    assert guard.main(["--root", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert all(name in output for name in files if name != "ok.md")
    assert "ok.md" not in output and "RSSMRA" not in output
