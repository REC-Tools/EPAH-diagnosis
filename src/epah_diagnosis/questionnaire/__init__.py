"""Offline, GDPR-minded pipeline for local household-questionnaire data.

The answers are collected with KoboToolbox. This package defines the versioned
schema, writes the form to import there, an empty CSV template and an Italian
codebook, validates a CSV export and produces
small-cell-suppressed per-municipality counts. Row-level data never leaves
``work/dati-reali/riservato/``. Counts are descriptive, not prevalence.
"""
SCHEMA_VERSION = "0.1"
