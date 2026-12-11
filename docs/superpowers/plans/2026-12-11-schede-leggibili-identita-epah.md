# Schede leggibili e identità EPAH: piano

**Spec:** docs/superpowers/specs/2026-12-11-schede-leggibili-identita-epah-design.md
**Vincoli:** nessun valore cambiato in CSV e dati; niente punteggi o classifiche; nessun dato reale in repo.

## PR 1 · schede
1. `src/epah_diagnosis/sheet_text_v0_6.py` (nuovo, solo testo): `format_value(value, unit)`,
   `format_counts(numerator, denominator)`, `display_source(source)`, `comparisons(per_code)`,
   `comparison_text(row, summary)`, `ordered(records)`, `value_page_lines`, `source_page_lines`.
   Test prima: `tests/test_sheet_text_v0_6.py`.
2. `municipality_sheets_v0_4.py`: pagine valori (14 righe) e pagine fonti (28 voci).
3. `output_bundle_quality_v0_4.py`: la verifica PDF/CSV resta esatta, riga per riga, sul testo nuovo.

## PR 2 · identità e allegati
4. Loghi in `src/epah_diagnosis/assets/` con nota di licenza; intestazioni PDF e HTML.
5. Versione dal pacchetto al posto di "v0.4"; riga del progetto; nuova dicitura di bozza.
6. README.

## Casi da controllare
- Dato mancante in un Comune: resta mancante, il confronto dice su quanti Comuni.
- Valore zero: "0", non "mancante"; positivo minore di 0,05: "<0,1".
- Conteggi stimati con decimali: "circa".
- Nuovo gruppo di indicatori sconosciuto: compare col suo nome, non sparisce.
- Meno di due Comuni con il dato: nessun intervallo.
