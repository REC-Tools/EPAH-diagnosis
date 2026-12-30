# Acquisire APE e gas dalle fonti aperte

I comandi `epah sources acquire` scaricano le fonti pubbliche disponibili,
conservano le risposte e preparano una copia locale per la revisione tecnica.
Il registro comunale definisce il perimetro richiesto; non vengono modificati
il catalogo degli indicatori, la matrice canonica o le approvazioni.

Le API anonime sono ospitate su `api.smartdatanet.it`:

| Fonte | API dati | Metadati |
| --- | --- | --- |
| APE Piemonte | [Sicee DataEntities](https://api.smartdatanet.it/api/Sicee_v_datigen_energetici_v2_8407/DataEntities) | [Catalogo Sicee](https://api.smartdatanet.it/metadataapi/api/v02/detail/Sicee_v_datigen_energetici_v2_8407) |
| Gas comunale Piemonte | [Download Gan](https://api.smartdatanet.it/api/Gan_vista_compl_comune_13662/download/13662/all) | [Catalogo Gan](https://api.smartdatanet.it/metadataapi/api/v02/detail/Gan_vista_compl_comune_13662) |

## Acquisizione e controllo

Eseguire i comandi dalla radice della repository, con le dipendenze del
lockfile installate. L'acquisizione richiede una connessione alle API della
fonte. Scegliere una directory nuova per ogni esecuzione e conservare insieme
risposte originali, risultati normalizzati e ricevute.

```powershell
uv run --locked epah sources acquire ape --out-dir work/ape-open-01
uv run --locked epah sources audit-open --run work/ape-open-01
```

Per il gas indicare esplicitamente gli anni da acquisire:

```powershell
uv run --locked epah sources acquire gas --years 2022 2023 --out-dir work/gas-open-01
uv run --locked epah sources audit-open --run work/gas-open-01
```

`--years` accetta uno o più anni interi distinti e non ha un valore
predefinito per il gas. Gli anni richiesti non sono una promessa di copertura:
verificare quelli effettivamente presenti nel pacchetto. Per gli APE l'opzione
non è supportata; non esiste un parametro per retrodatare la fotografia.

Per dichiarare il registro in modo esplicito, aggiungere
`--registry data/municipalities.csv` al comando di acquisizione. Il download
non ricostruisce dati assenti e un'acquisizione riuscita non garantisce
automaticamente dati utilizzabili per ogni Comune.

## File e stato dell'esecuzione

La directory contiene:

- `run.json`: richieste, hash SHA-256, data di acquisizione e fase;
- `registry.csv`: copia del registro usato per il perimetro;
- `raw/00000.response`, e successive: risposte API originali, inclusi i metadati;
- `records.csv`: dati preparati per la revisione;
- `coverage.csv`: copertura e assenze nel perimetro richiesto;
- `qa.json`: problemi rilevati, controlli e limiti.

`ready_for_source_review` indica il completamento dei controlli tecnici
previsti; `incomplete_source_review` conserva i risultati con problemi o
copertura incompleta e restituisce codice di uscita `2`. Le fasi `blocked` e
`interrupted` conservano ricevuta e risposte già scaricate; i risultati
normalizzati possono essere assenti. Ripartire in una nuova directory,
senza riutilizzare o correggere i file originali dell'esecuzione precedente.

## Come interpretare gli APE

La fotografia ottenuta dall'API descrive il contenuto disponibile al momento
del download, con data corrente nel fuso `Europe/Rome` registrata come `as_of`.
I flag correnti non ricostruiscono lo stato storico degli APE:
non usare una fotografia attuale come se fosse lo stock al 2025.

Un attestato indicato come attivo non è automaticamente valido per il
calcolo: vanno verificati date, classe energetica, uso residenziale e
perimetro. Una classe o una data mancante resta un motivo di esclusione o
di revisione, non diventa un valore imputato. La distribuzione degli
attestati non rappresenta tutto il patrimonio edilizio.

`records.csv` distingue attestati `eligible`, `excluded` e `quarantined`,
con le rispettive motivazioni. `eligible` significa che il record supera i
filtri tecnici dichiarati, non che l'attestato sia stato approvato
scientificamente o che identifichi un'abitazione unica. I conteggi per classe
in `coverage.csv` descrivono soltanto i record idonei nella fotografia corrente.
I controlli di paginazione intercettano incoerenze dichiarate dall'API, ma
non dimostrano che la fonte sia rimasta immutata durante l'intero download.
Conteggi variabili, pagine troncate, ordine incoerente e identificativi
duplicati bloccano l'acquisizione. Se un codice catastale compare associato
a Comuni diversi, restano in quarantena solo i record il cui Comune non è
quello del codice ufficiale: il nome e il codice si contraddicono e il
programma non decide quale dei due sia corretto. Se il codice non appartiene a
nessuno dei Comuni indicati, vanno in quarantena tutti. Fino al 30/12/2026
erano esclusi tutti i record con quel codice, anche quelli corretti: le
fotografie APE precedenti non superano più `audit-open` se contengono un caso
del genere e vanno riscaricate.

## Come interpretare il gas

Conservare distinti il codice `-1` della fonte, una cella vuota e uno zero
numerico. Non sostituire i primi due con zero e non includerli in somme come
se fossero consumi osservati. Gli anni richiesti devono restare riconoscibili
nei risultati e nelle ricevute.

Per ciascun campo numerico, le colonne con suffisso `_state` distinguono
`unknown` (`-1`), `missing` (vuoto), `source_zero` e `observed`. Una riga
comunale assente è `missing_source_row`; valori non interpretabili sono
`invalid`. Le colonne originali restano separate dai valori interpretati.
Uno zero della fonte non prova l'assenza di rete, famiglie o fabbisogno.
Valori ignoti o mancanti in qualsiasi campo numerico selezionato rendono il
pacchetto incompleto, anche quando il consumo domestico è disponibile.
I CSV di revisione proteggono il testo da formule di foglio elettronico
anteponendo un apostrofo quando necessario, anche al testo sorgente `-1`.
Per il confronto byte per byte usare le risposte in `raw/`; per i numeri
usare le colonne `_value` insieme alle rispettive colonne `_state`.

L'unità dichiarata dalla fonte e l'idoneità del dato all'indicatore richiedono
revisione. L'acquisizione non converte automaticamente il gas in energia e
non produce un indicatore comunale di povertà energetica.

## Limiti dell'audit

`epah sources audit-open --run <directory>` controlla la coerenza del pacchetto
locale e delle sue ricevute, verifica gli hash e ripete le trasformazioni
dalle risposte archiviate senza connessione alla fonte. Può riuscire anche
per un pacchetto `incomplete_source_review`: in quel caso conferma la
riproducibilità delle assenze e dei problemi, non la completezza dei dati.
Controllare sempre anche `run.json`, `coverage.csv` e `qa.json`.

Conservare il pacchetto originale invariato;
annotazioni e decisioni di revisione vanno registrate separatamente.

Lo stato resta `technical_draft_do_not_publish`, senza approvazione
scientifica o autorizzazione alla pubblicazione. Il superamento dell'audit
non certifica la rappresentatività della fonte, non valida retroattivamente
gli attestati e non promuove osservazioni nella matrice canonica.

Le directory `work/` sono locali e ignorate da Git. Non aggiungere alla PR
risposte territoriali scaricate, pacchetti di esecuzione o evidenze private.
