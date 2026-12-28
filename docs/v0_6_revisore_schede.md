# Secondo lettore delle schede comunali (Batch API)

Strumento facoltativo per il manutentore. Invia **solo il testo** delle 27 schede
comunali già generate a un modello di IA e raccoglie in `work/revisione/` un elenco di
rilievi (numeri incoerenti, parole difficili, avvertenze mancanti, frasi che
sembrano classifiche). Non modifica nessun output, non approva nulla e non
produce punteggi o graduatorie: i rilievi sono suggerimenti da verificare.

## Uso

```bash
export ANTHROPIC_API_KEY=...   # solo nel proprio terminale, mai nel repository
uv run --locked python scripts/review_sheets_batch.py invia --prova   # mostra cosa verrebbe inviato
uv run --locked python scripts/review_sheets_batch.py invia
uv run --locked python scripts/review_sheets_batch.py risultati       # più tardi, fino a 24 ore
```

`--schede <cartella sheets/>` sceglie le schede (predefinita: la più recente in `work/`);
`--solo <codice ISTAT> ...` ne limita l'invio. Il costo massimo stimato è stampato prima
dell'invio; con la Batch API è indicativamente inferiore a 1 USD per le 27 schede.

## Cautele

- Le schede sono bozze tecniche senza approvazione scientifica; la revisione automatica
  non cambia questo stato.
- Prima dell'invio ogni PDF è confrontato con il manifest delle schede: un file
  modificato o estraneo blocca l'invio.
- Si inviano le schede generate da dati pubblici. **Non** inviare dati di famiglie,
  questionari o altri dati originali senza autorizzazione scritta.
- La chiave si legge solo da `ANTHROPIC_API_KEY`; non viene scritta né stampata, e non
  viene inviata a indirizzi diversi da `https://api.anthropic.com`, nemmeno se il server
  risponde con un reindirizzamento.
- Nel rapporto ogni citazione è confrontata con il testo della scheda: se non compare, è
  segnalata come "citazione non trovata".
- Le schede non controllate (errore, risposta troncata, scaduta) sono elencate in fondo.
