# Aggiungere un indicatore all'atlante (v0.6)

**A chi serve:** al manutentore e agli agenti che aggiungono un indicatore all'atlante dei 27 Comuni.

Dal 10 dicembre 2026 l'atlante non ha più un nucleo fisso di 16 posti: l'elenco unico degli
indicatori è `config/atlas_indicators.json`. Contiene, in ordine di visualizzazione, i 16
indicatori del nucleo v0.4 e gli indicatori da fonti aperte approvati per l'atlante. Il codice
dell'atlante, delle schede e dei controlli passa a leggere questo elenco in più PR (piano v0.6);
fino ad allora il registro è la fonte di verità e un test ne controlla la coerenza.

## Passi

1. **Fonte.** Un comando `epah fonti NOME` (un modulo `src/epah_diagnosis/fonte_*_v0_5.py`)
   produce l'anteprima in `work/fonti/`, con le colonne `<id>_valore` per Comune. Nessun dato
   reale nella repo.
2. **Decisione del manutentore.** `epah decisioni approva NOME` con atlante "sì": la decisione
   finisce nel registro `docs/v0_5_decisioni_indicatori.json`.
3. **Verso di lettura.** Il manutentore dichiara da che parte sta il lato meno favorevole:
   `higher`, `lower`, `categoria` (con le categorie) o `contesto`. Va in
   `docs/v0_5_versi_segnali.json`, con data e nome di chi decide. Senza questa decisione
   l'indicatore resta nell'atlante ma non entra nella pagina Segnali.
4. **Registro dell'atlante.** Nuova voce in fondo a `config/atlas_indicators.json`:
   `id` (uguale a quello della colonna della fonte), `nome`, `unita`, `gruppo`, `tipo`
   (`numeric` o `categorical`), `origine: "fonte_aperta"`, `comando: "epah fonti NOME"`,
   `verso` uguale al registro dei versi.
5. **Controlli.** `uv run --locked pytest -q` (il test `tests/test_atlas_registry_v0_6.py`
   controlla ordine, comandi, tipi e versi) e `uv run --locked python scripts/check_documentation.py`.
6. **PR in bozza** con la decisione citata; il merge lo fa il manutentore.

## Cosa non si fa

- Non si cambiano in silenzio definizione, denominatore, anno, unità, universo o codici di un
  indicatore già presente: serve una nuova decisione registrata.
- `config/indicators.json` (i 9 indicatori canonici) e `config/release_*.json` restano protetti.
- Nessun punteggio composito, somma di segnali, graduatoria o prevalenza comunale.
- Le uscite restano `technical_draft_do_not_publish`.
