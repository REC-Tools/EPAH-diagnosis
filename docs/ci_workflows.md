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

Lo smoke dei comandi quotidiani si può lanciare anche in locale, quante volte si vuole:
`uv run --locked python scripts/smoke_daily_commands.py`. Lavora su una copia temporanea dei file
del repository, senza `work/`: i dati reali non vengono letti, scritti o cancellati.

Il guard dei dati legge il commit di testa della PR e non il riferimento di
merge: GitHub cancella quest'ultimo al merge, e un controllo partito pochi
secondi prima (ad esempio segnando la PR "pronta" e unendola subito) falliva
senza motivo. Esecuzioni ripetute sulla stessa PR sostituiscono le precedenti.

## Pianificati (avvisi e proposte, mai modifiche dirette a `main`)

| Workflow | Quando | Esito atteso |
| --- | --- | --- |
| `source-monitor.yml` | Ogni lunedì e a mano | Se una fonte esterna registrata cambia (per la popolazione ISTAT anche se cambia il contenuto del file), commenta o apre la issue "[Source monitor] External data source needs attention" e il run risulta **fallito di proposito** come avviso |
| `daily-review.yml` | Dal lunedì al sabato alle 06:30 UTC e a mano | Un revisore automatico (modello di IA) legge il codice: revisione leggera delle ultime 24 ore nei giorni feriali, revisione lunga con i test il sabato. Può aprire una issue con etichetta `daily-review`; non modifica file e non apre PR |
| `update-mef-income.yml` | 30 aprile e a mano | Propone una PR in bozza con i redditi MEF aggiornati |
| `update-population-65plus.yml` | 15 aprile e a mano | Propone una PR in bozza con la popolazione 65+ aggiornata |

## Manuali e storici

| Workflow | Uso |
| --- | --- |
| `pages.yml` | Pubblica `site/` su GitHub Pages dopo un push su `main` che tocca `site/` ([istruzioni](v0_5_github_pages.md)) |

I workflow di release v0.2.0–v0.5.0 (`v02-stable-software.yml` …
`v05-stable-software.yml`, `v02-technical-prerelease.yml`), i gate
`scripts/check_v0_*_release.py` e i relativi test sono stati rimossi a dicembre
2026: le release erano già pubblicate e restano su GitHub e nella storia git.
Anche `v0_3_posas_2026_source_qa.yml` è stato rimosso (28 dicembre 2026): lo ZIP di H47 si
crea sul PC con `epah fonti residenti-0-11` ([revisione dei dati](v0_6_revisione_posas_2026.md)).
Per la prossima versione si userà un workflow di release generico con la
versione come parametro.

## Sicurezza dei workflow

- Ogni Action è fissata a un **commit** (40 caratteri), con la versione nel commento:
  un'etichetta come `@v4` può essere spostata su altro codice. Un test rifiuta le
  Actions non fissate (`tests/test_workflow_security_v0_6.py`).
- `.github/dependabot.yml` propone gli aggiornamenti una volta al mese, in una sola PR.
- `daily-review.yml` non stampa l'output completo del revisore: i log sono pubblici.
  Se il run fallisce, controllare prima credito e limiti della chiave nella Console
  Anthropic.

## Avvisi noti

- I run mostrano "Node.js 20 is deprecated" per `actions/checkout` v4,
  `actions/setup-python` v5 e `actions/upload-artifact` v4: oggi funzionano;
  l'aggiornamento delle versioni va fatto e verificato in una PR dedicata.
- Nelle impostazioni Actions può comparire `bootstrap-pr-lock.yml`, un
  workflow il cui file non esiste più: non gira e si può disattivare
  dall'interfaccia di GitHub.

Il workflow `v04-agent-cycle.yml` (Codex) è stato rimosso a dicembre 2026; le review automatiche di Codex sulle PR si disattivano dalle impostazioni dell'app GitHub, non dal repository.
