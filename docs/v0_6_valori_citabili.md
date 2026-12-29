# Valori citabili e controllo dei numeri nel report (v0.6.1)

**A chi serve:** a chi scrive in Word i report dell'assistenza tecnica EPAH.

Copiare a mano i numeri porta facilmente a sbagliare Comune, unità o anno. Ogni run riuscita scrive
una tabella con i valori pronti da citare e un comando confronta il report con la run.

## Scrivere il report

1. Aprire con Excel `valori_citabili.csv`, nella cartella della run (`work/runs/<data>/`).
2. Copiare la colonna `citazione`, per esempio `Alfa: 45,5 % (2026) [E:001999-population_65_plus]`.
3. La frase si può riscrivere, ma il riferimento `[E:…]` va lasciato **subito dopo il numero**.
   Comune e periodo possono stare nella stessa frase, nel paragrafo o, in una tabella Word, nella
   prima riga e nella riga del valore.

La tabella contiene solo i valori presenti: un dato mancante non si può citare.
Le colonne `natura` e `dettaglio` dicono [che tipo di dato è](v0_6_natura_del_dato.md).
La colonna `avvertenza` dice che cosa va riportato insieme al numero, per esempio i [pochi casi](v0_6_pochi_casi.md).

## Controllare il report

```powershell
uv run --locked epah report controlla "C:\percorso\report.docx"
```

Si usa l'ultima run riuscita; per un'altra aggiungere `--run-dir work/runs/<data>`.
Il file resta sul computer e non viene modificato. Il comando elenca:

- **da correggere:** numero, unità, periodo o Comune diversi dalla run, oppure riferimento inesistente;
- **corretti, ma con un'avvertenza** da riportare nel testo;
- **numeri senza riferimento:** quantità con un'unità, come `31,4 %`, che il comando non può controllare.

Il codice di uscita è 1 se c'è qualcosa da correggere o se non c'è nessun riferimento.

Prima della consegna i riferimenti si tolgono da Word, su una copia: Trova e sostituisci, "Usa caratteri
jolly", trovare `\[E:*\]` e lasciare vuoto il campo di sostituzione.

## Dopo un aggiornamento dei dati

```powershell
uv run --locked epah runs confronta
```

Elenca che cosa è cambiato fra le ultime due run riuscite: valori cambiati, comparsi o mancanti,
indicatori entrati o usciti, cambi di periodo, unità, fonte o avvertenza. Per altre run indicarne i nomi
(`epah runs confronta 20261214-150000 20261229-140000`, prima la più vecchia); `--csv FILE` salva l'elenco
per Excel. Una differenza è un avviso da verificare, non un errore. Poi rilanciare `epah report controlla`.

## Limiti

- Il numero va scritto come nella tabella: "45 %" al posto di "45,5 %" viene segnalato.
- Un anno basta per i periodi con una data completa.
- Si leggono testo, tabelle, note a piè di pagina e di chiusura, non immagini, grafici e intestazioni.
- Un numero che coincide è **copiato bene, non approvato scientificamente**: le uscite restano
  `technical_draft_do_not_publish`.
