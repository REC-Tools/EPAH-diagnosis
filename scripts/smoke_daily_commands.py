"""Smoke test of the daily `epah` commands, for the Windows CI runner and the maintainer's PC.

Reader: the maintainer. Several daily commands failed only on Windows
(WinError 5 on directory publication, existing comuni.html, local paths in
site/). This script replays the daily chain on the synthetic example and fails
with the first command that misbehaves.

The commands write into work/ next to their own code, so they run on a temporary
copy of the repository files: the real work/ is never read, written or deleted, and
the script can be repeated at will. Files ignored by Git (work/, .venv/) are not copied.
The copy is removed at the end; after a failure it stays, and its path is printed.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from ast import literal_eval
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_NAME = "20990101-000000"


def copy_checkout(target: Path) -> None:
    """Copy the files Git knows or would add, uncommitted changes included; never work/ or site/."""
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    for name in filter(None, listed.split("\0")):
        source = ROOT / name
        if name.split("/")[0] in {"work", "site"} or not source.is_file():
            continue  # a deleted file is still listed until the deletion is committed
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / name)


def _environment(checkout: Path) -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": str(checkout / "src")}


def check_isolation(checkout: Path) -> None:
    """Stop unless Python loads the code of the copy, whose work/ is then the one in use."""
    done = subprocess.run([sys.executable, "-c", "import epah_diagnosis; print(ascii(epah_diagnosis.__file__))"],
                          cwd=checkout, env=_environment(checkout), capture_output=True, text=True, check=True)
    if not Path(literal_eval(done.stdout)).resolve().is_relative_to(checkout):
        raise SystemExit("FAIL: i comandi non usano la copia temporanea")


def run_epah(checkout: Path, *args: str, expect: int = 0, contains: str | None = None) -> str:
    command = [sys.executable, "-m", "epah_diagnosis.workflow_cli", *args]
    print("$ epah " + " ".join(args), flush=True)
    done = subprocess.run(command, cwd=checkout, env=_environment(checkout),
                          capture_output=True, text=True, encoding="utf-8")
    output = done.stdout + done.stderr
    print(output.rstrip()[-1500:], flush=True)
    if done.returncode != expect:
        raise SystemExit(f"FAIL: 'epah {' '.join(args)}' exit {done.returncode}, atteso {expect}")
    if "Traceback" in output:
        raise SystemExit(f"FAIL: traceback in 'epah {' '.join(args)}'")
    if contains and contains not in output:
        raise SystemExit(f"FAIL: '{contains}' assente nell'output di 'epah {' '.join(args)}'")
    return output


def replay(checkout: Path) -> None:
    epah = partial(run_epah, checkout)
    work = checkout / "work"
    check_isolation(checkout)  # before any command that writes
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
    # From here on the same run stands for one on real data: its marker is removed in this copy only.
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
            for root in (str(checkout), str(ROOT)):
                if root in text or root.replace("\\", "\\\\") in text:
                    raise SystemExit(f"FAIL: percorso locale in {path.relative_to(checkout)}")


def main() -> int:
    checkout = Path(tempfile.mkdtemp(prefix="epah-smoke-")).resolve()
    print(f"Copia temporanea: {checkout} (la cartella work/ del repository non viene toccata)", flush=True)
    try:
        copy_checkout(checkout)
        replay(checkout)
    except BaseException:
        print(f"Copia lasciata per il controllo: {checkout}", flush=True)
        raise
    shutil.rmtree(checkout, ignore_errors=True)  # only the folder created above
    print("OK: comandi quotidiani riusciti", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
