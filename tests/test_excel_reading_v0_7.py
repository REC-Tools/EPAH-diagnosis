"""A damaged or wrong Excel file ends with BLOCKED, never with a traceback (synthetic, no network)."""
from __future__ import annotations

import io
from pathlib import Path
import zipfile

from openpyxl import Workbook
import pytest

from epah_diagnosis import workflow_cli as cli


def _workbook() -> bytes:
    book, buffer = Workbook(), io.BytesIO()
    book.active.append(["PROCOM", "SEZ21_ID", "A2", "A3", "A8"])
    book.save(buffer)
    return buffer.getvalue()


def _with_member(name: str, content: bytes | None) -> bytes:
    """The same workbook with one internal file replaced, or removed when ``content`` is None."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(_workbook())) as source, zipfile.ZipFile(buffer, "w") as target:
        for member in source.namelist():
            if member != name:
                target.writestr(member, source.read(member))
            elif content is not None:
                target.writestr(member, content)
    return buffer.getvalue()


def _blocked(capsys, tmp_path: Path, command: str, option: str, path: Path, *extra) -> str:
    out_dir = tmp_path / "uscita"
    with pytest.raises(SystemExit) as stop:
        cli.main(["fonti", command, "--out-dir", str(out_dir), option, str(path), *extra])
    err = capsys.readouterr().err
    assert stop.value.code == 2 and err.startswith("BLOCKED: ") and not out_dir.exists()
    return err


@pytest.mark.parametrize("name", ["Dati regionali 2023.zip", "città.csv"])
def test_abitazioni_with_a_file_that_is_not_excel_is_blocked(tmp_path, capsys, name):
    path = tmp_path / name
    path.write_bytes(b"PROCOM;A2\n1007;3\n")
    err = _blocked(capsys, tmp_path, "abitazioni", "--xlsx", path)
    assert f"{name} non è un file XLSX leggibile" in err


def test_abitazioni_without_sheets_is_blocked(tmp_path, capsys):
    path = tmp_path / "senza fogli.xlsx"
    path.write_bytes(_with_member("xl/worksheets/sheet1.xml", None))
    assert "nessun foglio" in _blocked(capsys, tmp_path, "abitazioni", "--xlsx", path)


@pytest.mark.parametrize("member", ["xl/workbook.xml", "xl/worksheets/sheet1.xml"])
@pytest.mark.parametrize("command, option", [
    ("abitazioni", "--xlsx"), ("auto-euro4", "--file"), ("famiglie-straniere", "--file"),
    ("fibra", "--file"), ("urbanizzazione", "--file"), ("consumi-elettrici", "--file")])
def test_damaged_workbook_is_blocked(tmp_path, capsys, command, option, member):
    data = _with_member(member, b"<a><b")
    path = tmp_path / "file con spazi.xlsx"
    if command == "consumi-elettrici":  # this source reads workbooks inside a ZIP
        path = path.with_suffix(".zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("prelievi.xlsx", data)
    else:
        path.write_bytes(data)
    extra = ("--anno", "2024") if command == "urbanizzazione" else ()
    assert "non è un file XLSX leggibile" in _blocked(capsys, tmp_path, command, option, path, *extra)
