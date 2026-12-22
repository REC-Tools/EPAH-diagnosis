"""Current-doc claims, historical archive and v0.2 release boundaries."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVED = (
    "pipeline_audit.md",
    "pipeline_dependencies.md",
    "finalizer_id_alignment.md",
    "legacy_indicator_id_migration.md",
    "priority_81_promotion_20261029.md",
)


def load_checker():
    spec = importlib.util.spec_from_file_location(
        "epah_docs_audit", ROOT / "scripts" / "check_documentation.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_outdated_pipeline_documents_are_archived_not_lost() -> None:
    for basename in ARCHIVED:
        assert not (ROOT / "docs" / basename).exists()
        path = ROOT / "docs" / "archive" / "2026-10" / basename
        assert path.is_file()
        assert "ARCHIVIO" in path.read_text(encoding="utf-8")


def test_current_docs_have_no_known_superseded_release_claims() -> None:
    checker = load_checker()
    for path in checker.CURRENT_STATUS_DOCUMENTS:
        assert path.exists(), str(path)
        assert checker.stale_release_claims(path.read_text(encoding="utf-8")) == [], str(path)


def test_stale_detector_rejects_historical_instructions() -> None:
    checker = load_checker()
    for snippet in (
        "catalogo metodologico di otto voci",
        "matrice attuale contiene 81 righe",
        "maturità proposta per la PR B e non ancora implementata",
        "python scripts/generate_overlap_map.py",
    ):
        assert checker.stale_release_claims(snippet), snippet
    assert not checker.stale_release_claims(
        "Catalogo canonico: nove indicatori, matrice di 243 righe; "
        "software v0.2.0, ricerca v0.3 sperimentale."
    )


def test_framework_describes_9_by_27_and_experimental_methodology() -> None:
    framework = (ROOT / "docs/framework.md").read_text(encoding="utf-8")
    pipeline = (ROOT / "docs/pipeline.md").read_text(encoding="utf-8")
    assert "243 righe" in framework
    assert "nove indicatori" in framework
    assert "EXPERIMENTAL" in framework
    assert "methodological_maturity" in pipeline
    assert "v0.2.0" in pipeline


def test_archive_cross_links_point_to_actual_files() -> None:
    checker = load_checker()
    for basename in ARCHIVED:
        path = ROOT / "docs/archive/2026-10" / basename
        assert checker.problems_for_document(path) == [], str(path)


def test_current_migration_is_not_advertised_as_routine() -> None:
    instructions = (ROOT / "docs/operational_guide.md").read_text(encoding="utf-8")
    archive = (ROOT / "docs/archive/README.md").read_text(encoding="utf-8")
    assert "scripts/migrate_legacy_indicator_ids.py" not in instructions
    assert "non eseguirlo come manutenzione corrente" in archive


def test_declared_software_version_must_match_pyproject() -> None:
    checker = load_checker()
    wrong = (
        "Il software stabile è v0.4.0 (solo sorgenti).",
        "Il software stabile è **v0.2.0** (output tecnici).",
        "Il software stabile e' v0.4.0.",
        "**Percorso corrente: software v0.3.0.** I prodotti sono invariati.",
        "**Riferimento corrente: software v0.3.0** (invariati).",
        "**Stato corrente: v0.4.0 software stabile (solo sorgenti).**",
        "Il software\nstabile è v0.4.0.",
        "Il software stabile è la v0.4.0.",
        "Il software stabile è la versione v0.4.0.",
        "Software stabile: v0.4.0.",
        "Software stabile v0.4.0; questo incremento prepara la v0.5.",
        "Il software stabile resta v0.3.0.",
        "Il **software stabile** è v0.4.0.",
        "Il software stabile è `v0.4.0`.",
        "Il software stabile è 0.4.0.",
        "**Percorso corrente**: software v0.4.0",
        "Il software è alla versione v0.4.0 (solo sorgenti).",
    )
    for snippet in wrong:
        assert checker.wrong_version_claims(snippet, "0.5.0"), snippet
        right = snippet
        for old in ("0.2.0", "0.3.0", "0.4.0"):
            right = right.replace(old, "0.5.0")
        assert checker.wrong_version_claims(right, "0.5.0") == [], right


def test_historical_version_sentences_are_not_reported() -> None:
    checker = load_checker()
    for snippet in (
        "La v0.2.0 è stata pubblicata a ottobre.",
        "Il software v0.2.0 genera manifest e controlli di integrità.",
        "La v0.2.0 è **stabile come software**, non come diagnosi approvata.",
        "I workflow di release v0.2.0–v0.5.0 sono stati rimossi.",
        "Ridurre il debito senza rompere la v0.2.0 (software stabile), il pilota v0.1.",
        "Il software v0.4.0 è distribuito separatamente come soli sorgenti.",
    ):
        assert checker.wrong_version_claims(snippet, "0.5.0") == [], snippet


def test_version_check_runs_on_status_documents_and_architecture(tmp_path, monkeypatch) -> None:
    checker = load_checker()
    architecture = ROOT / "docs/v0_4_architecture.md"
    assert architecture in checker.VERSION_DOCUMENTS
    assert ROOT / "docs/nota_decisioni_gruppo_di_lavoro.md" in checker.VERSION_DOCUMENTS
    assert checker.CURRENT_STATUS_DOCUMENTS <= checker.VERSION_DOCUMENTS
    assert checker.VERSION_DOCUMENTS <= set(checker.DOCUMENTS)

    page = tmp_path / "page.md"
    page.write_text("Il software stabile è v0.0.1.\n", encoding="utf-8")
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    assert checker.problems_for_document(page) == []
    monkeypatch.setattr(checker, "VERSION_DOCUMENTS", frozenset({page}))
    problems = checker.problems_for_document(page)
    assert len(problems) == 1 and "v0.0.1" in problems[0]


def test_v0_6_pages_are_checked() -> None:
    checker = load_checker()
    pages = set((ROOT / "docs").glob("v0_6_*.md"))
    assert pages
    assert pages <= set(checker.DOCUMENTS)
