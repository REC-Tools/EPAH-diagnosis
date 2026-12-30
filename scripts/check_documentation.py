"""Offline checks for links, script references and the declared software version.

Only local Markdown destinations are checked; network URLs and heading anchors
are intentionally outside scope. No project files are changed by this check.
"""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = (
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "docs/index.md",
    ROOT / "docs/operational_guide.md",
    ROOT / "docs/script_reference.md",
    ROOT / "docs/v0_1_owner_accepted_release.md",
    ROOT / "docs/release_v0_1_scope_27.md",
    ROOT / "docs/archive/README.md",
    ROOT / "docs/indicator_catalog.md",
    ROOT / "docs/diagnostic_maps.md",
    ROOT / "docs/release_v0_1.md",
    ROOT / "docs/framework.md",
    ROOT / "docs/pipeline.md",
    ROOT / "docs/indicator_completion_criteria.md",
    ROOT / "docs/data_contract.md",
    ROOT / "docs/provenance.md",
    ROOT / "docs/automated_technical_pipeline.md",
    ROOT / "docs/ci_workflows.md",
    ROOT / "docs/nota_decisioni_gruppo_di_lavoro.md",
    ROOT / "docs/releases/v0.2.0.md",
    ROOT / "docs/releases/v0.3.0.md",
    ROOT / "docs/releases/v0.4.0.md",
    ROOT / "docs/releases/v0.5.0.md",
    ROOT / "docs/releases/v0.6.0.md",
    ROOT / "docs/releases/v0.6.1.md",
    ROOT / "docs/releases/v0.7.0.md",
    ROOT / "docs/v0_3_visual_atlas.md",
    ROOT / "docs/v0_3_h03_annual_hdd_candidate.md",
    ROOT / "docs/v0_3_h03_nwioi_netcdf_extraction.md",
    *sorted((ROOT / "docs").glob("v0_4_*.md")),
    *sorted((ROOT / "docs").glob("v0_5_*.md")),
    *sorted((ROOT / "docs").glob("v0_6_*.md")),
)
# Detect specific superseded release assertions in CURRENT documentation only.
# Dated archive/review material is intentionally excluded from this check.
CURRENT_STATUS_DOCUMENTS = frozenset({
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "docs/index.md",
    ROOT / "docs/operational_guide.md",
    ROOT / "docs/framework.md",
    ROOT / "docs/pipeline.md",
    ROOT / "docs/indicator_completion_criteria.md",
    ROOT / "docs/data_contract.md",
    ROOT / "docs/provenance.md",
    ROOT / "docs/diagnostic_maps.md",
    ROOT / "docs/script_reference.md",
})
STALE_RELEASE_CLAIMS = (
    re.compile(r"\bcatalogo\s+(?:metodologico\s+)?di\s+otto\s+voci\b", re.I),
    re.compile(r"\bmatrice\s+(?:applicativa\s+)?(?:attuale\s+)?(?:contiene|di)\s+81\s+righe\b", re.I),
    re.compile(r"\bmaturit[aà]\s+.*?\b(?:PR\s+B|non\s+ancora\s+implementata)\b", re.I),
    re.compile(r"(?<![\w/])scripts/(?:build_municipality_comparison|build_multidimensional_overlap|generate_overlap_map)\.py\b"),
)


# Pages whose sentences on the current software version must match pyproject.toml.
VERSION_DOCUMENTS = CURRENT_STATUS_DOCUMENTS | {
    ROOT / "docs/v0_4_architecture.md",
    ROOT / "docs/nota_decisioni_gruppo_di_lavoro.md",
}
SOFTWARE_VERSION = tomllib.loads(
    (ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
# "software stabile è vX.Y.Z" and "Percorso corrente: software vX.Y.Z", bold or not.
# Sentences about a past release ("la v0.2.0 è stata pubblicata") do not match.
VERSION_CLAIMS = (
    re.compile(r"\bsoftware\s+(?:stabile|corrente)[*:]*\s+(?:(?:è|e['’]|resta|rimane)[*:]*\s+)?"
               r"(?:la\s+)?(?:versione\s+)?[*`]*v?(\d+\.\d+\.\d+)", re.I),
    re.compile(r"\bsoftware\s+è\s+alla\s+versione\s+[*`]*v?(\d+\.\d+\.\d+)", re.I),
    re.compile(r"\b(?:percorso|riferimento|stato)\s+corrente[*:]+\s+(?:software\s+)?[*`]*"
               r"v?(\d+\.\d+\.\d+)", re.I),
)


def wrong_version_claims(contents: str, version: str) -> list[str]:
    return [f"declares v{found} as the current software, pyproject.toml has v{version}"
            for pattern in VERSION_CLAIMS for found in pattern.findall(contents)
            if found != version]


def stale_release_claims(contents: str) -> list[str]:
    return [f"outdated current-release assertion: {pattern.pattern}"
            for pattern in STALE_RELEASE_CLAIMS if pattern.search(contents)]


# Frozen release notes may cite release gates removed after publication
# (December 2026); their links are still checked, their script names are not.
HISTORICAL_RELEASE_NOTES = frozenset((ROOT / "docs/releases").glob("v*.md"))

MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
SCRIPT_REFERENCE = re.compile(r"(?<![\w/])scripts/(?:[a-z0-9_]+/)*[a-z0-9_]+\.py\b")


def problems_for_document(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"{path.relative_to(ROOT)}: missing documentation file"]
    contents = path.read_text(encoding="utf-8")
    if path in CURRENT_STATUS_DOCUMENTS:
        errors.extend(f"{path.relative_to(ROOT)}: {message}"
                      for message in stale_release_claims(contents))
    if path in VERSION_DOCUMENTS:
        errors.extend(f"{path.relative_to(ROOT)}: {message}"
                      for message in wrong_version_claims(contents, SOFTWARE_VERSION))
    for match in MARKDOWN_LINK.finditer(contents):
        dest = match.group(1).split()[0].split("#", 1)[0]
        if not dest or dest.startswith(("https://", "http://", "mailto:", "#")):
            continue
        target = (path.parent / dest).resolve()
        if not target.is_relative_to(ROOT) or not target.exists():
            errors.append(f"{path.relative_to(ROOT)}: invalid local link {dest!r}")
    if path in HISTORICAL_RELEASE_NOTES:
        return errors
    for match in SCRIPT_REFERENCE.finditer(contents):
        dest = match.group(0)
        if not (ROOT / dest).is_file():
            errors.append(f"{path.relative_to(ROOT)}: missing script {dest}")
    return errors


def main() -> int:
    errors = [error for file in DOCUMENTS for error in problems_for_document(file)]
    if errors:
        for error in errors:
            print("ERROR:", error)
        return 1
    print(f"Documentation references valid ({len(DOCUMENTS)} pages, offline).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
