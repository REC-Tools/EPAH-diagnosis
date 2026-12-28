"""The smoke test works on a copy that never contains the maintainer's work/."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "smoke_daily_commands", Path(__file__).resolve().parents[1] / "scripts/smoke_daily_commands.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


@pytest.fixture
def repository(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    for name in ("src/nuovo.py", "src/tolto.py", "site/index.html", "work/runs/20261228-100000/run.json"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(name, encoding="utf-8")
    (root / ".gitignore").write_text("/work/\n", encoding="utf-8")
    for command in (["init", "-q"], ["add", "src/tolto.py", "site"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    (root / "src/tolto.py").unlink()
    monkeypatch.setattr(smoke, "ROOT", root)
    monkeypatch.setattr(smoke.tempfile, "tempdir", str(tmp_path))
    return root


def _files(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_copy_has_the_current_code_but_not_work_nor_site(repository, tmp_path):
    smoke.copy_checkout(tmp_path / "copia")
    assert set(_files(tmp_path / "copia")) == {".gitignore", "src/nuovo.py"}


def test_it_can_be_repeated_with_existing_runs_and_leaves_work_alone(repository, tmp_path, monkeypatch):
    before = _files(repository / "work")
    seen = []
    monkeypatch.setattr(smoke, "replay", seen.append)
    assert smoke.main() == 0 and smoke.main() == 0
    assert _files(repository / "work") == before
    assert len(set(seen)) == 2 and not any(copy.exists() for copy in seen)


def test_it_stops_before_any_command_if_the_copy_is_not_in_use(tmp_path):
    with pytest.raises(SystemExit, match="copia temporanea"):
        smoke.check_isolation(tmp_path)  # no code here: Python would load the repository


def test_the_copy_stays_after_a_failure(repository, monkeypatch, capsys):
    def fail(checkout):
        raise SystemExit("FAIL: prova")
    monkeypatch.setattr(smoke, "replay", fail)
    with pytest.raises(SystemExit, match="FAIL"):
        smoke.main()
    kept = capsys.readouterr().out.rsplit("controllo: ", 1)[1].strip()
    assert Path(kept).is_dir() and _files(Path(kept))
