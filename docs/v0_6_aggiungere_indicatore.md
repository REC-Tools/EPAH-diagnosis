# Aggiungere un indicatore all'atlante (v0.6)

**A chi serve:** al manutentore e agli agenti che aggiungono un indicatore all'atlante dei 27 Comuni.

Dal 10 dicembre 2026 l'atlante non ha più un nucleo fisso di 16 posti: l'elenco unico degli
indicatori è `config/atlas_indicators.json`. Contiene, in ordine di visualizzazione, i 16
indicatori del nucleo v0.4 e gli indicatori da fonti aperte approvati per l'atlante. Atlante,
schede, registro delle evidenze, portale, Dashboard per Comune e pagina Segnali leggono questo
elenco: la run (`epah outputs run`, `epah aggiorna`) accoda dopo il nucleo gli indicatori da fonti
aperte con decisione e anteprima coerenti in `work/fonti/`; gli altri sono elencati come non
acquisiti nel manifest dell'atlante ([dettagli](v0_5_atlante_integrativi.md)).

## Passi

1. **Fonte.** Un comando `epah fonti NOME` (un modulo `src/epah_diagnosis/fonte_*_v0_5.py`)
   produce l'anteprima in `work/fonti/`, con le colonne `<id>_valore` per Comune. Nessun dato
   reale nella repo.
   Un comando originale (`BUILTIN` in `fonti_registry_v0_5.py`) può fare lo stesso se scrive il
   blocco `preview` nel manifest: va aggiunto a `DECIDABLE_BUILTIN` (esempio: `frequenza-bus`, H28).
2. **Decisione del manutentore.** `epah decisioni approva NOME` con atlante "sì": la decisione
   finisce nel registro `docs/v0_5_decisioni_indicatori.json`.
3. **Verso di lettura.** Il manutentore dichiara da che parte sta il lato meno favorevole:
   `higher`, `lower`, `categoria` (con le categorie) o `contesto`. Va in
   `docs/v0_5_versi_segnali.json`, con data e nome di chi decide. Senza questa decisione
   l'indicatore resta nell'atlante ma non entra nella pagina Segnali.
4. **Registro dell'atlante.** Nuova voce in fondo a `config/atlas_indicators.json`:
   `id` (uguale a quello della colonna della fonte), `nome`, `unita`, `gruppo`, `tipo`
   (`numeric` o `categorical`), `origine: "fonte_aperta"`, `comando: "epah fonti NOME"`,
   `verso` uguale al registro dei versi, `natura` e `dettaglio` ([valori ammessi](v0_6_natura_del_dato.md),
   da aggiungere anche alla tabella di quella pagina).
   Nella stessa PR va una voce in `docs/v0_7_frasi_indicatori.json`: `misura` (che cosa misura) e `non_dice`
   (che cosa non dice), una frase breve ciascuna, senza sigle. Nome, unità
   e frasi in inglese vanno in `docs/v0_7_indicators_en.json`. Un test blocca l'indicatore senza questi testi.
5. **Valori.** Se la fonte scrive colonne numeriche (numeratore/denominatore) o una colonna di
   classe, aggiungere la voce a `NUMERIC` o `CATEGORICAL` in `src/epah_diagnosis/fonti_atlante_v0_6.py`;
   altrimenti si legge il valore mostrato (`<id>_valore`).
6. **Pochi casi.** Se il valore è una quota o una media di casi contati, aggiungere a `OPEN_COUNTS` in
   `src/epah_diagnosis/pochi_casi_v0_6.py` la colonna con il numero di casi; altrimenti dichiararlo in
   `NO_CASES` con il motivo. Un test blocca l'indicatore che manca da entrambi ([regola](v0_6_pochi_casi.md)).
7. **Controlli.** `uv run --locked pytest -q` (il test `tests/test_atlas_registry_v0_6.py`
   controlla ordine, comandi, tipi e versi) e `uv run --locked python scripts/check_documentation.py`.
8. **PR in bozza** con la decisione citata; il merge lo fa il manutentore.

## Che cosa serve per entrare nell'atlante (v0.6.1)

Chi scrive un report deve trovare accanto a ogni valore che cosa è e che cosa non dice.
Senza uno di questi requisiti l'indicatore si ferma, con il motivo:

| Requisito | Dove si scrive | Se manca |
|---|---|---|
| Natura del dato e dettaglio territoriale | `natura` e `dettaglio` nel registro | il registro non si carica e la run si ferma |
| Avvertenza: che cosa il valore non dice | `note` della voce nell'anteprima | l'indicatore resta fuori, "non acquisito" |
| Regola "pochi casi" | `OPEN_COUNTS` o `NO_CASES`, passo 6 | l'indicatore resta fuori, "non acquisito" |
| Colonna con il numero di casi | tabella dell'anteprima | l'indicatore resta fuori, "non acquisito" |

I motivi si leggono in `open_indicators_not_acquired` del manifest dell'atlante e nel messaggio della run.
L'avvertenza dell'indicatore si legge nell'atlante e nella Dashboard per Comune; quella sul singolo Comune, come
"pochi casi", arriva anche nelle schede PDF e in `valori_citabili.csv`.
Se la fonte non pubblica i conteggi, dirlo nell'avvertenza, come per `auto_sotto_euro4` e `occupati_20_64`.
Con molti indicatori in più, controllare a vista che la scheda di un Comune resti leggibile.

## Cosa non si fa

- Non si cambiano in silenzio definizione, denominatore, anno, unità, universo o codici di un
  indicatore già presente: serve una nuova decisione registrata.
- `config/indicators.json` (i 9 indicatori canonici) e `config/release_*.json` restano protetti.
- Nessun punteggio composito, somma di segnali, graduatoria o prevalenza comunale.
- Le uscite restano `technical_draft_do_not_publish`.
