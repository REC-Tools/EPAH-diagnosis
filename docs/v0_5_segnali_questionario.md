# Segnali per scegliere i Comuni del questionario

Pagina `atlas/segnali.html` (con `atlas/segnali.json` e `atlas/segnali.csv`), scritta insieme alla pagina
Decisioni quando si genera la Dashboard per Comune (`epah dashboard comuni`,
`epah aggiorna`) e pubblicata con `epah sito prepara`.

**A chi serve:** al gruppo di lavoro che sceglie i Comuni da cui partire con il
questionario alle famiglie (Task 4 del piano di lavoro).

## Metodo

- Si usano **tutti gli indicatori dell'atlante insieme**, letti solo da `atlas_data.json`: il
  nucleo v0.4 e gli indicatori da fonti aperte approvati per l'atlante (dal piano v0.6 sono
  nell'atlante), senza distinzione.
- Il **verso** di ogni indicatore (da che parte sta il lato meno favorevole) viene dal catalogo
  `config/indicators.json`, che vale per primo, e per gli altri dal registro
  `docs/v0_5_versi_segnali.json` (deciso dal manutentore il 10 dicembre 2026):
  `higher` (valori alti sfavorevoli), `lower` (valori bassi sfavorevoli), `categoria`
  (categorie indicate) o `contesto` (non usato).
- Un Comune ha un **segnale** se il suo valore è nel quarto meno favorevole dei Comuni con un
  valore: pari o superiore al terzo quartile per `higher`, pari o inferiore al primo quartile per
  `lower` (`statistics.quantiles`, metodo `inclusive`); per `categoria`, se è in una categoria
  indicata. Con valori uguali il segnale può riguardare più di un quarto dei Comuni; una serie con
  lo stesso valore per tutti i Comuni non è usata.
- La tabella elenca i 27 Comuni per codice ISTAT, una colonna per indicatore.
  I segnali **non si pesano, non formano un punteggio e non formano una graduatoria**.
  Dalla v0.6 l'ultima colonna riporta, per ogni Comune, il conteggio dei segnali sugli
  indicatori con un dato ("3 su 18"), solo per tenere traccia (decisione del manutentore,
  14/12/2026): non ordina i Comuni e la tabella resta per codice ISTAT.
- **Serie identiche** (decisione del manutentore, 22/12/2026): due indicatori con gli stessi valori in tutti
  i Comuni, la stessa unità e lo stesso verso restano in due colonne ma contano **una volta sola**. Oggi vale
  per scuola superiore e ferrovia; l'intestazione della seconda colonna lo dice.
- **Pochi casi** (decisione del manutentore, 22/12/2026): un valore basato su pochi casi (meno di 100 persone,
  famiglie, abitazioni o certificati, meno di 20 gruppi termici) resta in tabella, conta come gli altri e
  porta l'avviso "⚠ pochi casi". Dalla v0.6.1 la [regola è unica](v0_6_pochi_casi.md) e vale anche per il nucleo. Un riquadro elenca tutti questi valori e dice quali danno un segnale.
- Gli indicatori di contesto o senza verso sono elencati come non usati.
  Un valore mancante è scritto "dato mancante", mai zero.

## Stampa e CSV

- **Stampa** (dal browser, "Stampa"): A4 orizzontale. La tabella è divisa in blocchi di 7
  indicatori, un blocco per foglio, con l'avviso di bozza tecnica ripetuto nell'intestazione.
- **CSV** (`segnali.csv`, collegato dalla pagina): una riga per Comune e indicatore usato,
  in ordine di codice ISTAT, senza totali né conteggi. Separatore `;`, virgola decimale,
  UTF-8 con BOM per Excel su Windows. Valori non arrotondati; "dato mancante" dove non c'è il
  valore, mai zero; i testi che inizierebbero una formula sono preceduti da un apostrofo.
  La colonna `stato` ripete che si tratta di una bozza tecnica; `avvertenza` riporta per intero la nota
  della fonte sui valori segnalati, compresi quelli che non riguardano il numero di casi.
- Il riquadro "Cosa non è coperto" elenca gli indicatori non usati, con il motivo, e i Comuni
  senza valore per ciascun indicatore usato.

La scelta dei Comuni spetta all'Unione Montana. Gli indicatori descrivono il
territorio, non misurano la povertà energetica delle famiglie. Lo stato resta
`technical_draft_do_not_publish`.

## Limiti

- Cambiare un verso è una decisione di metodo: si modifica il registro con una PR e la
  data della decisione.
- Gli indicatori delle fonti aperte entrano solo dopo una nuova run (`epah aggiorna` o
  `epah outputs run`), che li mette nell'atlante quando decisione e anteprima sono coerenti
  ([dettagli](v0_5_atlante_integrativi.md)).
- L'avviso "⚠ pochi casi" riguarda solo gli indicatori che contano casi: gli altri sono elencati nella
  [regola](v0_6_pochi_casi.md).

## Autorizzazioni degli enti

Le pagine Segnali e Decisioni mostrano il riquadro "Autorizzazioni degli enti", con gli
enti di cui si attende l'autorizzazione tramite procedimenti ufficiali. È solo un avviso:
non blocca nessun comando e non cambia lo stato delle uscite, che restano bozze tecniche.
Percorso: [enti del progetto](v0_6_enti_progetto.md).
