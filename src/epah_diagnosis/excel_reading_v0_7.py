"""Open an Excel source file, or explain in one sentence why it cannot be read."""
from __future__ import annotations

from openpyxl import load_workbook


def open_workbook(source, name: str = "il file"):
    """Read-only workbook with values, from a path or a binary stream.

    openpyxl raises unrelated types on wrong or damaged files (InvalidFileException,
    BadZipFile, KeyError, ParseError, AttributeError): all become one ValueError.
    """
    try:
        return load_workbook(source, read_only=True, data_only=True)
    except (OSError, MemoryError):  # missing or locked file, not a damaged one
        raise
    except Exception as exc:
        raise ValueError(f"{name} non è un file XLSX leggibile (danneggiato o di un altro formato): {exc}") from exc
