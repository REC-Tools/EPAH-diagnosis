"""Batch review of the municipal sheets: synthetic sheets, fake API, no network."""
from __future__ import annotations

import json

import pytest

from epah_diagnosis import sheet_review_v0_6 as review
from epah_diagnosis.municipality_sheets_v0_4 import build as build_sheets
from test_output_hub_v0_4 import prepare

KEY = "sk-ant-test-not-a-real-key"


@pytest.fixture()
def sheets(tmp_path):
    atlas, pack = prepare(tmp_path)
    return build_sheets(atlas, pack, tmp_path / "work" / "runs" / "one" / "sheets")


class FakeApi:
    def __init__(self, status="ended", results_url=review.API + "/v1/messages/batches/b1/results", lines=()):
        self.status, self.results_url, self.lines, self.calls = status, results_url, lines, []

    def __call__(self, method, url, key, body=None):
        self.calls.append((method, url, key, body))
        if method == "POST":
            return json.dumps({"id": "b1", "processing_status": "in_progress"}).encode()
        if url == self.results_url:
            return "\n".join(json.dumps(line) for line in self.lines).encode()
        return json.dumps({"id": "b1", "processing_status": self.status,
                           "results_url": self.results_url}).encode()


def answer(code, findings, stop="end_turn"):
    return {"custom_id": code, "result": {"type": "succeeded", "message": {
        "stop_reason": stop, "content": [{"type": "thinking", "thinking": ""},
                                         {"type": "text", "text": json.dumps({"rilievi": findings})}]}}}


def finding(quote, problem="Poco chiaro"):
    return {"gravita": "media", "tipo": "linguaggio", "citazione": quote,
            "problema": problem, "suggerimento": "Riscrivere"}


def test_one_request_per_sheet_with_only_the_sheet_text(sheets):
    requests, texts = review.build_requests(sheets)
    assert len(requests) == 27 and {r["custom_id"] for r in requests} == set(texts)
    first = requests[0]["params"]
    assert first["model"] == "claude-sonnet-5-5"
    assert first["output_config"]["format"]["type"] == "json_schema"
    assert texts[requests[0]["custom_id"]] in first["messages"][0]["content"]
    assert len(review.build_requests(sheets, only=["001001"])[0]) == 1
    with pytest.raises(ValueError, match="999999"):
        review.build_requests(sheets, only=["999999"])


def test_changed_or_foreign_files_are_not_sent(sheets):
    (sheets / "pdf" / "001001.pdf").write_bytes(b"%PDF-1.4 something else")
    with pytest.raises(ValueError, match="001001"):
        review.build_requests(sheets)
    with pytest.raises(ValueError, match="manifest"):
        review.build_requests(sheets.parent)


def test_dry_run_needs_no_key_and_no_network(sheets, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    api = FakeApi()
    assert review.main(["invia", "--schede", str(sheets), "--cartella", str(tmp_path / "rev"), "--prova"],
                       call=api) == 0
    assert not api.calls and "Costo massimo stimato" in capsys.readouterr().out


def test_sending_without_key_is_blocked(sheets, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    api = FakeApi()
    assert review.main(["invia", "--schede", str(sheets), "--cartella", str(tmp_path / "rev")], call=api) == 2
    assert not api.calls and "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_send_then_report_checks_quotes_and_lists_unreviewed(sheets, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    out = tmp_path / "rev"
    quote = "Tra i Comuni"
    api = FakeApi(lines=[
        answer("001001", [finding(quote), finding("frase che non esiste")]),
        answer("001002", [finding(quote)]),
        answer("001003", [], stop="max_tokens"),
        {"custom_id": "001004", "result": {"type": "errored"}},
    ])
    assert review.main(["invia", "--schede", str(sheets), "--cartella", str(out)], call=api) == 0
    assert api.calls[0][:2] == ("POST", review.API + "/v1/messages/batches")
    assert len(api.calls[0][3]["requests"]) == 27
    assert review.main(["risultati", "--cartella", str(out)], call=api) == 0
    report = next(out.glob("*/revisione.md")).read_text(encoding="utf-8")
    assert "Comuni: 001001, 001002" in report  # same remark grouped once
    assert report.count("citazione non trovata") == 1
    assert "001003" in report.split("Schede non controllate")[1]
    assert "001004" in report.split("Schede non controllate")[1]
    assert "001027" in report.split("Schede non controllate")[1]  # no answer at all
    written = "".join(p.read_text(encoding="utf-8") for p in out.rglob("*") if p.is_file())
    assert KEY not in written + capsys.readouterr().out


def test_still_running_and_foreign_results_address(sheets, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    out = tmp_path / "rev"
    review.main(["invia", "--schede", str(sheets), "--cartella", str(out)], call=FakeApi())
    assert review.main(["risultati", "--cartella", str(out)], call=FakeApi(status="in_progress")) == 0
    assert "ancora in corso" in capsys.readouterr().out
    foreign = FakeApi(results_url="https://example.org/results")
    assert review.main(["risultati", "--cartella", str(out)], call=foreign) == 2
    assert [url for _, url, _, _ in foreign.calls] == [review.API + "/v1/messages/batches/b1"]


def test_latest_generated_sheets_are_found(sheets, tmp_path):
    assert review.latest_sheets(tmp_path / "work") == sheets
    with pytest.raises(ValueError, match="epah aggiorna"):
        review.latest_sheets(tmp_path / "empty")
