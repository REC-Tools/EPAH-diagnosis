# EPAH Diagnosis — Sinergie in Canavese

**Versione software stabile: v0.5.0** · **Perimetro: 27 Comuni** · **Output territoriali: revisione tecnica, non pubblicazione istituzionale**

Toolkit Python offline per una **diagnosi territoriale descrittiva della vulnerabilità alla povertà energetica** nei 27 Comuni della Green Community, nell'ambito dell'assistenza tecnica EPAH. Produce un atlante HTML, schede comunali PDF, CSV con provenienza e una dashboard per singolo Comune.

> **Limite essenziale:** gli indicatori sono proxy territoriali e non misurano direttamente la povertà energetica delle famiglie. Il software non produce graduatorie di rischio, indici compositi o autorizzazioni alla pubblicazione. Tutti gli output sono `technical_draft_do_not_publish`.

## Inizia qui

Prerequisiti: Python **3.11+** e [uv](https://docs.astral.sh/uv/). Dalla cartella del repository:

```powershell
uv sync --python 3.11 --locked
```

### Provare senza dati reali

```powershell
uv run --locked epah examples synthetic --out-dir work/prova-01
```

Aprire `work/prova-01/hub/index.html` (atlante e schede) e `work/prova-01/comuni/index.html` (vista per Comune). Comuni e valori sono fittizi. [Dettagli](docs/v0_4_synthetic_example.md).

### Lavorare con i dati reali (sul proprio computer)

| Passo | Comando | Cosa fa |
| --- | --- | --- |
| 1. Una volta | `uv run --locked epah dati init` | Crea `work/dati-reali/` con una sottocartella per fonte. Git la esclude: i dati non vanno su GitHub |
| 2. Copiare i dati | `Copy-Item "...\v0.1.0-pilot\*" work\dati-reali\pilota\ -Recurse` | Il **contenuto** del bundle pilota, non la cartella; le altre fonti nelle rispettive sottocartelle |
| 3. Controllare | `uv run --locked epah dati inventario` | Fonti presenti, lacune e problemi; non modifica nulla |
| 4. Costruire | `uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete` | Nuova cartella `work/runs/AAAAMMGG-HHMMSS` con atlante, schede, CSV e controlli |
| 5. Vista per Comune | `uv run --locked epah dashboard comuni` | `comuni.html` nell'ultima run riuscita |

Guide: [cartella dati e inventario](docs/v0_5_local_data_folder.md) · [dashboard per Comune](docs/v0_4_municipal_dashboard.md) · [guida sviluppatore](docs/v0_4_developer_guide.md).

### Cosa si trova in una run

| File | Uso |
| --- | --- |
| `hub/index.html` | Punto di ingresso: atlante, schede A4, sintesi PDF |
| `comuni.html` | Tutti gli indicatori di un Comune, con assenze esplicite |
| `run.json` | Stato (`technical_review_incomplete`/`_ready` = riuscita, `failed` = fermata), indicatori presenti e mancanti, hash |
| `logs/` · `qa/` | Log di ogni passo e controlli indipendenti |

### Se qualcosa si blocca

- `!!` nell'inventario: la riga sotto spiega cosa correggere (ad esempio bundle copiato in una sottocartella).
- `BLOCKED: Stage atlas failed`: leggere `work/runs/<ultima run>/logs/atlas.log`.
- Ogni run usa una cartella nuova. `uv run --locked epah runs elenco` mostra lo stato di tutte; `epah runs pulisci` sposta quelle fallite in `work/runs/_da_cancellare/` (niente viene cancellato: svuotarla a mano).

## Come è organizzato il repository

| Cartella | Contenuto | Da guardare per primo |
| --- | --- | --- |
| [`docs/`](docs/index.md) | Guide, metodologia, indicatori, release e storico | [Indice della documentazione](docs/index.md) |
| [`scripts/`](scripts/README.md) | Comandi Python, raggruppati per versione e funzione | [Guida agli script](scripts/README.md) |
| `src/epah_diagnosis/` | Libreria e CLI `epah` | `workflow_cli.py` |
| `config/` | Catalogo canonico dei 9 indicatori, fonti, configurazioni release | `indicators.json` |
| `data/` | Registro dei 27 Comuni, serie canoniche validate, riferimenti e inventario EPAH v0.3 | `municipalities.csv`, `reference/epah_v0_3_*.csv` |
| `tests/` | Test automatici su dati sintetici (nessun dato territoriale reale) | — |
| `.github/workflows/` | CI, controlli dei dati protetti, pubblicazione manuale delle release | `ci.yml` |

`outputs/`, `data/downloads/`, `artifacts/` e `work/` sono **locali** e ignorati da Git.

## Stato dei dati

- **Base canonica:** 9 indicatori/descrittori per 27 Comuni (bundle pilota v0.1), accettati dall'esperto come release pilota tecnica, non come diagnosi istituzionale.
- **Candidati EPAH:** H47, H50, H46, H03, H04, H05 e abitazioni non occupate hanno pipeline e, in parte, anteprime locali; nessuno entra nel catalogo canonico senza decisione esplicita. [Chiusura v0.4](docs/v0_4_technical_closeout.md) · [consegna v0.5 selezionata](docs/v0_4_v05_closeout_20261126.md) · [metodologia v0.5](docs/v0_5_methodology.md).
- **Storico:** comandi e prodotti v0.2–v0.4 restano disponibili: [storico delle versioni](docs/v0_5_storico_versioni.md) · [note di release v0.5.0](docs/releases/v0.5.0.md).

## Contribuire e verificare

```powershell
uv sync --python 3.11 --locked --group dev
uv run --locked pytest -q
uv run --locked python scripts/check_documentation.py
```

Regole in [CONTRIBUTING.md](CONTRIBUTING.md) e, per agenti automatici, in `AGENTS.md`: PR piccole e in bozza, nessuna modifica a `data/`, `config/` e release senza decisione umana. La suite verifica il software e le fixture; **non sostituisce** la revisione delle fonti territoriali né l'approvazione dell'Unione Montana o di EPAH. [Governance](docs/governance.md) · [protezione delle modifiche ai dati](docs/data_change_protection.md).

Le mappe GeoJSON usano CRS84/WGS84 e il rendering cartografico EPSG:32632. Non eseguire pulizie distruttive di `data/` o `outputs/`. [Licenza](LICENSE).
