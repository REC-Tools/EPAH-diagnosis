# Aggiungere una fonte a `epah fonti`

Per chi sviluppa. Una nuova fonte pubblica si aggiunge con **un solo modulo
nuovo**, senza modificare `workflow_cli.py` né `online_previews_v0_5.py`. Così
più fonti si possono sviluppare in parallelo senza toccare gli stessi file.

## Cosa serve

1. Un modulo `src/epah_diagnosis/fonte_<comando>_v0_5.py`. I trattini bassi del
   nome diventano trattini nel comando: `fonte_ape_ab_v0_5.py` diventa
   `epah fonti ape-ab`. Il modulo definisce:
   - `HELP`, una riga in italiano che compare in `epah --help`;
   - `main(argv) -> int`: `0` se riuscito, `2` con un messaggio `BLOCKED: ...` se bloccato.
2. L'uscita si scrive con `fonti_output_v0_5.write_preview(...)`:
   - crea `work/fonti/<prefisso>-AAAAMMGG-HHMMSS/` tutto in una volta;
   - una riga per ciascuno dei 27 Comuni, con `codice_istat` e `comune`;
   - per ogni voce `<id>` le colonne `<id>_valore`, `<id>_dettaglio`, `<id>_anno`,
     `<id>_nota` e `<id>_segnala`, già pronte per la Dashboard per Comune;
   - un `manifest.json` con stato `technical_draft_do_not_publish`,
     `publication_allowed: false`, copertura, SHA-256 dei file grezzi in `raw/`
     e il blocco `preview`.
3. Test con soli dati sintetici in `tests/test_fonte_<comando>_v0_5.py` e una
   pagina `docs/v0_5_fonte_<comando>.md`.

La Dashboard per Comune mostra l'ultima cartella completa di ogni prefisso,
nella sezione "Anteprime da fonti online", fuori dal nucleo dei 16 indicatori
dell'atlante; gli indicatori approvati con `atlante: true` compaiono anche nella
pagina [Indicatori da fonti aperte](v0_5_atlante_integrativi.md) dell'atlante.
Le decisioni del manutentore su ogni indicatore (approvato, respinto, sospeso)
stanno nel registro descritto in [decisioni sugli indicatori](v0_5_decisioni_indicatori.md)
e si registrano con `epah decisioni approva`.

## Regole che valgono per ogni fonte

- Un Comune assente nella fonte resta **dato mancante**, mai zero.
- Nessuna classifica, nessun punteggio composito, nessuna prevalenza comunale
  di povertà energetica.
- Un valore nazionale, regionale o provinciale non diventa un valore comunale:
  se viene mostrato accanto al Comune, la nota dice di che livello è.
- Il collegamento con l'indicatore EPAH è dichiarato come relazione (per esempio
  "approssima"), non come equivalenza, finché il gruppo di lavoro non decide.
- Se lo scaricamento automatico non è possibile, il comando accetta un file già
  scaricato (`--file`) e lo dichiara nel manifest.
