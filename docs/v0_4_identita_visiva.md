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

## Mappe e grafici dell'atlante

- **Mappe di valori:** una sola tinta blu, dal chiaro (`#CFE2FB`, valori bassi)
  allo scuro (`#0B1F45`, valori alti), al posto della scala cividis. La
  luminosità scende in modo regolare e la tinta resta blu, quindi l'ordine si
  legge anche con difficoltà nel distinguere i colori e in stampa in grigi.
- **Comuni senza dato:** grigio `#E5E7EB` con tratteggio `///` e voce
  "Dato mancante (n)" in legenda, così non si confondono con i valori bassi.
- **Mappa SNAI:** le classi A–F mantengono i colori già usati nel pilota.
- **Confronti descrittivi:** punti blu `#0D47A1`, mediana tratteggiata blu notte,
  righe alternate azzurro pallido.

## PDF

Sintesi (`sintesi.pdf`), fascicolo di revisione (`review.pdf`) e schede dei 27
Comuni usano la stessa identità, disegnata da `src/epah_diagnosis/brand_pdf_v0_5.py`
con i colori di `brand_v0_5.py` (nessun colore nuovo):

- **Intestazione:** fascia blu notte con filetto azzurro sotto e la scritta
  "CERS FERVORES · Comunità Energetica Rinnovabile e Solidale" in maiuscolo
  spaziato, su ogni pagina.
- **Titoli:** blu notte; testo `#152737`; note e piè di pagina `#4A5B70`.
- **Tabelle e riquadri:** intestazione di tabella e riquadri dei numeri in
  azzurro pallido `#F2F6FF`, filetti `#D1D9F1`.
- **Avviso "BOZZA TECNICA":** riquadro con sfondo `#FFF6E5` e barra ambra
  `#FFBE5C` a sinistra.
- **Caratteri:** solo Helvetica, già incorporata in reportlab: nessun file di
  font e nessuna rete. Nel fascicolo di revisione le celle delle tabelle
  passano da 7 a 9 pt.

Testi, valori, collegamenti e numero di pagine non cambiano (sintesi 2 pagine,
ogni scheda 2 pagine). `tests/test_brand_pdf_v0_5.py` controlla colori, scritta
di marca, caratteri e numero di pagine su dati sintetici. L'impaginazione va
comunque guardata a occhio dopo ogni modifica: l'audit automatico non la verifica.
