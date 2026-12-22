# Cartella fissa dei dati reali e inventario delle fonti

Destinatari: l'esperto EPAH ed Enercade, che preparano gli output con dati
reali sul proprio computer. Supporta il Task 1 del workplan (inventario di
fonti e lacune) e sostituisce l'elenco dei percorsi a ogni esecuzione.

## 1. Creare la cartella una volta

```powershell
uv run --locked epah dati init
```

Crea `work/dati-reali/` (esclusa da Git) con queste sottocartelle e un
`LEGGIMI.txt`. Con `--dir` si può usare una cartella esterna al repository;
dentro il repository è ammessa solo sotto `work/`.

| Sottocartella | Contenuto | Obbligatoria |
| --- | --- | --- |
| `pilota/` | Bundle pilota v0.1 verificato | Sì |
| `h47/` | Un solo ZIP di revisione H47 | No |
| `h50/`, `h46/` | Anteprime H50 e H46 | No |
| `h03/`, `h04/` | Anteprime HDD/CDD, sempre insieme | No |
| `h05/`, `abitazioni/` | Anteprime APE F/G e abitazioni non occupate | No |
| `riservato/` | Questionari, contatti, materiale personale | Mai usata |

Il comando non sovrascrive file esistenti e si può ripetere.

I file del bundle vanno **direttamente** in `pilota/` (devono esserci
`release_manifest.json`, `municipality_profile.csv` e
`municipality_profile.geojson`). In PowerShell copiare il contenuto, non la
cartella: `Copy-Item "...\v0.1.0-pilot\*" work\dati-reali\pilota\ -Recurse`.
Se si copia la cartella intera, l'inventario la segnala e indica come correggere.

## 2. Controllare cosa c'è (inventario)

```powershell
uv run --locked epah dati inventario
uv run --locked epah dati inventario --json
```

Per ogni sottocartella mostra presente, vuota o non valida, numero di file,
dimensione e SHA-256; segnala le lacune e gli elementi non riconosciuti.
Non modifica nulla. `riservato/` viene solo contata: nomi e contenuti non
compaiono mai nell'inventario né nella catena degli output. La presenza dei
file **non** ne verifica il contenuto: builder e audit restano il controllo.

## 3. Costruire gli output con un solo comando

```powershell
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete
```

Senza `--out-dir` la run va in una cartella nuova `work/runs/AAAAMMGG-HHMMSS`;
le run precedenti restano. `--data-dir` non si combina con le opzioni dei
singoli input né con `--inputs-file`; la destinazione non può stare dentro
la cartella dati. In `run.json` la sezione `input_configuration` registra la
cartella e l'impronta dell'inventario, così si sa con quali file è stata fatta
la run. `--allow-incomplete` serve finché mancano dei candidati.

Dopo la run: `uv run --locked epah dashboard comuni` crea `comuni.html` nell'ultima
run riuscita di `work/runs/` (oppure indicare `--run-dir work/runs/AAAAMMGG-HHMMSS`).
Vedi [dashboard per Comune](v0_4_municipal_dashboard.md) e la
[guida sviluppatore](v0_4_developer_guide.md).

## 4. Tenere in ordine le run

```powershell
uv run --locked epah runs elenco
uv run --locked epah runs pulisci --prova
uv run --locked epah runs pulisci
```

`elenco` mostra per ogni run stato, dimensione, indicatori presenti, se c'è
`comuni.html` e, per quelle fallite, il passo in cui si sono fermate; segna
l'ultima riuscita (conta la data in cui è stata lanciata, non il nome della cartella; le run con
dati di prova sono escluse). Lo stato è una parola sola: «completa», «da completare» (con
accanto quanti indicatori sono in attesa di dati), «fallita», «in corso o
interrotta», «illeggibile»; se manca `comuni.html` la riga indica il comando
per crearlo. `pulisci` sposta **solo** le run fallite in
`work/runs/_da_cancellare/` (`--prova` mostra cosa farebbe). Le run riuscite,
in corso o senza `run.json` leggibile non vengono toccate e nessun file viene
cancellato: la cartella si svuota a mano.
