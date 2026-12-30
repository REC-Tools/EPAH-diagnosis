# Decisioni sugli indicatori di `epah fonti`

Per il manutentore e per chi costruisce dashboard e atlante. I nuovi indicatori
per Comune prodotti da `epah fonti` si approvano, si respingono o si sospendono
in un registro versionato:
[`v0_5_decisioni_indicatori.json`](v0_5_decisioni_indicatori.json). Vale
l'ultima voce per indicatore; le voci precedenti restano come storia.

## Il processo in 3 passi

1. **Discutere** nel modulo GitHub "Decisione su un indicatore" (Issues → New
   issue): indicatore, decisione, variante scelta, voci ammesse, atlante sì/no,
   limiti ancora aperti, chi decide.
2. **Guardare i dati** sul PC:
   `uv run --locked epah decisioni mostra <indicatore>` mostra l'ultima
   anteprima in `work/fonti/` (cartella, data, copertura, voci, tre righe
   d'esempio) e la decisione già registrata con i limiti aperti.
   `uv run --locked epah decisioni elenco` dà il quadro di tutti gli indicatori.
3. **Registrare**:
   `uv run --locked epah decisioni approva <indicatore> --da "Nome Cognome"`
   (opzioni: `--ruolo`, `--scelta`, `--voci ID ...`, `--senza-atlante`,
   `--nota`, `--limite`; per le altre decisioni `respingi` o `sospendi`).
   Il comando mostra un riepilogo, chiede conferma, salva l'impronta SHA-256
   della tabella dell'anteprima esaminata e stampa i comandi `git add`,
   `git commit` e `git push`, uno per riga. Senza anteprima si blocca, salvo
   `--senza-dati`.

## Dal sito: pagina Decisioni

La pagina `atlas/decisioni.html` ("Decisioni sugli indicatori", link
"Decisioni" nella barra del sito, nella Dashboard per Comune e nella pagina
"Indicatori da fonti aperte") ha una riga per indicatore, con nome leggibile, decisione, data, presenza
nell'atlante e stato dei dati. Aprendo la riga si vedono il comando `epah fonti`, l'ultima decisione (data,
chi, scelta, voci ammesse, atlante, limiti aperti), l'ultima anteprima e se la
tabella attuale coincide con l'impronta registrata (uguale / diversa / non
registrata). Il sito è statico e **non scrive nel registro**: i pulsanti
Approva, Sospendi e Respingi aprono il modulo GitHub già compilato (parametri
dell'URL con gli `id` dei campi del modulo), e il blocco "Oppure dal PC" dà il
comando `epah decisioni` da copiare. La decisione vale solo dopo il comando sul
PC e il commit del registro. Il nucleo dei 16 indicatori è mostrato in sola
lettura: il suo stato dipende dal contratto delle release. Codice:
`src/epah_diagnosis/pannello_decisioni_v0_5.py`; manifest `atlas/decisioni.json`.

## Che cosa significa "approvato"

- L'indicatore può essere usato come **indicatore tecnico**: nella Dashboard
  per Comune la scheda della voce dice "Approvato da manutentore il …", e se
  `voci_approvate` non è vuota compaiono solo quelle voci. Un indicatore
  "respinto" non compare; "sospeso" o senza decisione resta come anteprima.
- `atlante: true` vuol dire che l'indicatore entra nella pagina "Indicatori
  da fonti aperte" dell'atlante (`atlas/integrativi.html`), con mappa e
  tabella dei 27 Comuni, ed è letto insieme ai 16 nella pagina Segnali: vedi
  [Indicatori da fonti aperte](v0_5_atlante_integrativi.md).

## Che cosa NON significa

- Non è un'approvazione scientifica: `scientific_approval` resta `false` nei
  manifest e lo stato resta `technical_draft_do_not_publish`.
- La barra **BOZZA TECNICA** del sito resta (si aggiunge solo il link alla
  pagina "Indicatori da fonti aperte").
- Non entra nel nucleo dei 16 indicatori, non forma punteggi né classifiche e
  non va sommato agli altri indicatori.
- I limiti elencati in `limiti_aperti` restano decisioni metodologiche aperte.

## Le decisioni del 2026-12-07

Il manutentore ha approvato in chat gli otto indicatori delle nuove fonti
(`ape-ab` solo A4–A1, classe B esclusa; `consumi-elettrici` e
`decessi-stagionali` fuori dall'atlante). L'impronta dei dati verrà aggiunta
con `epah decisioni approva` sul PC, sulle anteprime reali.
