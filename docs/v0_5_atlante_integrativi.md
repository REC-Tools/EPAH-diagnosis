# Atlante: pagina "Indicatori da fonti aperte"

Per il manutentore e per chi legge l'atlante dei 27 Comuni. La pagina
"Indicatori da fonti aperte" (`atlas/integrativi.html`, nome del file
invariato) raccoglie gli indicatori delle nuove fonti (`epah fonti`) che il
manutentore ha approvato **per l'atlante** nel
[registro delle decisioni](v0_5_decisioni_indicatori.md). Questi indicatori
sono letti insieme ai 16 dell'atlante nella pagina
[Segnali per scegliere i Comuni del questionario](v0_5_segnali_questionario.md)
(`atlas/segnali.html`), che legge i loro valori da `atlas/integrativi.json`.

## Che cosa contiene

- Entrano solo gli indicatori con decisione `approvato` e `atlante: true`
  (vale l'ultima voce del registro) che hanno un'anteprima completa in
  `work/fonti/` (l'ultima cartella completa per indicatore, come nella
  Dashboard per Comune). Se `voci_approvate` non è vuota compaiono solo quelle
  voci: per `ape-ab` solo la quota A4–A1.
- Per ogni voce: titolo, fonte, anno, livello territoriale, note della voce,
  limiti aperti del registro, la riga "Approvato da … il … · indicatore
  tecnico, non approvazione scientifica", una **mappa dei 27 Comuni** e una
  **tabella dei 27 Comuni in ordine di codice ISTAT** (mai per valore). Un
  Comune senza valore è scritto "dato mancante" e in mappa è grigio: non vale
  zero.
- Mappe: valori numerici in scala di blu (dalle colonne numeriche della
  tabella, per esempio `ape_a4_a1`/`ape_validi`, oppure dal valore mostrato);
  valori a categorie (DEGURBA, ATA, classe ADA, Patto dei Sindaci) a colori
  per categoria, che non indicano priorità. Colori dell'identità visiva
  ([v0_4_identita_visiva.md](v0_4_identita_visiva.md)).
- Confini: quelli già usati dalla run (`inputs/municipality_profile.geojson`
  oppure il bundle pilota indicato in `run.json`, gli stessi delle mappe
  dell'atlante); la pagina dice quali. Senza confini la pagina mostra solo le
  tabelle, con una nota.
- `atlas/integrativi.json`: indicatori e voci inclusi, cartelle, SHA-256 delle
  tabelle e delle mappe, decisioni applicate, approvati rimasti fuori perché
  senza anteprima; `status` `technical_draft_do_not_publish`,
  `scientific_approval` false. Se la tabella non è quella esaminata
  all'approvazione (impronta diversa) la pagina lo segnala.

## Come si aggiorna

1. Approvare (o cambiare) la decisione:
   `uv run --locked epah decisioni approva <indicatore> --da "Nome Cognome"`
   (`--senza-atlante` per lasciarlo fuori dalla pagina).
2. Rigenerare: `uv run --locked epah aggiorna`, oppure
   `uv run --locked epah dashboard comuni` seguito da
   `uv run --locked epah sito prepara`. La pagina viene scritta insieme alla
   Dashboard per Comune, che la collega; nel sito la barra BOZZA TECNICA
   mostra il link "Indicatori da fonti aperte" solo se la pagina esiste.

Per togliere un indicatore:
`uv run --locked epah decisioni sospendi <indicatore> --da "Nome Cognome"`
(oppure `respingi`) e rigenerare. Se nessun indicatore resta applicabile la
pagina non viene scritta e quella vecchia viene tolta.

## Perché il nucleo a 16 non cambia

Il nucleo dell'atlante (16 indicatori × 27 Comuni) è fissato dal contratto
delle release e dai loro controlli. Gli indicatori da fonti aperte stanno in
una pagina a parte: non aggiungono slot, non modificano `atlas_data.json` né i
manifest dell'atlante. Nella pagina Segnali sono letti accanto ai 16, ma
**non si sommano** agli altri, non formano punteggi né classifiche e non
misurano una prevalenza di povertà energetica. Restano bozze
tecniche senza approvazione scientifica.
