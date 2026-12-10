# Atlante: indicatori da fonti aperte (ora nell'atlante unico)

Per il manutentore e per chi legge l'atlante dei 27 Comuni.

Dal 10 dicembre 2026 (decisione "atlante unico", piano v0.6) gli indicatori da fonti aperte
(`epah fonti`) approvati **per l'atlante** non stanno più in una pagina a parte: entrano
nell'atlante stesso, dopo il nucleo v0.4 e nell'ordine di `config/atlas_indicators.json`, con
mappe, grafici, registro delle evidenze, schede PDF dei Comuni, portale e Dashboard per Comune.
La pagina [Segnali](v0_5_segnali_questionario.md) li legge da `atlas_data.json`, come tutti gli altri.

## Quando un indicatore entra

Un indicatore del registro dell'atlante entra quando, nella run (`epah outputs run`, `epah aggiorna`;
cartella `work/fonti/`, oppure `--fonti-dir`):

- l'ultima decisione nel [registro delle decisioni](v0_5_decisioni_indicatori.md) è `approvato` con
  `atlante: true` (e, se `voci_approvate` non è vuota, la voce è fra quelle);
- esiste un'anteprima completa `work/fonti/<prefisso>-*` con quella voce;
- la tabella è quella esaminata all'approvazione (impronta `dati_verificati`). Se l'impronta è
  diversa l'indicatore resta fuori; se non è ancora registrata entra, con l'avviso nella descrizione.

Altrimenti non entra ed è elencato con il motivo in `open_indicators_not_acquired` di
`atlas_manifest.json` e `atlas_data.json`. Un Comune senza valore resta "dato mancante", mai zero.
Gli indicatori a categorie (ATA, classe ADA, DEGURBA) hanno mappe e grafici a colori per categoria,
che non indicano priorità.

## La vecchia pagina

`atlas/integrativi.html` resta, per non rompere i link, come breve rimando all'atlante: elenca gli
indicatori da fonti aperte presenti e quelli non acquisiti con il motivo; `atlas/integrativi.json`
ne è il manifest e non contiene più valori.

Nessun punteggio composito, somma o graduatoria; le uscite restano bozze tecniche
(`technical_draft_do_not_publish`) senza approvazione scientifica.
