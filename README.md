# EPAH Diagnosis · Sinergie in Canavese

<img src="src/epah_diagnosis/assets/epah_technical_assistance.png" alt="EU Energy Poverty Advisory Hub · Technical Assistance" width="260">

Assistenza tecnica EPAH **26-IT-Unione-TA26**: capofila CERS FERVORES, partner Enercade e Unione Montana Valli Orco e Soana, con le Unioni Montane Alto Canavese, Gran Paradiso, Val Gallenca, Valle Sacra e il Comune di Cuorgnè ([enti del progetto e approvazione](docs/v0_6_enti_progetto.md)). I loghi non sono coperti dalla licenza MIT: vedi [la nota](src/epah_diagnosis/assets/NOTICE.md).

![versione](https://img.shields.io/badge/software-v0.6.1-17324d) ![perimetro](https://img.shields.io/badge/perimetro-27%20Comuni-0b6e8a) ![stato](https://img.shields.io/badge/output-bozza%20tecnica%2C%20non%20validata-a66a2c)

Strumento offline per la **diagnosi territoriale della vulnerabilità alla povertà energetica** nei 27 Comuni della Green Community Sinergie in Canavese, nell'ambito dell'assistenza tecnica EPAH. Con pochi comandi produce:

- 🗺️ un **atlante** HTML con mappe e grafici per indicatore;
- 🏘️ una **dashboard per Comune**, con tutti gli indicatori di un Comune in una pagina;
- 📄 **schede comunali** PDF e CSV con fonti, anni e hash.

> [!IMPORTANT]
> Gli indicatori descrivono il territorio, **non misurano la povertà energetica delle famiglie**. Niente graduatorie, punteggi compositi o autorizzazioni a pubblicare: ogni prodotto è marcato `technical_draft_do_not_publish`.

---

## 🚀 Iniziare

Servono Python **3.11+** e [uv](https://docs.astral.sh/uv/). Dalla cartella del repository:

```powershell
uv sync --python 3.11 --locked
```

**Solo per vedere com'è fatto**, senza dati reali:

```powershell
uv run --locked epah examples synthetic --out-dir work/prova-01
```

Aprire `work/prova-01/hub/index.html` e `work/prova-01/comuni/index.html`. Comuni e valori sono fittizi.

## 🧭 Con i dati reali, in cinque passi

Tutto resta sul tuo computer, in `work/` (esclusa da Git).

```powershell
# 1. Una volta sola: crea work/dati-reali/ con una sottocartella per fonte
uv run --locked epah dati init

# 2. Copia il CONTENUTO del bundle pilota (non la cartella)
Copy-Item "C:\percorso\v0.1.0-pilot\*" work\dati-reali\pilota\ -Recurse

# 3. Controlla cosa c'è e cosa manca
uv run --locked epah dati inventario

# 4. Costruisci atlante, schede e controlli (nuova cartella in work/runs/)
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete

# 5. Apri la vista per Comune dell'ultima run riuscita
uv run --locked epah dashboard comuni
```

**Tutto in un comando** (dopo la prima configurazione): `uv run --locked epah aggiorna` esegue inventario, run, Dashboard per Comune e prepara `site/`; con `--con-fonti` scarica prima le fonti online (ISTAT famiglie, gas, fermate, fermate entro 1 km, frequenza bus; il clima solo se si aggiunge `--maschera FILE`, come anteprima). Si ferma al primo passo bloccante e dice quale.

Ogni run va in una cartella nuova con la data e le precedenti restano. `epah runs elenco` le mostra tutte.

Per raccogliere in locale i dati di un questionario alle famiglie (modulo, controllo, conteggi con soppressione delle celle piccole): `uv run --locked epah questionario modulo --prova` ([guida](docs/v0_5_questionario.md)). Strumento del questionario: **KoboToolbox**, server UE, decisione del 22 dicembre 2026 al posto di EUSurvey, che dal 30 giugno 2026 non permette più agli utenti esterni alle istituzioni UE di creare indagini. `modulo` scrive il file da importare, `epah questionario controlla` ne legge l'export CSV.

Per mettere online le dashboard (bozza tecnica) su GitHub Pages: `uv run --locked epah sito prepara`, poi commit e push della cartella `site/` ([istruzioni](docs/v0_5_github_pages.md)).

## 📊 Da dove arrivano gli indicatori dell'atlante

| Indicatori | Come ottenerli | Cartella in `work/dati-reali/` |
| --- | --- | --- |
| 9 indicatori della base pilota (anziani, reddito, edifici, gradi-giorno, altitudine, SNAI, accessibilità) | Bundle pilota v0.1 | `pilota/` |
| **H05**, APE residenziali in classe F/G (27/27 dalle fotografie scaricate dal 30/12/2026) | `epah fonti ape-fg --installa` | `h05/` |
| **Abitazioni non occupate da residenti** | `epah fonti abitazioni --installa` | `abitazioni/` |
| **H47**, residenti 0–11 anni | `epah fonti residenti-0-11 --installa` ([dettagli](docs/v0_6_revisione_posas_2026.md)) | `h47/` |
| **H50**, istruzione; **H46**, disoccupazione | Pacchetti di anteprima ISTAT ([H50](docs/v0_3_h50_education_candidate.md), [H46](docs/v0_3_h46_official_normalization_and_independent_audit.md)) | `h50/`, `h46/` |
| **H03/H04**, gradi-giorno climatici | `epah fonti clima --maschera FILE --installa` ([guida](docs/v0_5_fonti_online.md), [metodo](docs/v0_3_h03_nwioi_netcdf_extraction.md)) | `h03/`, `h04/` |

Dopo questi 16 del nucleo, l'atlante accoda gli indicatori da fonti aperte di [`config/atlas_indicators.json`](config/atlas_indicators.json) approvati per l'atlante, con anteprima coerente in `work/fonti/` ([dettagli](docs/v0_5_atlante_integrativi.md)). Gli indicatori mancanti restano visibili come "non acquisiti": un dato assente non vale mai zero.

## 🔎 Anteprime da fonti online

Fonti pubbliche che non richiedono accordi. Compaiono nella dashboard per Comune in una sezione separata, **fuori dall'atlante** finché non sono approvati per l'atlante.

| Comando | Cosa aggiunge |
| --- | --- |
| `epah fonti istat-famiglie` | Famiglie di una persona e di 5 o più componenti (ISTAT) |
| `epah fonti gas` | Rete gas presente o "Comune non in gas"; consumo domestico per famiglia (Regione Piemonte) |
| `epah fonti fermate` | Fermate autobus per Comune (registro regionale TPL) |
| `epah fonti localita` | Residenti fuori dai centri abitati, in nuclei e case sparse (ISTAT, censimento 2021): contesto, nell'atlante dal 22/12/2026 |
| `epah fonti frequenza-bus` | **H28**, corse di autobus all'ora in un giorno feriale 06:00-20:00 per Comune (GTFS regionale): descrittiva, nell'atlante dal 14/12/2026; senza partenze nel feed = dato mancante |
| `epah fonti redditi-mef` | Reddito complessivo medio per contribuente e quota del reddito da pensioni per Comune (MEF IRPEF, anno d'imposta 2024); `--file` per uno ZIP già scaricato |
| `epah fonti pm10-legna` | PM10 da riscaldamento a legna, kg per famiglia (inventario regionale IREA, 2019): stima, non misura |
| `epah fonti cers-fervores` | Comuni soci fondatori della comunità energetica CERS Fervores (fervores.it): descrittiva, fuori dall'atlante |
| `epah fonti auto-euro4` | Quota di auto sotto la classe Euro 4 (ISTAT su dati ACI, 2023); `--file` per un file già scaricato |
| `epah fonti monogenitori` | Quota di famiglie con un solo genitore (ISTAT, Censimento 2021); `--file` per un file già scaricato |
| `epah fonti case-singole` | Quota di abitazioni occupate in edifici con un solo alloggio (ISTAT, Censimento 2021): stima; `--file` per un file già scaricato |
| `epah fonti occupati` | Tasso di occupazione tra 20 e 64 anni (ISTAT, Censimento permanente, 2023): solo il tasso; `--file` per un file già scaricato |
| `epah fonti stress-termico --file FILE` | Giorni di stress da caldo e da freddo all'aperto (UTCI, Copernicus ERA5-HEAT, 2025): celle larghe, pochi valori diversi fra i Comuni; il file va scaricato prima |
| `epah fonti pendolari` | Quota di chi lavora fuori Comune fra i residenti che si spostano ogni giorno per lavoro (ISTAT, Censimento permanente, 2019); `--file` per un file già scaricato |
| `epah fonti ape-impianti` | Quota di certificati energetici residenziali senza impianto di riscaldamento e con solare (Regione Piemonte): certificati, non tutte le case; `--file` per rifare i conti su dati già scaricati |
| `epah fonti reddito-lavoro` | Reddito medio da lavoro dipendente per Comune (MEF IRPEF, anno d'imposta 2024); `--file` per uno ZIP già scaricato |
| `epah fonti famiglie-straniere` | Quota di famiglie composte solo da stranieri (ISTAT, Censimento permanente, 2023): contesto; `--file` per un file già scaricato |
| `epah fonti fibra` | Copertura della fibra FTTH (ISTAT su dati AGCOM, 2024): aree raggiunte, non famiglie; contesto; `--file` per un file già scaricato |
| `epah fonti affitto` | **V05-19**, quota di famiglie in affitto 2021 dal pacchetto fonti revisionato (`work/source-review`), solo se la decisione del 24/11/2026 corrisponde ancora ai dati |

Dettagli e cautele per ogni fonte: [fonti online](docs/v0_5_fonti_online.md).

Le nuove fonti si approvano, respingono o sospendono con `epah decisioni elenco` / `mostra` / `approva` (decisione tecnica, la bozza resta bozza): [decisioni sugli indicatori](docs/v0_5_decisioni_indicatori.md). Quelli approvati per l'atlante entrano [nell'atlante](docs/v0_5_atlante_integrativi.md) con gli altri indicatori (mappe, schede, Dashboard per Comune).

## 🧩 Segnali per scegliere i Comuni del questionario

La pagina `atlas/segnali.html` usa insieme tutti gli indicatori dell'atlante, compresi quelli da fonti aperte approvati. Il verso di ogni indicatore (da che parte sta il lato meno favorevole) viene dal catalogo e, per gli altri, dal registro [`docs/v0_5_versi_segnali.json`](docs/v0_5_versi_segnali.json); un Comune ha un segnale quando il suo valore è nel quarto meno favorevole. I segnali **non si sommano e non formano una graduatoria**: la scelta dei Comuni spetta all'Unione Montana. Siamo in attesa delle autorizzazioni di CERS FERVORES, delle altre Unioni Montane e di Enercade, che saranno date tramite [procedimenti ufficiali](docs/v0_6_enti_progetto.md); l'attesa non blocca lo sviluppo. Dettagli: [metodo dei segnali](docs/v0_5_segnali_questionario.md).

## 🛟 Se qualcosa si blocca

| Messaggio | Cosa fare |
| --- | --- |
| `!!` in `epah dati inventario` | La riga sotto spiega il problema, per esempio il bundle copiato in una sottocartella |
| `BLOCKED: Stage atlas failed` | Leggere `work/runs/<ultima run>/logs/atlas.log` |
| Tante run fallite | `epah runs pulisci` le sposta in `work/runs/_da_cancellare/`, da svuotare a mano |
| Non ricordi un comando | `uv run --locked epah --help`: i comandi quotidiani sono in cima |

## 📚 Per approfondire

- **Guida per Windows (esperto EPAH ed Enercade):** [passo per passo in PowerShell](docs/guida_operativa_esperto_enercade.md)
- **Per il gruppo di lavoro:** [nota delle decisioni aperte](docs/nota_decisioni_gruppo_di_lavoro.md)
- **Enti del progetto:** [ruoli, catena decisionale e approvazione della piattaforma](docs/v0_6_enti_progetto.md)
- **Guide d'uso:** [cartella dati](docs/v0_5_local_data_folder.md) · [dashboard per Comune](docs/v0_4_municipal_dashboard.md) · [fonti online](docs/v0_5_fonti_online.md) · [indice completo](docs/index.md)
- **Scrivere un report:** [valori da citare e controllo dei numeri](docs/v0_6_valori_citabili.md) · [controllo dei testi](docs/v0_6_controllo_testi.md)
- **Metodo:** [metodologia v0.5](docs/v0_5_methodology.md) · [decisioni scientifiche aperte](docs/v0_4_scientific_decisions.md) · [governance](docs/governance.md)
- **Storico:** [versioni v0.2–v0.5](docs/v0_5_storico_versioni.md) · [note di release v0.6.1](docs/releases/v0.6.1.md) · [workflow CI](docs/ci_workflows.md)

<details>
<summary><strong>🗂️ Com'è organizzato il repository</strong></summary>

| Cartella | Contenuto |
| --- | --- |
| [`src/epah_diagnosis/`](src/epah_diagnosis) | Libreria e comando `epah` |
| [`scripts/`](scripts/README.md) | Script per fonte e versione |
| [`docs/`](docs/index.md) | Guide, metodologia, indicatori, release |
| `config/` | Catalogo dei 9 indicatori canonici e configurazioni delle release |
| `data/` | Registro dei 27 Comuni e serie canoniche validate |
| `tests/` | Test su dati sintetici, nessun dato territoriale reale |
| `.github/workflows/` | Controlli automatici ([mappa](docs/ci_workflows.md)) |

`work/`, `outputs/`, `data/downloads/` e `artifacts/` sono locali e non vanno su GitHub.

</details>

<details>
<summary><strong>🤝 Contribuire</strong></summary>

```powershell
uv sync --python 3.11 --locked --group dev
uv run --locked pytest -q
uv run --locked python scripts/check_documentation.py
```

Regole in [CONTRIBUTING.md](CONTRIBUTING.md) e, per gli agenti automatici, in `AGENTS.md`: PR piccole e in bozza, nessuna modifica a `data/`, `config/` o alle release senza decisione umana. I test verificano il software; **non sostituiscono** la revisione delle fonti né l'approvazione degli enti del progetto o di EPAH ([protezione dei dati](docs/data_change_protection.md)).

</details>

Mappe in CRS84/WGS84, rendering in EPSG:32632. Non eseguire pulizie distruttive di `data/` o `outputs/`. [Licenza](LICENSE).
