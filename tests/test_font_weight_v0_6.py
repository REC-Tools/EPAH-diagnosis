"""Charts use a font weight that the bundled DejaVu Sans has (#290 punto 4).

DejaVu Sans has no "semibold": matplotlib fell back to 700 and printed
"findfont: Failed to find font weight semibold" at every synthetic example.
"bold" (700) gives the same picture without the warning.
"""
from __future__ import annotations

from pathlib import Path
import re

SRC = Path(__file__).resolve().parents[1] / "src" / "epah_diagnosis"


def test_no_matplotlib_semibold_weight_in_sources():
    offenders = [f"{path.name}:{number}"
                 for path in sorted(SRC.rglob("*.py"))
                 for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if re.search(r"""weight\s*=\s*["']semibold["']""", line)]
    assert offenders == []
