# Mappa dei workflow GitHub Actions

Destinatari: manutentori ed esperto, per capire quali controlli girano da soli,
quali si lanciano a mano e quali sono storici. Nessun workflow pubblica dati
territoriali; le release sono **solo software**.

## Automatici (a ogni PR o push su `main`)

| Workflow | Quando | Cosa controlla |
| --- | --- | --- |
| `ci.yml` | PR e push su `main` | Installazione bloccata, test, link della documentazione, igiene del repository, registro metodologico, matrice, codici ISTAT, CLI |
| `protected-data-guard.yml` | Eventi della PR | Che le modifiche a `data/` e `config/` protetti abbiano dichiarazione ed evidenze; usa la versione del controllo presente sul ramo base |
| `windows-reviewed-csv.yml` | PR e push su `main` | Che gli hash dei CSV originali non cambino con un checkout su Windows |
| `windows-daily-commands.yml` | PR e push su `main` che toccano il codice | Che i comandi quotidiani funzionino su Windows: `dati`, `aggiorna`, `examples`, `runs`, `dashboard comuni` e `sito prepara` ripetuti due volte, sui dati sintetici (`scripts/smoke_daily_commands.py`) |
| `v0_3_posas_2026_source_qa.yml` | PR che toccano i file della fonte POSAS/H47 | Riproduzione e audit della fonte H47 |

Il guard dei dati legge il commit di testa della PR e non il riferimento di
merge: GitHub cancella quest'ultimo al merge, e un controllo partito pochi
secondi prima (ad esempio segnando la PR "pronta" e unendola subito) falliva
senza motivo. Esecuzioni ripetute sulla stessa PR sostituiscono le precedenti.

## Pianificati (avvisi e proposte, mai modifiche dirette a `main`)

| Workflow | Quando | Esito atteso |
| --- | --- | --- |
| `source-monitor.yml` | Ogni lunedì e a mano | Se una fonte esterna registrata cambia, commenta o apre la issue "[Source monitor] External data source needs attention" e il run risulta **fallito di proposito** come avviso |
| `update-mef-income.yml` | 30 aprile e a mano | Propone una PR in bozza con i redditi MEF aggiornati |
| `update-population-65plus.yml` | 15 aprile e a mano | Propone una PR in bozza con la popolazione 65+ aggiornata |

## Manuali e storici

| Workflow | Uso |
| --- | --- |
| `v02-stable-software.yml` … `v05-stable-software.yml` | Pubblicano o **riverificano** la release software della propria versione (v0.2.0–v0.5.0, già pubblicate). Se la release esiste, verificano soltanto. Restano nel repository perché gli script `scripts/check_v0_*_release.py` e i test delle release li leggono come parte dell'attestazione |
| `v02-technical-prerelease.yml` | Pre-release v0.2.0-rc1; parte solo se cambia il proprio manifest. Storico |
| `pages.yml` | Pubblica `site/` su GitHub Pages dopo un push su `main` che tocca `site/` ([istruzioni](v0_5_github_pages.md)) |

Per una nuova versione conviene un workflow di release generico con la
versione come parametro, invece di copiare l'ultimo file: va deciso insieme a
`scripts/check_v0_*_release.py` e ai test delle release.

## Avvisi noti

- I run mostrano "Node.js 20 is deprecated" per `actions/checkout@v4`,
  `actions/setup-python@v5` e `actions/upload-artifact@v4`: oggi funzionano;
  l'aggiornamento delle versioni va fatto e verificato in una PR dedicata.
- Nelle impostazioni Actions può comparire `bootstrap-pr-lock.yml`, un
  workflow il cui file non esiste più: non gira e si può disattivare
  dall'interfaccia di GitHub.

Il workflow `v04-agent-cycle.yml` (Codex) è stato rimosso a dicembre 2026; le review automatiche di Codex sulle PR si disattivano dalle impostazioni dell'app GitHub, non dal repository.
