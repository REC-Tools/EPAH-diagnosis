# Sviluppare e verificare il percorso v0.4

Leggere prima l'[architettura](v0_4_architecture.md), poi usare un checkout
con Python 3.11+ e `uv`. Gli originali locali non sono necessari per i test
sintetici. La costruzione territoriale richiede invece gli esatti input e QA.

Per vedere la catena dei prodotti senza fonti private usare l'
[esempio sintetico riproducibile](v0_4_synthetic_example.md): genera un portale
con i renderer e gli audit di produzione, marcando esplicitamente i dati fittizi.

```powershell
uv run --locked epah examples synthetic --out-dir work/synthetic-example-01
```

Il comando non richiede pytest; i test end-to-end chiamano il medesimo servizio
`synthetic_example_v0_4.build`. Aprire `hub/index.html` nella nuova destinazione.

## Installare e controllare il software

Per acquisire le fonti pubbliche APE e gas, conservare le risposte e verificare
il pacchetto locale vedere [acquisizione dalle fonti aperte](v0_4_open_energy_intake.md).
Le acquisizioni mantengono dati mancanti e limiti della fonte espliciti;
non modificano la matrice canonica o le approvazioni.

Per la revisione delle fonti v0.5 usare il [portale congiunto](v0_5_source_review_hub.md):
`epah methodology source-portal --example --out-dir work/source-demo-01`, poi
`epah methodology source-audit --pack work/source-demo-01`. La dimostrazione
usa identità fittizie e gli adattatori di produzione, senza rete; non costruisce
osservazioni approvate e non richiede originali privati.

```powershell
uv sync --python 3.11 --locked --group dev
uv run --locked pytest -q
uv run --locked python scripts/check_documentation.py
uv run --locked epah --help
uv run --locked epah outputs plan --help
```

Per preservare un vecchio ambiente si può impostare `UV_PROJECT_ENVIRONMENT`
su una directory nuova prima di `uv sync`. Non alterare il lockfile per far
passare il collaudo di una modifica agli output.

### Feedback rapido e CI completa

Per una modifica circoscritta iniziare dal modulo interessato, poi eseguire
la suite completa con il lockfile prima dell'integrazione. Per esempio:

```powershell
uv run --locked pytest -q tests/test_utci_export_review_v0_5.py
uv run --locked pytest -q --durations=15
```

Il numero mostrato da pytest conta i **casi di test**, comprese le varianti
parametrizzate, non altrettanti workflow o macchine avviate. Come riferimento
misurato, la [CI della PR #194](https://github.com/REC-Tools/EPAH-diagnosis/actions/runs/44711419230)
ha eseguito 1193 casi in 121,46 secondi; l'intero job è durato circa 2 minuti e
37 secondi. Il conteggio cresce con le regressioni: non è un obiettivo da ridurre
senza individuare duplicazioni o costi concreti.

La CI conserva tutti i test e gli audit su PR e `main`, con l'ambiente bloccato
e gli stessi nomi dei check. Per ciascuna PR, un nuovo commit interrompe soltanto
la precedente esecuzione del workflow `CI` ancora in corso. PR diverse e push
su `main` hanno gruppi distinti: i controlli d'integrazione su `main` proseguono
indipendentemente. Le altre verifiche, inclusa la protezione dei dati e
l'integrità dei CSV su Windows, mantengono il loro comportamento.

Il log di `Run tests` mostra i 15 casi più lenti. L'artefatto `pytest-results`,
conservato per 7 giorni, contiene il rapporto JUnit anche quando pytest segnala
un errore. Se il job si ferma prima che pytest produca il rapporto, non ci sarà
un artefatto: verificare il passo fallito, senza interpretare l'assenza come PASS.
Queste misure riducono lavoro superato e rendono misurabili i prossimi interventi;
non escludono test per percorso, non introducono skip e non cambiano permessi.

### Configurazione Windows e controllo Bash

Su Windows installare Git for Windows anche per i controlli che chiamano Bash.
In PowerShell, aggiungere alla sessione la directory di Bash della propria
installazione; il percorso sotto è quello predefinito, da adattare se diverso:

```powershell
$gitBash = Join-Path $env:ProgramFiles "Git/usr/bin"
$env:Path = "$gitBash;$env:Path"
uv run --locked python -c "import shutil; print(shutil.which('bash'))"
uv run --locked pytest -q tests/test_bash_syntax.py tests/test_agent_cycle_v0_4.py
uv run --locked pytest -q
```

Il percorso mostrato deve riferirsi al Bash scelto, per esempio quello di Git
for Windows. Il solo nome `bash` passato a un processo Windows può selezionare
il launcher WSL in System32 prima del `PATH`. Non occorre installare una
distribuzione WSL per questi test; un Bash non disponibile è un errore di
configurazione, non un test saltato o superato.

Il controllo dei blocchi `run` del workflow usa `tests/bash_syntax.py`:
risolve l'eseguibile dal `PATH`, passa il percorso assoluto a `subprocess` e
invia lo script come byte UTF-8, mantenendo i terminatori originali. Usa sempre
`bash -n`: analizza la sintassi senza eseguire lo script e rifiuta ogni uscita
non zero, riportando passo, eseguibile e diagnostica. Non modifica il workflow.

**Diagnosi del difetto osservato nella PR #179:** stdin in modalità testo su
Windows trasformava LF (`0a`) in CRLF (`0d0a`). Il launcher WSL selezionato dal
nome generico rifiutava il medesimo script che Git Bash tollerava, con
`syntax error: unexpected end of file`. Il problema si riproduce anche fuori
da pytest con un blocco `if`/here-document: non richiede altri test né gli
atlanti. La chiamata difettosa era già presente prima della PR #179.

Per confrontare il vecchio comportamento, questo comando usa intenzionalmente
nome generico e stdin testuale; l'esito dipende dal Bash avviato dall'host:

```powershell
uv run --locked python -c "import subprocess; subprocess.run(['bash', '-n'], input='if true; then\ntrue\nfi\n', text=True, check=True)"
```

Le regressioni verificano i byte ricevuti da un vero processo figlio, un
here-document valido, l'assenza di esecuzione e il rifiuto di sorgenti malformati.
Un PASS Linux non certifica le capacità del filesystem Windows.

I test delle modalità Git generano gli attacchi nell'indice di una repository
sintetica: non dipendono da `chmod`. Alcuni test richiedono davvero la creazione
di collegamenti simbolici: un probe rileva se l'host la consente. Se non la
consente, sono segnalati come saltati con motivazione, non come controlli
di sicurezza superati. Eseguirli anche su un host capace prima del rilascio.

## Pianificare il pacchetto senza costruirlo

Per riutilizzare gli input reali con un solo file locale vedere la
[chiusura tecnica parziale](v0_4_technical_closeout.md). `--inputs-file` accetta
solo percorsi dichiarativi, risolti rispetto al file; non esegue piani salvati.
I comandi individuali sotto restano compatibili.

Esempio con nomi indicativi: sostituire i percorsi con input locali verificati.
`plan` non scarica file e non crea la directory richiesta.

```powershell
uv run --locked epah outputs plan `
  --bundle work/input/pilot `
  --out-dir work/review-run-01
```

Il JSON distingue presenza degli input e possibilità di eseguire il piano.
Non dichiara validi contenuti, fonti o metodo. Il piano mostrato non è un file
di comandi eseguibile: `run` ricostruisce la catena consentita.

## Eseguire una catena completa

```powershell
uv run --locked epah outputs run `
  --bundle work/input/pilot `
  --h47-zip work/input/h47-review-schema2.zip `
  --h50-dir work/input/h50-preview `
  --h46-dir work/input/h46-preview `
  --h03-dir work/input/h03-preview `
  --h04-dir work/input/h04-preview `
  --h05-dir work/input/h05-preview `
  --housing-dir work/input/housing-preview `
  --out-dir work/review-run-02
```

In alternativa ai singoli percorsi, la [cartella fissa dei dati reali](v0_5_local_data_folder.md)
permette `epah outputs run --data-dir work/dati-reali`.

`--registry` e `--release-config` sono opzionali: i valori predefiniti sono
il registro canonico e la configurazione del pilota. Nessun comando modifica
questi input. La configurazione del pilota non certifica una release v0.4.

Senza tutti i candidati, `run` si blocca prima di creare output. Per una
revisione intenzionalmente parziale aggiungere `--allow-incomplete`; le serie
non acquisite restano assenti e la ricevuta non dichiara uno snapshot completo.
Il comando non cerca fonti sostitutive né corregge ricevute obsolete.

## Interpretare il risultato

Aprire `hub/index.html` nella nuova directory di esecuzione. `run.json` contiene
stato, passi, disponibilità e hash dei manifest/audit. La cartella `logs/`
permette di individuare il primo errore; `qa/` contiene i controlli indipendenti.

| Stato | Significato |
| --- | --- |
| `running` | Esecuzione non terminata; non assumere che il pacchetto sia pronto |
| `failed` | Un passo o un controllo finale è fallito; i log sono conservati |
| `technical_review_incomplete` | Catena verificata, ma almeno una serie resta assente |
| `technical_review_ready` | Catena verificata con tutte le 16 serie presenti; revisione umana e diffusione ancora da deliberare |

Durante ogni comando, `active_step` identifica il passo avviato. Se il comando
fallisce, non può essere avviato o viene interrotto con Ctrl+C, la ricevuta
passa a `failed` e registra `failed_step` ed `error`; i passi già conclusi e
i log restano disponibili. L'interruzione viene propagata e i passi successivi
non vengono avviati. Dopo un'esecuzione riuscita non resta un passo attivo.
Una terminazione forzata o lo spegnimento del computer possono ancora lasciare
`running`: in quel caso verificare i log, senza considerare pronto il pacchetto.
Per riprovare scegliere una nuova directory, conservando la precedente.

La catena comprende già i due audit. Il [controllo browser](v0_4_end_to_end_qa_step9.md),
la verifica visiva, il lettore di schermo e la stampa sono passi distinti.
Il browser non viene scaricato automaticamente. Lo script supporta
`EPAH_CHROMIUM` per indicare un eseguibile Chromium/Chrome installato.

## Dove fare una modifica

- Nuovo percorso operativo: servizio applicativo e delega nella CLI;
  non duplicare calcoli dentro `workflow_cli.py`.
- Aspetto dei prodotti: renderer dedicato, mantenendo invariato lo snapshot.
  I builder atlante sono `visual_atlas_v0_3.build` e `visual_atlas_v0_4.build`
  in `epah_diagnosis`; i corrispondenti script restano comandi compatibili.
- Scrittura delle directory: riusare `directory_publication.publish_directory`;
  niente pulizie ricorsive di output precedenti.
- Errore di metodo o fonte: documentare la proposta e la decisione richiesta;
  non cambiare unità, griglia o universo per superare un controllo.

Test pertinenti: `tests/test_review_workflow_v0_4.py`,
`tests/test_directory_publication.py`, regressioni del renderer o audit interessato.
Il controllo documentazione include automaticamente le guide `docs/v0_4_*.md`.

### Profili comunali integrati

La costruzione dei profili richiede, per ciascuno dei nove indicatori, un
Comune identificato, lo stato `Dato validato` e un periodo di riferimento
non vuoto. La classificazione SNAI deve avere una categoria non vuota.
Un dato marcato validato ma privo di queste informazioni blocca la costruzione,
con un messaggio che indica l'informazione da correggere. Lo zero numerico
resta un valore valido; i periodi testuali, come `normativo` o `2021/2025`,
vengono conservati. Il controllo non assegna validazione scientifica e non
impone l'allineamento temporale di indicatori riferiti a periodi diversi.

## Consultare i 23 candidati v0.5

Il [comando dashboard](v0_4_v05_indicator_dashboard.md) mostra schede,
grafici dei valori forniti e stato delle fonti. Esempio separato con dati
sintetici: `epah methodology dashboard --example --out-dir work/v05-example-01`.
La visualizzazione non completa le acquisizioni o i calcoli dei candidati.
