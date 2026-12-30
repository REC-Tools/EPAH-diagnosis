# APE residenziali in classe migliore di B (`epah fonti ape-ab`)

Destinatari: esperto EPAH ed Enercade. Anteprima per la **Dashboard per Comune**
(sezione "Anteprime da fonti online"), **non** uno slot dell'atlante. Stato
sempre `technical_draft_do_not_publish`, nessuna graduatoria.

## Comando

```powershell
uv run --locked epah fonti ape-fg
uv run --locked epah fonti ape-ab
```

Senza opzioni `ape-ab` riusa l'ultima fotografia APE completata già presente in
`work/fonti/` (quella salvata da `epah fonti ape-fg` in
`work\fonti\ape-fg-<data>\acquisizione\`), la **verifica offline** (hash e
rilettura delle risposte archiviate, come `epah sources audit-open`) e non
riscarica nulla. Opzioni:

| Opzione | Effetto |
| --- | --- |
| `--run CARTELLA` | Usa quella acquisizione, o il pacchetto di `ape-fg` che la contiene |
| `--scarica` | Scarica una nuova fotografia in `work/fonti/ape-acquisizione-<data>/` |
| `--out-dir CARTELLA` | Cartella nuova; predefinita `work/fonti/ape-ab-<data>/` |

Uscita: `ape_ab_per_comune.csv` (27 righe), `manifest.json` (origine
`acquisizione_esistente`, `acquisizione_indicata` o `download`, data della
fotografia) e `raw/` con `run.json`, `coverage.csv`, `qa.json` della fotografia
e i conteggi per classe normalizzati, con SHA-256.

## Fonte

Regione Piemonte, APE del sistema SICEE, dataset
`Sicee_v_datigen_energetici_v2_8407` su `api.smartdatanet.it`, letto con
l'acquisizione verificata descritta in
[acquisizione delle fonti aperte](v0_4_open_energy_intake.md). È la stessa
fonte e lo stesso filtro di H05 ([fonti online](v0_5_fonti_online.md)): solo
certificati `eligible` (flag residenziale `S` del produttore, attivi, non
scaduti, classe e date validi). I conteggi per classe passano da
`ape_fg_bridge_v0_5.normalise`, senza modificarlo.

## Voci di anteprima

| Id | Etichetta | Dettaglio |
| --- | --- | --- |
| `APE_A` | APE residenziali validi in classe A4–A1 (migliori di B) | "n su N APE validi" |
| `APE_AB` | APE residenziali validi in classe A4–B (B o migliori) | "n su N APE validi" |

## Indicatore EPAH collegato e decisione

L'Handbook EPAH 1 elenca tra gli indicatori aggiuntivi Facilities/Housing
"EPC bands of dwelling higher than B": *percentage of dwellings with EPC higher
than B out of total dwellings with certificate*
([Handbook EPAH 1](https://energy-poverty.ec.europa.eu/system/files/2024-05/EPAHhandbook_diagnosis_finalpdf.pdf)).
"Higher than B" può voler dire **B esclusa** (A4–A1) o **B inclusa** (A4–B).
**Decisione del manutentore del 2026-12-07** (registro
[`v0_5_decisioni_indicatori.json`](v0_5_decisioni_indicatori.json)): si usa
solo la quota A4–A1, classe B esclusa. Il comando calcola ancora entrambe le
colonne per trasparenza, ma la Dashboard e la pagina "Indicatori da fonti aperte"
dell'atlante mostrano solo `APE_A`; la nota della voce lo dichiara. La voce **approssima**
l'indicatore, non lo sostituisce.

## Limiti

- Si contano **certificati, non abitazioni**: un'abitazione può avere più APE e
  molte non ne hanno; chi fa l'APE (vendita, affitto, incentivi) non è un
  campione casuale dello stock.
- Il filtro residenziale è il flag del produttore e resta **non verificato**.
- La data è quella della fotografia, non uno stock storico.
- Un Comune senza certificati validi è **dato
  mancante, mai zero**. I certificati in quarantena (dati non validi) sono
  esclusi e, se presenti, il Comune è segnalato.
- Nessuna soglia di numerosità è applicata: con pochi certificati la quota è
  instabile e va letta insieme a "n su N".

## Prima prova sul PC

1. `uv run --locked epah fonti ape-fg` (se non è già stato fatto).
2. `uv run --locked epah fonti ape-ab`: controllare che la riga stampata citi
   la fotografia attesa e copertura 27/27. Una fotografia presa prima del
   30/12/2026 non passa più la verifica: rilanciare `epah fonti ape-fg`.
3. Aprire `work\fonti\ape-ab-<data>\ape_ab_per_comune.csv` e confrontare per un
   Comune `ape_validi` con il totale di H05 nella stessa fotografia.
4. `uv run --locked epah dashboard comuni` e verificare le due voci nella
   sezione "Anteprime da fonti online".
