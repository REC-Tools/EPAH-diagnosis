# Dashboard per Comune (vista offline)

Destinatari: tecnici comunali e amministratori dei 27 Comuni che chiedono
"che cosa dice lo snapshot sul **mio** Comune?". L'atlante v0.4 è organizzato
per indicatore; questa pagina mostra invece, per un Comune alla volta, tutti
gli slot dell'atlante con valore, periodo, unità, fonte, limite interpretativo
e assenze esplicite. Supporta il Task 3 del workplan EPAH (modello di
dashboard) senza cambiare metodologia né valori.

## Cosa mostra e cosa non fa

- Una scheda per indicatore, raggruppata per famiglia (Demografia, Clima…).
- "Dato mancante per questo Comune" e "Serie non ancora acquisita" sono
  distinti fra loro e da zero.
- Contesto descrittivo fra i Comuni con valore: minimo, mediana non ponderata
  e massimo, con i punti degli altri Comuni senza nomi né posizione numerica.
- Link alla scheda PDF del Comune, CSV del singolo Comune (separatore `;`,
  UTF-8) e stampa A4.
- **Non** calcola punteggi, graduatorie, soglie o priorità; rifiuta snapshot
  che non siano `technical_draft_do_not_publish` con
  `publication_allowed=false`, `scientific_approval=false` e
  `no_composite_score=true`.

Pagina unica, senza risorse esterne (CSP restrittiva); l'indirizzo
`comuni.html#001234` apre direttamente un Comune.

## Anteprime da fonti online

Se in `work/fonti/` ci sono esecuzioni di [`epah fonti`](v0_5_fonti_online.md),
la pagina aggiunge per ogni Comune una sezione separata **Anteprime da fonti
online**: le voci delle fonti online che non sono già nell'atlante della run. Usa per ogni fonte la
cartella completa più recente, mostra anno, fonte, cartella e SHA-256, e
segnala denominatori piccoli, zeri ricostruiti e unità da verificare.
Le voci approvate per l'atlante e presenti nella run compaiono fra gli indicatori
dell'atlante ([regole](v0_5_atlante_integrativi.md)) e non si ripetono qui. Se di
una fonte sono approvate solo alcune voci, le altre non compaiono; una fonte
respinta non compare. Restano anteprime le fonti senza decisione, sospese o
approvate senza atlante e le voci approvate che la run non include: sono fuori
dall'atlante e dal contesto min/mediana/max; nel CSV del Comune compaiono come
`anteprima_fonte_online`.
`--fonti-dir` sceglie un'altra cartella, `--senza-anteprime` le esclude.

## Uso

Con l'esempio sintetico la pagina è già in `comuni/index.html`:

```powershell
uv run --locked --no-dev epah examples synthetic --out-dir work/synthetic-example-02
```

Dopo `epah outputs run --data-dir work/dati-reali`, senza altri percorsi:

```powershell
uv run --locked epah dashboard comuni
```

Usa l'ultima run riuscita in `work/runs/` e scrive `comuni.html` in quella
cartella; `--run-dir` sceglie una run precisa. Su un pacchetto in un'altra
posizione, indicare i percorsi:

```powershell
uv run --locked epah dashboard comuni --atlas-dir work/v04-review-01/hub/atlas --sheets-dir work/v04-review-01/hub/sheets --out work/v04-review-01/comuni.html
```

La destinazione deve essere nuova: un file esistente viene rifiutato.
Spostare la pagina insieme alla cartella `hub/` per mantenere validi i link
alle schede PDF.

## Limiti

La pagina riusa `atlas_data.json` e non sostituisce l'audit del pacchetto
né la revisione umana delle fonti. Accessibilità da tastiera e leggibilità a
390 px sono state controllate sul solo esempio sintetico; la revisione visiva
con utenti reali resta da fare.

## Filtro per Unione Montana (v0.6)

Sopra la scelta del Comune c'è il menu **Unione Montana**: restringe
l'elenco ai Comuni di una Unione Montana. La voce "Fuori dalle Unioni Montane"
contiene Cuorgnè, che non aderisce a un'Unione. L'abbinamento Comune–ente è nel registro
[`v0_6_comuni_unioni.json`](v0_6_comuni_unioni.json), con le note sui casi da
verificare. Il filtro non cambia valori, mediane né contesto, che restano
calcolati su tutti i 27 Comuni; nell'esempio sintetico (codici fittizi) il menu
non compare.

## Temi e telefono (v0.7)

Gli indicatori sono divisi in temi che si aprono e si chiudono, con un indice in alto. Sul telefono all'inizio
è aperto solo il primo; la scelta di chi legge resta passando a un altro Comune. In stampa ci sono sempre tutti.

## Frasi semplici e confronto tra due Comuni (v0.7)

Sotto il nome di ogni indicatore una frase dice che cosa misura e che cosa non dice. I testi sono in
[`v0_7_frasi_indicatori.json`](v0_7_frasi_indicatori.json) e compaiono anche nell'atlante; non sostituiscono
definizione, fonte e limiti, che restano un clic sotto.

Il menu "Confronta con" affianca un secondo Comune: valori, periodo, avvertenze e mediana dei Comuni. L'ordine è
sempre quello del codice ISTAT, non c'è una colonna con la differenza e la pagina non dice quale Comune sta meglio.
Il CSV contiene entrambi e il link si può condividere (`comuni.html#001007+001066`).
