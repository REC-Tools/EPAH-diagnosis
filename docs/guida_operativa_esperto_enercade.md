# Guida operativa per Windows (PowerShell): esperto EPAH ed Enercade

Destinatari: l'esperto EPAH e Enercade, i primi due utenti che preparano gli
output con dati reali sul proprio computer.

Stato di tutto ciò che si produce: `technical_draft_do_not_publish`. Sono bozze
tecniche, senza approvazione scientifica. Una run riuscita non significa che i
risultati siano validi o pubblicabili.

> [!IMPORTANT]
> - I dati reali restano sul PC, nella cartella `work/` (esclusa da Git).
> - La cartella `work/dati-reali/riservato/` **non esce mai dal PC**: niente
>   questionari, contatti o materiale personale su GitHub, nel sito o in una PR.
> - Gli indicatori descrivono il territorio. Non misurano la povertà energetica
>   delle famiglie, e non ci sono graduatorie né punteggi compositi.

Tutti i comandi si lanciano dalla cartella del repository, in PowerShell.
I comandi sono verificati con `uv run --locked epah --help` e con `epah COMANDO --help`.
I messaggi di errore citati qui vengono dal codice (`src/epah_diagnosis/`).

---

## 0. Cosa serve (una volta)

- Windows con PowerShell.
- **Git per Windows**, per `git pull` e per il push del sito.
- **uv**, il gestore di Python e dei pacchetti usato dal progetto.
- Connessione internet per installare uv e le dipendenze, per `git pull` e `git push`,
  per i comandi `epah fonti ...` (anche tramite `epah aggiorna --con-fonti`) e per
  scaricare gli artefatti di GitHub. La costruzione degli output funziona offline.

### 0.1 Installare uv

Aprire PowerShell e lanciare (il comando è quello della
[documentazione ufficiale di uv](https://docs.astral.sh/uv/getting-started/installation/)):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Chiudere e riaprire PowerShell, poi verificare:

```powershell
uv --version
```

Se `uv` non viene trovato, riaprire PowerShell. Se resta non trovato, controllare
il PATH con il manutentore (da verificare sul PC).

---

## 1. Aggiornare il repository

Dalla cartella del repository (quella clonata da GitHub):

```powershell
git pull
```

Poi installare le dipendenze, con la versione bloccata nel file `uv.lock`:

```powershell
uv sync --python 3.11 --locked
```

- `--locked` usa esattamente le versioni del progetto. Non cambiarlo.
- Il comando può scaricare anche l'interprete Python 3.11 (da verificare sul PC).
- Se `git pull` segnala modifiche locali ai file tracciati, non forzare nulla:
  chiedere al manutentore prima di proseguire.

---

## 2. Creare la cartella dei dati reali (una volta)

```powershell
uv run --locked epah dati init
```

- **Cosa fa:** crea `work/dati-reali/` con una sottocartella per ogni fonte e un file
  `LEGGIMI.txt`. Non sovrascrive file già presenti, quindi si può ripetere.
- **Dove va:** `work\dati-reali\`.
- Le sottocartelle sono: `pilota`, `h47`, `h50`, `h46`, `h03`, `h04`, `h05`,
  `abitazioni` e `riservato`.

### 2.1 Copiare il bundle pilota

Il bundle pilota v0.1 (`v0.1.0-pilot`) è obbligatorio. Copiare il **contenuto**
della cartella, non la cartella stessa (da verificare dove si trova il bundle
sul PC: chiederlo al manutentore):

```powershell
Copy-Item "C:\percorso\v0.1.0-pilot\*" work\dati-reali\pilota\ -Recurse
```

Dentro `pilota\` devono stare direttamente questi file:
`release_manifest.json`, `municipality_profile.csv` e `municipality_profile.geojson`.

Se la copia crea una sottocartella `v0.1.0-pilot` dentro `pilota\`, l'inventario
lo segnala con un messaggio del tipo: *"I file del bundle sono nella sottocartella
'...': spostare il suo contenuto direttamente in pilota/"*. Spostare i file a mano
nella cartella `pilota\` e rilanciare l'inventario.

### 2.2 Mettere lo ZIP di H47

H47 (residenti 0-11 anni) si crea sul PC dal file ISTAT della popolazione:

```powershell
uv run --locked epah fonti residenti-0-11 --installa
```

Il comando controlla il file ISTAT, ricalcola i 27 Comuni due volte in modo indipendente
e copia lo ZIP in `work\dati-reali\h47\`. Se la cartella contiene già uno ZIP si ferma:
spostare prima quello vecchio in un'altra cartella di `work\`.

- `BLOCKED ... il file ISTAT non è quello verificato`: ISTAT ha ripubblicato il file.
  Avvisare il manutentore, non modificare a mano l'impronta
  ([revisione dei dati](v0_6_revisione_posas_2026.md)).
- In `h47\` può esserci un solo ZIP. Con due file o con file diversi, lo stato
  diventa `!!` (vedi sotto).

---

## 3. Controllare cosa c'è (inventario)

```powershell
uv run --locked epah dati inventario
```

- **Cosa fa:** elenca per ogni sottocartella se è presente, vuota o non valida, con
  numero di file, dimensione e impronta SHA-256. Mostra anche le lacune. **Non
  modifica nulla.**
- **Dove va:** solo a schermo. Per il formato per i controlli automatici, aggiungere `--json`.
- Legenda: `OK` presente · `--` vuota o assente · `!!` non valida (con la riga
  `->` che spiega il problema).
- La riga finale dice `Pronto: ...` oppure `BLOCCANTE: ...`.

L'inventario controlla solo la **presenza** dei file, non il loro contenuto. La
verifica vera la fanno i programmi di costruzione e di audit.

---

## 4. Fonti online (opzionali, una per una)

Questi comandi scaricano fonti pubbliche e preparano anteprime da revisionare.
Ogni comando crea una cartella **nuova** dentro `work\fonti\`, con la data e l'ora
nel nome, quindi si può rilanciare senza perdere le prove precedenti.

`uv run --locked epah fonti` (senza nome) elenca tutte le fonti disponibili;
`uv run --locked epah fonti NOME --help` ne mostra le opzioni.
Dettagli e cautele: [fonti pubbliche online](v0_5_fonti_online.md).

| Comando | Cosa produce | Dove va |
| --- | --- | --- |
| `epah fonti istat-famiglie` | Famiglie di 1 persona e di 5 o più componenti (ISTAT) | `work\fonti\istat-famiglie-<data-ora>\famiglie_per_comune.csv` |
| `epah fonti gas` | Rete gas e consumo domestico per Comune (Regione Piemonte) | `work\fonti\gas-<data-ora>\gas_per_comune.csv` |
| `epah fonti ape-fg --installa` | H05: APE residenziali in classe F/G | `work\fonti\ape-fg-<data-ora>\h05\`, e con `--installa` copia in `work\dati-reali\h05\` |
| `epah fonti abitazioni --installa` | Abitazioni non occupate da residenti (ISTAT 2023) | `work\fonti\abitazioni-<data-ora>\abitazioni\`, e con `--installa` copia in `work\dati-reali\abitazioni\` |
| `epah fonti fermate` | Fermate autobus per Comune (registro regionale TPL) | `work\fonti\fermate-<data-ora>\fermate_per_comune.csv` |
| `epah fonti fermate-1km` | Residenti entro 1 km da una fermata (sezioni ISTAT 2021) | `work\fonti\distanza-fermate-<data-ora>\` |
| `epah fonti frequenza-bus` | Corse autobus in un giorno feriale (GTFS, H28) | `work\fonti\frequenza-bus-<data-ora>\` |
| `epah fonti clima --maschera FILE --installa` | H03/H04: gradi-giorno ARPA NWIOI | `work\fonti\clima-<data-ora>\`, e con `--installa` copia in `work\dati-reali\h03\` e `h04\` |

Ogni cartella contiene anche originali, codebook, manifest con SHA-256 e
`riepilogo.json` quando la fonte lo prevede. La dashboard usa le anteprime più
recenti che coprono i 27 Comuni.

### 4.1 `epah fonti istat-famiglie`

```powershell
uv run --locked epah fonti istat-famiglie
```

- Scarica da ISTAT. Se la rete non funziona, usare un export già scaricato:
  `--structure-file struttura.xml --data-file dati.csv`. Servono **entrambi**.
- Le celle vuote possono diventare zero solo se le classi sommano al totale
  del Comune; le ricostruzioni sono elencate in `zeri_ricostruiti`.
- Anteprima per la revisione: da sola non aggiunge un indicatore all'atlante
  (vedi il punto 5.1).

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `Attesi 27 Comuni, trovati N` | Il registro Comuni non è quello atteso. Non correggere a mano: avvisare il manutentore. |
| `Nessun anno con tutti i 27 Comuni` | La fonte non ha un anno completo. Il comando non inventa dati. Attendere o segnalare. |
| `Non riesco a riconoscere senza ambiguità la dimensione 'numero di componenti'` | Le etichette ISTAT sono cambiate. Vedere `codebook.json` nella cartella di prova (`mapping_needed`) e chiedere al manutentore. |
| `ISTAT HTTP ...` o `Errore di rete verso ISTAT` | Riprovare più tardi, oppure usare la modalità offline descritta sopra. |
| `Per la modalità offline servono sia --structure-file sia --data-file` | Passare entrambi i file, non uno solo. |
| `Destinazione già esistente` | Rilanciare senza `--out-dir`: il nome viene creato con data e ora. |

Quando compare `Le prove sono in ...`, la cartella indicata contiene gli originali
scaricati: conservarli e non cancellarli.

### 4.2 `epah fonti gas`

```powershell
uv run --locked epah fonti gas
```

- Usa l'acquisizione verificata della Regione Piemonte. Gli anni sono gli ultimi sei;
  per riusare una acquisizione già fatta senza rete: `--run <cartella>`.
- `--anni` vale solo per un nuovo download. Con `--run` il comando si ferma.
- "COMUNE NON IN GAS" è una dichiarazione della Regione. Uno zero di consumo
  **non dimostra** l'assenza di rete.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `BLOCKED: --anni vale solo per un nuovo download, non con --run` | Togliere `--anni` oppure togliere `--run`. |
| `La fonte gas non contiene righe per i 27 Comuni negli anni richiesti` | La fonte è incompleta per quegli anni. Provare altri anni con `--anni`, oppure segnalare. |
| `BLOCKED: FileNotFoundError: ...` | La cartella indicata con `--run` non esiste o è incompleta. Controllare il percorso. |

### 4.3 `epah fonti ape-fg --installa`

```powershell
uv run --locked epah fonti ape-fg --installa
```

- Scarica la fotografia corrente degli APE della Regione Piemonte e conta i certificati
  validi per Comune. Il filtro "residenziale" **non è verificato**.
- `--installa` copia il pacchetto in `work\dati-reali\h05\`, ma **solo se la cartella è vuota**.
- Il pacchetto H05 non è una serie storica: la data di riferimento è quella della fotografia.
- I Comuni senza nessun APE residenziale valido restano **dato mancante**, mai zero, e il comando li elenca (decisione del 3/12/2026). Levone e Locana mancavano per tre codici catastali sbagliati nella fonte: dal 30/12/2026 una nuova fotografia copre 27 Comuni su 27.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `BLOCKED: ValueError: H05: nessun Comune ha certificati validi` | La fonte non ha restituito APE residenziali validi. Rilanciare più tardi e segnalare se si ripete. |
| `BLOCKED: ValueError: La fotografia APE ha più date di riferimento` | La fonte è cambiata durante il download. Rilanciare il comando. |
| `BLOCKED: FileNotFoundError: Cartella ... assente` | Eseguire prima `uv run --locked epah dati init`. |
| `BLOCKED: FileExistsError: ... non è vuota` | `h05\` contiene già un pacchetto. Non cancellare i file alla cieca: spostarli in una cartella di copia (per esempio `work\dati-reali\h05-precedente\`) oppure chiedere al manutentore. |

### 4.4 `epah fonti abitazioni --installa`

```powershell
uv run --locked epah fonti abitazioni --installa
```

- Scarica lo ZIP ISTAT dei dati per sezione di censimento (dicembre 2023) e somma per Comune
  le categorie A2, A3 e A8. Se è già scaricato: `--zip <file>` oppure `--xlsx <file>`.
- "Non occupate da residenti" **non** significa case vuote, sfitte o seconde case.
- `--installa` copia in `work\dati-reali\abitazioni\`, solo se la cartella è vuota.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `Atteso un solo file Piemonte R01 2023 .xlsx nello ZIP` | Lo ZIP non è quello regionale atteso. Riscaricare o usare `--xlsx`. |
| `File regionale anomalo: oltre 300 MB` oppure `ZIP ISTAT oltre il limite previsto` | Il file non è quello previsto. Non forzare: avvisare il manutentore. |
| `A2 + A3 diverso da A8 per [...]: categorie da rivedere a mano` | Il comando si ferma per non nascondere errori. Serve una revisione manuale. |
| `Comuni senza sezioni nel file` | Il file non copre tutti i 27 Comuni. Controllare la fonte. |

### 4.5 `epah fonti fermate`

```powershell
uv run --locked epah fonti fermate
```

- Conta le fermate autobus per Comune dal registro regionale. È solo un primo passo
  (H27): **non misura la frequenza** del servizio (per quella c'è H28,
  `epah fonti frequenza-bus`).
- Il comando scarica le pagine una dopo l'altra. Se non riesce a completare la
  lettura, si ferma e non scrive un risultato parziale.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `Il WFS regionale ha risposto con un errore` | Riprovare più tardi. |
| `Paginazione non conclusa dopo N pagine: dati incompleti` | Non usare la cartella. Riprovare; se persiste, avvisare il manutentore. |
| `Campo del codice ISTAT del Comune non identificabile` | La struttura della fonte è cambiata. Segnalare. |
| `Il WFS non ha restituito fermate` | Fonte vuota o non raggiungibile. Riprovare. |

### 4.6 Fermate entro 1 km, frequenza bus e clima

```powershell
uv run --locked epah fonti fermate-1km
uv run --locked epah fonti frequenza-bus
uv run --locked epah fonti clima --maschera C:\percorso\maschera_NWIOI.nc --installa
```

- `fermate-1km` riusa l'ultima cartella `fermate-*` completa: lanciare prima
  `epah fonti fermate`.
- `frequenza-bus` usa i confini del bundle pilota (punto 2.1) o quelli indicati
  con `--confini`. Conta le corse distinte, non le partenze da ogni fermata. Con
  `--run work\fonti\frequenza-bus-<data-ora>` ricalcola sul feed già scaricato, senza rete.
- `clima` richiede la maschera regionale ARPA NWIOI, da scaricare a mano (vedi
  [fonti online](v0_5_fonti_online.md)). Con `--installa` copia in `h03\` e `h04\`
  solo se **entrambe** le cartelle sono vuote.

| Messaggio (contiene) | Cosa fare |
| --- | --- |
| `Nessuna run 'fermate-*' completa in work/fonti` | Lanciare prima `epah fonti fermate`. |
| `Confini dei 27 Comuni non trovati` | Copiare il bundle pilota in `pilota\` oppure usare `--confini`. |
| `Manca la maschera regionale NWIOI 0/1` | Aggiungere `--maschera FILE`. |
| `non è vuota: svuotarla a mano` | `h03\` o `h04\` contengono già un pacchetto: spostarlo in una cartella di copia. |

### 4.7 Le altre fonti (quelle del registro delle decisioni)

| Comando | Cosa produce | Nota |
| --- | --- | --- |
| `epah fonti ape-ab` | APE residenziali nelle classi migliori | Riusa l'ultima fotografia APE in `work\fonti\`; `--scarica` ne prende una nuova |
| `epah fonti impianti-termici` | Gruppi termici dal catasto CIT Piemonte | Online |
| `epah fonti ondate-calore-freddo --file FILE` | Giorni di ondata di calore (proiezioni Copernicus C3S; il freddo non è disponibile per l'Italia) | Il file va scaricato prima |
| `epah fonti tensione-abitativa` | Classificazioni regionali del disagio abitativo | Online |
| `epah fonti urbanizzazione` | Grado di urbanizzazione (Eurostat) | Online |
| `epah fonti consumi-elettrici` | Consumo elettrico domestico, provincia di Torino e Italia | Contesto, non per Comune |
| `epah fonti decessi-stagionali` | Decessi estate/inverno, somma dei 27 Comuni | Non per Comune |
| `epah fonti patto-sindaci` | Patto dei Sindaci | Raccolta a mano, in tre passi: `modello`, `controlla FILE`, poi `epah fonti patto-sindaci FILE` |
| `epah fonti anziani-80` | Quota di residenti con 80 anni e più (ISTAT POSAS) | Online; `--file FILE` per un file già scaricato |
| `epah fonti pm10-legna` | PM10 da riscaldamento a legna per famiglia (inventario IREA) | Online; prima `epah fonti istat-famiglie` |
| `epah fonti cers-fervores` | Comuni soci fondatori della CERS Fervores | Online |
| `epah fonti auto-euro4` | Quota di auto sotto la classe Euro 4 (ISTAT su dati ACI) | Online; `--file FILE` per un file già scaricato |
| `epah fonti monogenitori` | Quota di famiglie con un solo genitore (ISTAT, Censimento 2021) | Online; `--file FILE` per un file già scaricato |
| `epah fonti case-singole` | Quota di abitazioni occupate in edifici con un solo alloggio (ISTAT, Censimento 2021) | Online; `--file FILE` per un file già scaricato |
| `epah fonti occupati` | Tasso di occupazione tra 20 e 64 anni (ISTAT, Censimento permanente, 2023) | Online; `--file FILE` per un file già scaricato |
| `epah fonti stress-termico --file FILE` | Giorni di stress da caldo e da freddo all'aperto (UTCI, Copernicus, 2025) | Il file annuale va scaricato prima dal CDS (serve un account) |
| `epah fonti pendolari` | Quota di chi lavora fuori Comune fra i pendolari per lavoro (ISTAT, Censimento permanente, 2019) | Online; `--file FILE` per un file già scaricato |
| `epah fonti ape-impianti` | Quota di certificati energetici residenziali senza impianto di riscaldamento e con solare (Regione Piemonte) | Online, qualche minuto; `--file FILE` per rifare i conti su dati già scaricati |
| `epah fonti reddito-lavoro` | Reddito medio da lavoro dipendente (MEF IRPEF) | Online; `--file FILE` per lo ZIP già scaricato, anche da `redditi-mef` |
| `epah fonti famiglie-straniere` | Quota di famiglie composte solo da stranieri (ISTAT, Censimento permanente, 2023) | Online; `--file FILE` per un file già scaricato |
| `epah fonti fibra` | Copertura della fibra FTTH (ISTAT su dati AGCOM, 2024) | Online; `--file FILE` per un file già scaricato |
| `epah fonti redditi-mef` | Reddito medio per contribuente e quota del reddito da pensioni (MEF IRPEF) | Online; `--file FILE` per un file già scaricato |
| `epah fonti affitto` | Quota di famiglie in affitto nel 2021 (V05-19) | Offline: serve il pacchetto fonti revisionato in `work\source-review\` (oppure `--source-pack`) |

Le cartelle di anteprima sono in `work\fonti\`. `epah aggiorna --con-fonti` **non**
esegue queste undici fonti: vanno lanciate a mano.

---

## 5. Costruire gli output

```powershell
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete
```

- **Cosa fa:** costruisce atlante, schede comunali, controlli e revisione, in sequenza.
  Si ferma al primo errore.
- **Dove va:** una cartella nuova `work\runs\AAAAMMGG-HHMMSS\`. Le run precedenti restano.
- `--allow-incomplete` serve finché mancano dei candidati (per esempio H05 o H03/H04).
  Le sezioni mancanti restano visibili come "non acquisito": un dato assente non vale zero.
- In `run.json` la sezione `input_configuration` registra la cartella dati e
  l'impronta dell'inventario: si sa con quali file è stata fatta la run.
- Il comando stampa un riepilogo JSON. Il campo `status` in `run.json` può essere:
  `technical_review_incomplete` o `technical_review_ready` (riuscita),
  `failed` (fallita), `running` (in corso).

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `Manca il bundle pilota in pilota/: impossibile costruire gli output` | Tornare al punto 2.1. |
| `Sottocartelle non valide: ... Controllare con 'epah dati inventario'` | Correggere le cartelle con `!!` indicate dall'inventario. |
| `Do not mix...` oppure `Do not mix --data-dir with individual input options` | Non combinare `--data-dir` con altre opzioni di input (per esempio `--h47-zip`). |
| `Run output must be outside the data folder` | Non usare una destinazione dentro `work\dati-reali\`. Lasciare il valore predefinito. |
| `Choose a new run directory; preserve previous evidence` | La cartella indicata esiste già. Lasciare il valore predefinito, oppure scegliere un nome nuovo. |
| `Incomplete inputs; recover missing candidates or explicitly use --allow-incomplete` | Mancano dei candidati. Aggiungere `--allow-incomplete`, oppure completare le fonti. |
| `Stage <nome> failed; inspect this run's logs` (`<nome>`: `atlas`, `review`, `hub`, `audit_pack`, `audit_hub`) | Aprire `work\runs\<run>\logs\<nome>.log` e leggere l'ultima riga di errore. |
| `Missing or unsuccessful independent audit: <file>` | Un controllo indipendente non ha prodotto il file. Non ignorarlo: leggere i log e segnalare. |
| `L'atlante non rispetta il contratto ...` | I Comuni non sono 27, lo stato non è di bozza oppure gli indicatori non corrispondono al registro `config/atlas_indicators.json`. Non modificare i file a mano: segnalare con il messaggio completo. |
| `Missing reviewed script: ...; use a source checkout` | Non si sta usando un vero checkout del repository. Tornare alla cartella clonata e rilanciare. |

Se la run finisce con `failed`, non ripetere il comando nella stessa cartella: il
programma non la sovrascrive. Lanciare di nuovo senza `--out-dir`.

### 5.1 Quali indicatori contiene l'atlante

L'atlante non ha un numero fisso di indicatori. L'elenco è nel registro
[`config/atlas_indicators.json`](../config/atlas_indicators.json): il nucleo v0.4 e
gli indicatori da fonti aperte approvati per l'atlante. Il registro non va modificato
da chi prepara gli output: la procedura è in
[aggiungere un indicatore](v0_6_aggiungere_indicatore.md).

Per vedere un indicatore da fonte aperta servono:

1. una decisione `approvato`, con atlante "sì", nel registro delle decisioni;
2. un'anteprima completa della fonte in `work\fonti\` (punto 4);
3. output rigenerati dopo questi due passi, con `epah aggiorna` (oppure i punti 5 e 6).

Questi indicatori compaiono direttamente nell'atlante, dopo quelli del nucleo.
Un indicatore senza anteprima non viene inventato: resta fuori.

### 5.2 Registro delle decisioni

```powershell
uv run --locked epah decisioni elenco
uv run --locked epah decisioni mostra urbanizzazione
```

- `elenco` mostra per ogni indicatore l'ultima decisione, se va nell'atlante e
  l'ultima anteprima sul PC. `mostra` apre il dettaglio di uno. Non modificano nulla.
- La decisione è del manutentore, che la registra con
  `epah decisioni approva IND --da "Nome Cognome"` (oppure `respingi` o `sospendi`).
  Il comando chiede conferma, scrive in `docs/v0_5_decisioni_indicatori.json` e
  stampa i comandi Git da eseguire.
- Se l'anteprima è cambiata rispetto a quella esaminata all'approvazione,
  l'indicatore viene segnalato o resta fuori: avvisare il manutentore.
- "Approvato" è una scelta tecnica, non un'approvazione scientifica.

Messaggi `BLOCKED` tipici:

| Messaggio (contiene) | Cosa fare |
| --- | --- |
| `indicatore sconosciuto` | Usare uno dei nomi elencati nel messaggio. |
| `nessuna anteprima completa di` | Lanciare prima `epah fonti NOME` e controllarla con `epah decisioni mostra NOME`. |
| `voci non presenti nell'anteprima` | Correggere `--voci` con quelle elencate nel messaggio. |

Riferimento: [decisioni sugli indicatori](v0_5_decisioni_indicatori.md).

---

## 6. Vista per Comune

```powershell
uv run --locked epah dashboard comuni
```

- **Cosa fa:** crea `comuni.html` nell'ultima run riuscita (o in quella indicata con
  `--run-dir work\runs\AAAAMMGG-HHMMSS`).
- **Dove va:** dentro la cartella della run, per esempio `work\runs\<run>\comuni.html`.
  Se esiste già, il comando crea `comuni-2.html`, `comuni-3.html` e così via.
- Scrive anche, in `work\runs\<run>\hub\atlas\`, le pagine **Segnali**
  (`segnali.html`) e **Decisioni** (`decisioni.html`) e, quando prevista, la pagina
  `integrativi.html`, breve rimando all'atlante per i vecchi link.
- Aprirlo con un doppio clic nel browser. La pagina porta la scritta
  "BOZZA TECNICA - NON PUBBLICARE".
- Le anteprime online (`work\fonti\`) compaiono in una sezione separata, fuori
  dall'atlante. Per escluderle: `--senza-anteprime`.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `BLOCKED: Nessuna run riuscita in ...` | Lanciare prima `epah outputs run` (punto 5). |
| `La run ... non contiene hub/atlas/atlas_data.json` | La run non è completa. Usare un'altra run o rilanciare. |
| `Destinazione già esistente, scegliere un nuovo file` | Il file indicato con `--out` c'è già. Usare un nome nuovo, oppure togliere `--out`. |

### 6.1 La pagina Segnali

Serve al gruppo di lavoro che sceglie i Comuni da cui partire con il questionario.
Per ogni indicatore con un verso di lettura dichiarato segna i Comuni nel quarto meno
favorevole (o nelle categorie indicate). I segnali **non si pesano, non formano un punteggio e
non formano una graduatoria**; l'ultima colonna conta i segnali di ogni Comune sugli
indicatori con un dato, solo per tenere traccia. Un dato mancante resta "dato mancante". La scelta dei
Comuni spetta all'Unione Montana. Metodo e limiti:
[segnali per il questionario](v0_5_segnali_questionario.md).

---

## 7. Pubblicare le bozze sul sito (GitHub Pages)

Il sito pubblica solo l'ultima run riuscita, con la barra "BOZZA TECNICA" in
ogni pagina. La decisione di pubblicare è del manutentore (decisione del
**3 dicembre 2026**, riportata in `AGENTS.md`): **prima di fare il push, confermare
con il manutentore.** Il push su `main` avvia la pubblicazione.

### 7.1 Preparare la cartella `site\`

```powershell
uv run --locked epah sito prepara --solo-controllo
uv run --locked epah sito prepara
```

- `--solo-controllo` esegue gli stessi controlli e dice cosa verrebbe pubblicato,
  senza toccare `site\`.

- **Cosa fa:** sostituisce la cartella `site\` con l'ultima run riuscita, ricrea
  `comuni.html` e toglie i percorsi del PC (per esempio `C:\Users\...`).
- Si ferma se trova un file della cartella `riservato` o un percorso locale rimasto.
- Se `site\` esiste ma non è un sito EPAH, si ferma: non cancellare la cartella a mano.

Messaggi `BLOCKED` tipici:

| Messaggio (inizio) | Cosa fare |
| --- | --- |
| `File della cartella riservata nel sito: ...` | **Fermarsi.** Non pubblicare e avvisare il manutentore: materiale riservato è finito negli output della run. |
| `Percorso locale rimasto in ...; sito non preparato` | Non pubblicare. Segnalare il file. |
| `Percorso locale nel file ... (per esempio nei metadati del PDF)` | Rigenerare il file senza il percorso del PC; se non si sa come, segnalare. |
| `Copia di riserva di una preparazione interrotta: ...` | Seguire il messaggio: se `site\` è a posto cancellare la copia a mano, altrimenti rinominarla in `site`. |
| `La run ... non è riuscita ...` | Il sito accetta solo run riuscite. Togliere `--run-dir`, oppure rilanciare `epah outputs run`. |
| `La run ... contiene dati di prova ...` | Non pubblicare. Togliere `--run-dir`: il comando sceglie da solo l'ultima run con dati veri. |
| `La run ... non contiene hub/index.html` | La run non è completa. Usarne un'altra. |
| `... esiste ma non è un sito EPAH; scegliere un'altra cartella` | Usare `--out-dir` con un nome diverso, oppure chiedere al manutentore. |
| `Nessuna run riuscita in ...` | Lanciare prima `epah outputs run`. |

### 7.2 Commit e push

Solo dopo aver preparato il sito con successo e aver avuto conferma:

```powershell
git add site
git commit -m "sito: aggiorna"
git push
```

- Il workflow `pages.yml` ricontrolla percorsi locali e cartella riservata, poi pubblica.
- Dopo un paio di minuti il sito è su <https://rec-tools.github.io/EPAH-diagnosis/>.
- Il push va fatto su `main` (direttamente o con una PR): la modalità va confermata
  con il manutentore (da verificare).
- Non aggiungere a Git nessun altro file: non `work\`, non `riservato\`, non `data\`.

Riferimento: [sito GitHub Pages](v0_5_github_pages.md).

---

## 8. Gestire le run

```powershell
uv run --locked epah runs elenco
uv run --locked epah runs pulisci --prova
uv run --locked epah runs pulisci
```

- `elenco` mostra per ogni run stato, dimensione, indicatori presenti, se c'è
  `comuni.html`, e il passo in cui una run fallita si è fermata. Segna l'ultima riuscita: conta la data, non il nome della
  cartella, e le run con dati di prova sono escluse.
- `pulisci --prova` mostra cosa sposterebbe, senza farlo. Usarlo sempre prima.
- `pulisci` sposta **solo** le run con stato `failed` in `work\runs\_da_cancellare\`.
  Nessun file viene cancellato. La cartella `_da_cancellare` si svuota a mano,
  dopo aver controllato.
- Le run riuscite, in corso o senza `run.json` leggibile non vengono toccate.

---

## 9. La cartella `riservato\`

- `work\dati-reali\riservato\` serve per questionari, contatti e altro materiale personale.
- La catena degli output non la legge e non la include. L'inventario conta solo quanti
  file ci sono, senza elencarli. La leggono soltanto i comandi `epah questionario`
  (punto 9.1).
- **Mai** copiare questo materiale nel repository, nel sito, in una PR o in una
  chat. Il sito si ferma se la trova, ma la regola resta la nostra.

### 9.1 Questionario famiglie

Lo strumento scelto per il questionario è **KoboToolbox**, sul server UE. Passaggi e impostazioni
sono in [questionario famiglie](v0_5_questionario.md). Salvare il CSV esportato in `riservato\`,
senza modificarlo.

```powershell
uv run --locked epah questionario modulo --prova
uv run --locked epah questionario controlla work\dati-reali\riservato\questionario\export.csv
uv run --locked epah questionario aggrega work\dati-reali\riservato\questionario\export.csv
```

- `modulo` scrive il modulo da importare in KoboToolbox; `modello` il CSV vuoto e il codebook.
  Tutti in `riservato\questionario\`.
- `controlla` non modifica nulla; se risponde `BLOCKED`, correggere l'esportazione.
- `aggrega` si usa **una volta sola, a raccolta chiusa**, e si ferma se il conteggio esiste già.
  Scrive solo conteggi, con le celle piccole nascoste, in
  `work\dati-reali\questionario-aggregato\`. Sono conteggi descrittivi, non stime di
  povertà energetica, e restano bozze da non pubblicare.
- Il messaggio `Il file va tenuto in ...` indica che il CSV è fuori da `riservato\`:
  spostarlo (non copiarlo) lì.

---

## 10. Riepilogo dei comandi, in ordine

```powershell
git pull
uv sync --python 3.11 --locked
uv run --locked epah dati init
Copy-Item "C:\percorso\v0.1.0-pilot\*" work\dati-reali\pilota\ -Recurse
uv run --locked epah dati inventario
uv run --locked epah fonti istat-famiglie
uv run --locked epah fonti gas
uv run --locked epah fonti ape-fg --installa
uv run --locked epah fonti abitazioni --installa
uv run --locked epah fonti fermate
uv run --locked epah decisioni elenco
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete
uv run --locked epah dashboard comuni
uv run --locked epah runs elenco
uv run --locked epah runs pulisci --prova
```

Le fonti del punto 4 sono opzionali (qui sopra solo le prime cinque). Ognuna va lanciata una volta alla volta e
controllata prima della successiva.

### Pubblicazione del sito: a parte, dopo la conferma

Non incollare questi comandi insieme ai precedenti. Prima controllare cosa
verrebbe pubblicato, senza toccare `site\`:

```powershell
uv run --locked epah sito prepara --solo-controllo
```

Solo se il controllo riesce **e** il manutentore ha confermato (punto 7):

```powershell
uv run --locked epah sito prepara
```

Solo se è riuscito:

```powershell
git add site
git status
git commit -m "sito: aggiorna" -- site
```

Infine, da solo (invia anche eventuali altri commit locali: controllarli prima):

```powershell
git push
```

### Scorciatoia: `epah aggiorna`

Quando la cartella dei dati è già pronta, i passi 3, 5, 6 e la preparazione di
`site\` del punto 7 si fanno con un solo comando:

```powershell
uv run --locked epah aggiorna              # inventario, run, dashboard, site\
uv run --locked epah aggiorna --con-fonti  # prima scarica istat-famiglie, gas, fermate, fermate-1km, frequenza-bus
uv run --locked epah aggiorna --con-fonti --maschera C:\percorso\maschera_NWIOI.nc  # anche il clima (H03/H04)
uv run --locked epah aggiorna --senza-sito # tutto tranne site\
```

Ogni passo stampa `[n/N] nome del passo`. Se un passo si blocca, il comando si
ferma e scrive `BLOCKED al passo n (nome)`: il messaggio subito sopra dice cosa
fare. Una fonte online non riuscita non blocca: viene segnalata e saltata.
La fonte clima parte solo con `--maschera FILE` (la maschera ARPA NWIOI si
scarica a mano, vedi [fonti online](v0_5_fonti_online.md)); senza, il riepilogo
finale scrive `Saltata per scelta: clima`, che non è un errore. Da `aggiorna` il
clima resta un'anteprima in `work\fonti\clima-<data>\`: non viene mai copiato
in `h03\` e `h04\`.
`ape-fg --installa` e `abitazioni --installa` restano manuali, perché scrivono in
`work\dati-reali\`. Il comando non fa mai `git push`: per pubblicare il sito
servono ancora `git add site`, `git commit` e `git push`.

---

## Quando chiedere aiuto

Chiedere al manutentore prima di procedere se:

- un messaggio non è nelle tabelle sopra;
- `epah dati inventario` mostra `BLOCCANTE` dopo aver copiato il bundle;
- una fonte cambia struttura (`mapping_needed`, `Attesi 27 Comuni`);
- si vuole pubblicare il sito o cambiare file in `site\`;
- un file del `riservato\` sembra finito fuori dalla sua cartella.

Per la lista delle decisioni ancora aperte: [nota per il gruppo di lavoro](nota_decisioni_gruppo_di_lavoro.md).
Per i comandi e la struttura del progetto: [cartella dati reali](v0_5_local_data_folder.md) e [fonti online](v0_5_fonti_online.md).
