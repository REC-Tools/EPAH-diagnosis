"""A second reader for the municipal sheets, through the Claude Message Batches API.

Sends only the text of sheets that the generator wrote (checked against their
manifest) and writes a list of remarks for the maintainer in `work/revisione/`.
It changes no output, approves nothing and ranks nothing. The API key is read
from ANTHROPIC_API_KEY and never written or printed.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

from pypdf import PdfReader

from .https_open import urlopen_with_key

API = "https://api.anthropic.com"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 8000
# USD per million tokens, Batch API, checked 2026-12-11: only for the estimate.
BATCH_INPUT_USD, BATCH_OUTPUT_USD = 1.0, 5.0

INSTRUCTIONS = """Sei il secondo lettore di una scheda comunale su indicatori territoriali \
collegati alla povertà energetica. La leggerà un amministratore di un piccolo Comune, non un tecnico.

Segnala solo problemi che si vedono nel testo della scheda:
- incoerenza: numeri, unità, anni o conteggi che si contraddicono (per esempio un valore fuori \
dall'intervallo minimo-massimo);
- linguaggio: parole o sigle che il lettore probabilmente non capisce;
- limite_mancante: un numero che si può fraintendere senza un'avvertenza che manca;
- classifica: frasi che fanno pensare a graduatorie, punteggi, priorità o numero di famiglie \
in povertà energetica;
- altro.

Non giudicare se i dati sono veri, non aggiungere informazioni esterne, non proporre classifiche.
Al massimo 8 rilievi, i più utili. In "citazione" copia esattamente un breve pezzo della scheda.
Se non c'è nulla da segnalare restituisci un elenco vuoto."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["rilievi"],
    "properties": {"rilievi": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["gravita", "tipo", "citazione", "problema", "suggerimento"],
        "properties": {
            "gravita": {"type": "string", "enum": ["alta", "media", "bassa"]},
            "tipo": {"type": "string",
                     "enum": ["incoerenza", "linguaggio", "limite_mancante", "classifica", "altro"]},
            "citazione": {"type": "string"},
            "problema": {"type": "string"},
            "suggerimento": {"type": "string"},
        }}}},
}


def _flat(text: str) -> str:
    return " ".join(text.split())


def latest_sheets(work: Path) -> Path:
    found = [p.parent for p in work.rglob("manifest.json")
             if p.parent.name == "sheets" and (p.parent / "pdf").is_dir()]
    if not found:
        raise ValueError(f"Nessuna cartella di schede in {work}: eseguire prima `epah aggiorna`")
    return max(found, key=lambda p: (p / "manifest.json").stat().st_mtime)


def build_requests(sheets: Path, *, only: list[str] | None = None) -> tuple[list[dict], dict[str, str]]:
    manifest = sheets / "manifest.json"
    if not manifest.is_file():
        raise ValueError(f"Manca il manifest delle schede in {sheets}")
    hashes = json.loads(manifest.read_text(encoding="utf-8")).get("outputs_sha256", {})
    listed = {Path(name).stem: name for name in hashes
              if name.startswith("pdf/") and name.endswith(".pdf")}
    if not listed:
        raise ValueError(f"Il manifest in {sheets} non elenca schede comunali")
    unknown = sorted(set(only or ()) - set(listed))
    if unknown:
        raise ValueError("Schede non presenti: " + ", ".join(unknown))
    requests, texts = [], {}
    for code in sorted(only or listed):
        path = sheets / listed[code]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != hashes[listed[code]]:
            raise ValueError(f"La scheda {code} non coincide con il manifest: rigenerare le schede")
        texts[code] = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        requests.append({"custom_id": code, "params": {
            "model": MODEL, "max_tokens": MAX_TOKENS, "system": INSTRUCTIONS,
            "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": "<scheda>\n" + texts[code] + "\n</scheda>"}],
        }})
    return requests, texts


def max_cost(requests: list[dict]) -> float:
    """Upper estimate: 3 characters per token and every answer at max_tokens."""
    characters = sum(len(json.dumps(r["params"], ensure_ascii=False)) for r in requests)
    return (characters / 3 * BATCH_INPUT_USD + len(requests) * MAX_TOKENS * BATCH_OUTPUT_USD) / 1e6


def http_call(method: str, url: str, key: str, body: dict | None = None) -> bytes:
    request = urllib.request.Request(
        url, method=method, data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urlopen_with_key(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise ValueError(f"L'API ha risposto {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise ValueError(f"API non raggiungibile: {error.reason}") from None


def _findings(line: dict) -> list[dict] | None:
    result = line.get("result", {})
    message = result.get("message", {})
    if result.get("type") != "succeeded" or message.get("stop_reason") != "end_turn":
        return None
    text = "".join(block.get("text", "") for block in message.get("content", [])
                   if block.get("type") == "text")
    try:
        return json.loads(text)["rilievi"]
    except (ValueError, KeyError, TypeError):
        return None


def report(lines: list[dict], texts: dict[str, str]) -> str:
    grouped: dict[tuple[str, str], dict] = {}
    reviewed = set()
    for line in sorted(lines, key=lambda item: item.get("custom_id", "")):
        code, found = line.get("custom_id"), _findings(line)
        if code not in texts or found is None:
            continue
        reviewed.add(code)
        for item in found:
            quoted = _flat(item["citazione"])
            entry = grouped.setdefault((item["tipo"], quoted), {**item, "codes": [], "verified": True})
            entry["codes"].append(code)
            entry["verified"] &= bool(quoted) and quoted in _flat(texts[code])
    order = {"alta": 0, "media": 1, "bassa": 2}
    entries = sorted(grouped.values(), key=lambda e: (order[e["gravita"]], -len(e["codes"])))
    out = ["# Revisione automatica delle schede", "",
           "Suggerimenti di un modello di IA da verificare: non sono correzioni né approvazioni.", "",
           f"Schede controllate: {len(reviewed)} su {len(texts)} · rilievi diversi: {len(entries)}", ""]
    for entry in entries:
        out += [f"## {entry['gravita']} · {entry['tipo']}", "",
                "> " + _flat(entry["citazione"])
                + ("" if entry["verified"] else "  (citazione non trovata nella scheda)"), "",
                entry["problema"], "", "Proposta: " + entry["suggerimento"], "",
                "Comuni: " + ", ".join(sorted(set(entry["codes"]))), ""]
    missing = sorted(set(texts) - reviewed)
    if missing:
        out += ["## Schede non controllate", "", ", ".join(missing), ""]
    return "\n".join(out)


def _key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise ValueError("Impostare la variabile ANTHROPIC_API_KEY in questa finestra del terminale")
    return key


def _latest_run(base: Path) -> Path:
    runs = sorted(p.parent for p in base.glob("*/batch.json"))
    if not runs:
        raise ValueError(f"Nessun invio registrato in {base}: usare prima `invia`")
    return runs[-1]


def main(argv: list[str] | None = None, *, call=http_call) -> int:
    parser = argparse.ArgumentParser(description="Revisione delle schede comunali con la Batch API")
    actions = parser.add_subparsers(dest="action", required=True)
    send = actions.add_parser("invia", help="Invia il testo delle schede")
    send.add_argument("--schede", type=Path, help="Cartella sheets/ (predefinita: la più recente in work/)")
    send.add_argument("--solo", nargs="+", metavar="CODICE", help="Solo questi codici ISTAT")
    send.add_argument("--prova", action="store_true", help="Mostra cosa verrebbe inviato, senza inviare")
    results = actions.add_parser("risultati", help="Scarica le risposte e scrive revisione.md")
    for sub in (send, results):
        sub.add_argument("--cartella", type=Path, default=Path("work/revisione"))
    args = parser.parse_args(argv)
    try:
        if args.action == "invia":
            sheets = args.schede or latest_sheets(Path("work"))
            requests, texts = build_requests(sheets, only=args.solo)
            print(f"Schede da {sheets}: {len(requests)}. Modello {MODEL}. "
                  f"Costo massimo stimato: {max_cost(requests):.2f} USD.")
            if args.prova:
                print("Prova: nulla è stato inviato.")
                return 0
            key = _key()
            batch = json.loads(call("POST", API + "/v1/messages/batches", key, {"requests": requests}))
            run = args.cartella / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            run.mkdir(parents=True)
            (run / "batch.json").write_text(json.dumps(
                {"batch_id": batch["id"], "model": MODEL, "sheets": str(sheets), "texts": texts},
                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Inviato: {batch['id']}. Più tardi: "
                  "uv run --locked python scripts/review_sheets_batch.py risultati")
            return 0
        run = _latest_run(args.cartella)
        sent = json.loads((run / "batch.json").read_text(encoding="utf-8"))
        key = _key()
        batch = json.loads(call("GET", f"{API}/v1/messages/batches/{sent['batch_id']}", key))
        if batch.get("processing_status") != "ended":
            print("Elaborazione ancora in corso: riprovare più tardi (può richiedere fino a 24 ore).")
            return 0
        url = batch.get("results_url") or ""
        if not url.startswith(API + "/"):
            raise ValueError("Indirizzo dei risultati inatteso: la chiave non viene inviata")
        lines = [json.loads(line) for line in call("GET", url, key).decode("utf-8").splitlines() if line]
        (run / "revisione.md").write_text(report(lines, sent["texts"]), encoding="utf-8")
        print(f"Scritto: {run / 'revisione.md'}")
        return 0
    except ValueError as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2
