"""Stop private content before it is committed: keys, personal data, questionnaire files.

Reads only the files tracked or staged in Git, changes nothing and prints only the file
and the kind of problem, never the value. Exit 1 when something must be removed.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from epah_diagnosis.public_content import (  # noqa: E402
    in_reserved_folder, pdf_text, questionnaire_problems, text_problems)

IMAGES = {".png", ".jpg", ".jpeg", ".ico", ".woff2"}
KEY_FILES = {".env", ".cdsapirc", ".netrc", "id_rsa", "id_ed25519"}
KEY_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
# They may hold row-level data and cannot be read as text.
CONTAINERS = {".xlsx", ".xls", ".ods", ".zip", ".7z", ".gz", ".db", ".sqlite", ".sav", ".parquet"}
# Invented values that the tests need. Only these files and only these kinds.
EXCEPTIONS = {
    "tests/test_sheet_review_v0_6.py": {"chiave di accesso"},
    "tests/test_open_energy_intake.py": {"indirizzo e-mail"},
    "tests/test_pages_site_v0_5.py": {"codice fiscale", "indirizzo e-mail"},
    "tests/test_public_content_v0_6.py": {"codice fiscale", "IBAN", "indirizzo e-mail", "numero di telefono"},
    "tests/test_questionnaire_robustness_v0_5.py": {"codice fiscale"},
}


def tracked(root: Path) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached"], capture_output=True, check=False)
    if done.returncode:
        raise RuntimeError("git ls-files non riuscito: " + done.stderr.decode("utf-8", "replace").strip())
    return [name for name in done.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


def file_problems(root: Path, name: str) -> list[str]:
    path, pure = root / name, PurePosixPath(name)
    suffix = pure.suffix.lower()
    if in_reserved_folder(name):
        return ["file della cartella riservata"]
    if pure.name.lower() in KEY_FILES or pure.name.lower().startswith(".env.") or suffix in KEY_SUFFIXES:
        return ["file di chiavi o password"]
    if suffix in CONTAINERS:
        return ["foglio di calcolo o archivio: può contenere dati originali"]
    if suffix in IMAGES or not path.is_file():
        return []
    if suffix == ".pdf":
        try:
            return text_problems(pdf_text(path))
        except ValueError as exc:
            return [str(exc)]
    text = path.read_text(encoding="utf-8", errors="replace")
    return text_problems(text) + questionnaire_problems(name, text)


def scan(root: Path) -> dict[str, list[str]]:
    found = {}
    for name in tracked(root):
        problems = [p for p in file_problems(root, name) if p not in EXCEPTIONS.get(name, ())]
        if problems:
            found[name] = problems
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="Cartella del repository Git")
    args = parser.parse_args(argv)
    try:
        found = scan(args.root)
    except (OSError, RuntimeError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2
    for name, problems in found.items():
        print(f"NON PUBBLICARE {name}: {', '.join(problems)}")
    if found:
        print("Togliere i file dal commit con 'git restore --staged <file>'. Una chiave già pubblicata "
              "va revocata: cancellarla dal repository non basta.")
        return 1
    print("OK: nessuna chiave, dato personale o file del questionario riconosciuto fra i file versionati.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
