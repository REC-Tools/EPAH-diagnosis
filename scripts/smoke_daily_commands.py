"""Smoke test of the daily `epah` commands, meant for a clean Windows CI runner.

Reader: the maintainer. Several daily commands failed only on Windows
(WinError 5 on directory publication, existing comuni.html, local paths in
site/). This script replays the daily chain on the synthetic example in a
fresh checkout and fails with the first command that misbehaves.

It writes into work/ of the checkout (the site goes to work/smoke-site, not
to the committed site/), so it refuses to run when work/runs already exists:
never on the maintainer's real folders.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_NAME = "20990101-000000"


def epah(*args: str, expect: int = 0, contains: str | None = None) -> str:
    command = [sys.executable, "-m", "epah_diagnosis.workflow_cli", *args]
    print("$ epah " + " ".join(args), flush=True)
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    output = done.stdout + done.stderr
    print(output.rstrip()[-1500:], flush=True)
    if done.returncode != expect:
        raise SystemExit(f"FAIL: 'epah {' '.join(args)}' exit {done.returncode}, atteso {expect}")
    if "Traceback" in output:
        raise SystemExit(f"FAIL: traceback in 'epah {' '.join(args)}'")
    if contains and contains not in output:
        raise SystemExit(f"FAIL: '{contains}' assente nell'output di 'epah {' '.join(args)}'")
    return output


def main() -> int:
    work = ROOT / "work"
    if (work / "runs").exists():
        raise SystemExit("Rifiutato: work/runs esiste già; usare un checkout pulito")
    epah("--help", contains="aggiorna")
    epah("dati", "init")
    epah("dati", "inventario", contains="BLOCCANTE")
    epah("aggiorna", "--senza-sito", expect=2, contains="BLOCKED al passo 2")
    epah("fonti", "nessuna", expect=2, contains="fonti disponibili")

    example = work / "prova-sintetica"
    epah("examples", "synthetic", "--out-dir", str(example))
    # A run folder like `epah outputs run` makes, built from the synthetic hub.
    run = work / "runs" / RUN_NAME
    run.mkdir(parents=True)
    shutil.copytree(example / "hub", run / "hub")
    (run / "run.json").write_text(json.dumps({
        "status": "technical_review_incomplete", "scientific_approval": False,
        "publication_allowed": False, "plan": {"destination": str(run.resolve())}}), encoding="utf-8")

    # Test data are listed as such and never chosen or accepted for the site.
    site = work / "smoke-site"
    epah("runs", "elenco", contains="dati di prova")
    epah("dashboard", "comuni", "--senza-anteprime", expect=2, contains="Nessuna run riuscita")
    epah("sito", "prepara", "--run-dir", str(run), "--senza-anteprime", "--out-dir", str(site),
         expect=2, contains="dati di prova")
    # From here on the same run stands for one on real data: its marker is removed in this checkout only.
    for name in ("atlas_data.json", "atlas_manifest.json"):
        path = run / "hub" / "atlas" / name
        atlas = json.loads(path.read_text(encoding="utf-8"))
        atlas.pop("synthetic_fixture", None)
        path.write_text(json.dumps(atlas, ensure_ascii=False), encoding="utf-8")

    epah("runs", "elenco", contains=f"{RUN_NAME}  da completare")
    epah("dashboard", "comuni", "--senza-anteprime")
    epah("dashboard", "comuni", "--senza-anteprime")
    for name in ("comuni.html", "comuni-2.html"):
        if not (run / name).is_file():
            raise SystemExit(f"FAIL: {name} non creato")
    epah("sito", "prepara", "--senza-anteprime", "--out-dir", str(site), contains="Sito pronto")
    epah("sito", "prepara", "--senza-anteprime", "--out-dir", str(site), contains="Sito pronto")
    for path in site.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".json", ".csv", ".txt"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            if str(ROOT) in text or str(ROOT).replace("\\", "\\\\") in text:
                raise SystemExit(f"FAIL: percorso locale in {path.relative_to(ROOT)}")
    print("OK: comandi quotidiani riusciti", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
