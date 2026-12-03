# Identità visiva degli output HTML (CERS FERVORES × EPAH)

Tutte le pagine HTML (pagina iniziale degli output, atlante dei 27 Comuni,
Dashboard per Comune, schede, revisione, registro delle evidenze) usano lo
stesso foglio di stile, definito in `src/epah_diagnosis/brand_v0_5.py`.

| Ruolo | Colore | Origine |
| --- | --- | --- |
| Intestazione | `#1D3557` blu notte | fervores.it |
| Link e pulsanti attivi | `#0D47A1` blu | fervores.it |
| Filetto sotto l'intestazione, scritta "CERS FERVORES" | `#42A5F5` azzurro (solo decorativo) | marchio FERVORES |
| Testo | `#152737` | fervores.it |
| Avvisi "bozza tecnica", focus da tastiera | `#FFBE5C` ambra | sito EPAH |
| Sfondo e pannelli | `#F2F6FF`, bordi `#D1D9F1` | sito EPAH |

Caratteri: Montserrat per i titoli, Inter/Open Sans per il testo. Non vengono
scaricati font: se non sono installati si usano quelli di sistema, così le
pagine restano leggibili offline e rispettano la Content-Security-Policy.

Il foglio cambia solo la cornice (intestazione, pannelli, tabelle, avvisi):
valori, mappe e grafici restano quelli calcolati.
