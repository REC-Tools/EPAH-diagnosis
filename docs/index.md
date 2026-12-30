# Indice della documentazione — EPAH Diagnosis

**Stato corrente: v0.7.0 software stabile (solo sorgenti).** Le analisi dei 27 Comuni sono output tecnici soggetti a revisione; i candidati v0.3 hanno pipeline stabili ma non sono canonici né approvati. Ogni documento della cartella compare **una sola volta** in questo indice, nella sezione che ne descrive l'uso.

## 1. Leggere prima

Consegna tecnica v0.5 del 26 novembre: [indicatori selezionati, rinvii e accesso SIPEE](v0_4_v05_closeout_20261126.md).

Fonti climatiche e abitative insieme: [portale offline dei 27 Comuni e confronto fra versioni](v0_5_source_review_hub.md).

Revisione affitto: [nota breve delle scelte del tecnico](v0_5_review_notes.md).

Affitto: [acquisizione limitata per Comune e replay della fonte](v0_5_tenure_intake.md).

Enti del progetto: [capofila, partner, catena decisionale e approvazione della piattaforma](v0_6_enti_progetto.md).

Questionario alle famiglie: [segnali per scegliere i Comuni da cui partire](v0_5_segnali_questionario.md).

Report v0.6.1: [valori citabili e controllo dei numeri in un file Word](v0_6_valori_citabili.md).

Report v0.6.1: [frasi che sembrano graduatorie, punteggi, prevalenze o cause](v0_6_controllo_testi.md).

Report v0.6.1: [natura del dato e dettaglio territoriale di ogni indicatore](v0_6_natura_del_dato.md).

Avvertenze v0.6.1: [regola unica "pochi casi"](v0_6_pochi_casi.md).

Atlante v0.6: [aggiungere un indicatore e registro unico `config/atlas_indicators.json`](v0_6_aggiungere_indicatore.md).

Atlante v0.6: [secondo lettore delle schede con la Batch API](v0_6_revisore_schede.md).

Sicurezza v0.6: [controlli su dati personali, chiavi, sito e download](v0_6_sicurezza.md).

Fonti v0.6: [verifica manuale della fonte DPR 412/1993 (gradi giorno), non raggiungibile dalla CI](v0_6_verifica_fonte_dpr412.md).

Affitto e ISAC: [inventario degli originali ISTAT 2023 e limiti](v0_5_istat_section_review.md).

Richiesta dati ERP: [generare il pacchetto dei 27 Comuni](v0_5_erp_request_packet.md).

Fonti abitative comunali: [esiti ISTAT/ATC, audit e aggregati necessari](v0_5_housing_source_feasibility.md).

Nuove proposte abitative: [cinque contratti e percorso di verifica](v0_5_housing_candidates.md).

Clima UTCI 2025: [originale acquisito, audit e pacchetto HTML offline](v0_5_utci_2025_request.md).

Per le scelte 2025 e tutte le nuove risorse: [registro e piano v0.5](v0_5_2025_source_workplan.md).

| Area | Documento | Uso |
| --- | --- | --- |
| Architettura dello strumento | [Componenti, responsabilità e flusso](v0_4_architecture.md) | Da leggere per capire i confini fra fonti, snapshot, output, audit e decisioni |
| Prima prova senza originali | [Esempio sintetico v0.4](v0_4_synthetic_example.md) | Generare e verificare il portale con dati fittizi, usando i renderer di produzione |
| Vista per singolo Comune | [Dashboard per Comune](v0_4_municipal_dashboard.md) | Consultare tutti gli indicatori di un Comune, con assenze esplicite e senza graduatorie |
| Dati reali in una cartella fissa | [Cartella dati e inventario](v0_5_local_data_folder.md) | Mettere gli input una volta in `work/dati-reali/`, vedere fonti e lacune, lanciare gli output con `--data-dir` |
| Questionario alle famiglie | [Questionario: raccolta locale e aggregati](v0_5_questionario.md) | `epah questionario modulo`, `modello`, `controlla`, `aggrega`: dati riservati, conteggi descrittivi con soppressione delle celle piccole |
| Fonti pubbliche online | [Fonti online](v0_5_fonti_online.md) | `epah fonti istat-famiglie`: famiglie per numero di componenti, senza accordi sui dati |
| Percorsi delle versioni precedenti | [Storico delle versioni](v0_5_storico_versioni.md) | Comandi e prodotti v0.2–v0.4 spostati dal README |
| Controlli automatici GitHub | [Mappa dei workflow](ci_workflows.md) | Cosa gira da solo, cosa è manuale o storico, avvisi attesi |
| Chiusura v0.4 parziale | [Pacchetto reale, configurazione e revisione](v0_4_technical_closeout.md) | Riprodurre una run e consultarla mantenendo esplicite assenze e decisioni |
| Preparazione v0.5 | [Metodologia e proposte EPAH](v0_5_methodology.md) | Nove novità, cinque aggiornamenti e quattro priorità: contratti, fonti e decisioni, senza nuovi dati comunali |
| Primo lavoro v0.5 | [Workflow fonti e protocollo](v0_5_local_collection_workflow.md) | Generare la scheda climatica/abitativa, compilare una copia e preparare decisioni tracciabili |
| Fonte climatica v0.5 | [Fattibilità V05-02](v0_5_climate_source_feasibility.md) | Evidenze UTCI, limiti della copertura e decisioni prima dell’estrazione |
| Sviluppare ed eseguire v0.4 | [Guida sviluppatore e comando outputs](v0_4_developer_guide.md) | Pianificazione di sola lettura, catena completa o revisione parziale esplicita |
| Completare la v0.4 territoriale | [Piano operativo](v0_4_delivery_plan.md) · [Readiness riconciliata](v0_4_territorial_release_readiness.md) | Attività già svolte, dipendenze e criteri di uscita |
| Evidenze del recupero locale | [Esecuzione del 17 novembre](v0_4_source_recovery_progress.md) | Resoconto datato: 13 serie, limiti e controlli locali; non una release |
| Decisioni di fonte e metodo | [Dossier D1–D4](v0_4_scientific_decisions.md) | Quesiti su clima, APE e mapping abitazioni, con evidenze richieste |
| Versione e limiti | [Release v0.7.0](releases/v0.7.0.md) · [Release v0.6.1](releases/v0.6.1.md) · [Release v0.6.0](releases/v0.6.0.md) · [Release v0.5.0](releases/v0.5.0.md) · [Release v0.4.0](releases/v0.4.0.md) · [Release v0.3.0](releases/v0.3.0.md) · [Release v0.2.0](releases/v0.2.0.md) | Contratto del software stabile, stato dei candidati, non pubblicazione dei risultati |
| Ricerca v0.3 | [Registro scientifico EPAH](v0_3_scientific_scope.md) | 56 indicatori e 35 fonti; differenza tra esito diretto, proxy e descrittore |
| Mappe v0.3 | [Atlante esplorativo](v0_3_visual_atlas.md) | Generare mappe e grafici dei 9 indicatori pilota e dei candidati |
| Sviluppo v0.4 | [Revisione tecnica e roadmap](v0_4_review_and_roadmap.md) | Difetti riprodotti, correzioni, candidati prioritari e miglioramenti degli output; proposta, non release |
| Output integrati v0.4 (Step 2) | [Portale offline, sintesi PDF e CSV](v0_4_output_hub_step2.md) | Atlante navigabile come prodotto principale, rapporto tecnico e audit sullo stesso snapshot; solo anteprima |
| Prossimi passi | [Percorso in dieci passi](v0_4_ten_steps.md) | Armonizzazione EPAH, mappe, grafici, pulizia e assistente Codex persistente |
| Output v0.4 (Step 3) | [Schede comunali A4, 2 pagine](v0_4_municipal_sheets_step3.md) | 27 profili PDF, un volume da 54 pagine e indice nel portale offline; non pubblicabili |
| Output v0.4 (Step 4) | [Catalogo editoriale dei 16 indicatori](v0_4_editorial_catalog_step4.md) | Unica descrizione di ruoli, universi e limiti senza trasformazioni dei dati |
| Cartografia v0.4 (Step 5) | [Etichette selettive sulle mappe](v0_4_thematic_map_labels_step5.md) | Fino a cinque Comuni etichettati per geometria, con tutti i 27 consultabili in tabella |
| Grafici v0.4 (Step 6) | [Dot plot leggibili e conteggi SNAI](v0_4_distribution_charts_step6.md) | Nomi di tutti i Comuni per ISTAT, mediana descrittiva e grafici categoriali separati |
| Accessibilità v0.4 (Step 7) | [Ricerca, tastiera e mobile](v0_4_atlas_accessibility_step7.md) | Filtro robusto, menu dei 27 Comuni, ricerca da tastiera e tabella adattiva offline |
| Evidenze v0.4 (Step 8) | [Registro di provenienza e assenze](v0_4_evidence_ledger_step8.md) | Metadati comuni a atlante, CSV, rapporto e schede, senza approvazione scientifica |
| Esecuzione | [Guida operativa](operational_guide.md) | Installazione, prerequisiti, report e audit |
| Comandi | [CLI unificata](unified_cli.md) · [Riferimento script](script_reference.md) | Interfacce e funzioni correnti |
| Metodo | [Framework](framework.md) · [Catalogo indicatori](indicator_catalog.md) · [Pipeline logica](pipeline.md) | Definizioni, ruoli, limiti e interpretazioni |
| Dati | [Provenance](provenance.md) · [Contratto dei dati](data_contract.md) | Fonti, riproducibilità e QA |
| Governance | [Governance](governance.md) · [Protezione PR dati](data_change_protection.md) | Dichiarazioni obbligatorie e decisioni umane |

## 2. Indicatori candidati v0.3

Gli ID `H..` sono riferimenti interni all'inventario dell'EPAH Handbook, non codici ufficiali EPAH. Nessun candidato è nel catalogo canonico.

| ID | Candidato | Documenti | Stato dei dati |
| --- | --- | --- | --- |
| H47 | Residenti 0–11 anni | [Pipeline](v0_3_population_0_11_candidate.md) · [Audit di riproduzione ISTAT](v0_3_h47_source_reproduction_audit.md) · [Revisione dicembre 2026](v0_6_revisione_posas_2026.md) | Anteprima reale 27/27, riprodotta in modo indipendente |
| H50 | Adulti 25–64 senza licenza media | [Pipeline, normalizzazione e audit](v0_3_h50_education_candidate.md) | Anteprima reale 27/27, audit PASS |
| H46 | Disoccupazione 15+ | [Definizione e contratto](v0_3_h46_unemployment_candidate.md) · [Acquisizione, normalizzazione e audit](v0_3_h46_official_normalization_and_independent_audit.md) | Anteprima reale 27/27, audit PASS |
| H03 | HDD climatici annui 2025 | [Calcolo](v0_3_h03_annual_hdd_candidate.md) · [Estrazione NetCDF ARPA](v0_3_h03_nwioi_netcdf_extraction.md) | Solo pipeline |
| H04, H05, ADD-HOUSING-01 | CDD, APE residenziali F/G, abitazioni non occupate da residenti | [Nomenclatura armonizzata e contratti](v0_3_epah_harmonized_three_candidates.md) | Solo pipeline |

Collegamento con i nove indicatori esistenti: [crosswalk editoriale EPAH](v0_3_epah_editorial_crosswalk.md).

## 3. Prodotti v0.2 (rapporto, schede, dashboard)

| Prodotto | Documentazione |
| --- | --- |
| Rapporto PDF | [Rapporto territoriale](v0_2_territorial_report.md) · [Specifica del PDF](report_pdf_epah_v0_2_spec.md) |
| 27 schede PDF | [Schede comunali](v0_2_municipal_sheets.md) |
| Confronti descrittivi | [Analisi multidimensionale](v0_2_multidimensional_analysis.md) · [Serie coincidenti](v0_2_identical_indicators_review.md) |
| Mappe | [Scale delle mappe v0.2](v0_2_map_scales.md) · [Mappe diagnostiche](diagnostic_maps.md) |
| Dashboard HTML | [Dashboard offline](v0_2_offline_dashboard.md) |
| Pacchetto e verifiche | [Review package e audit](v0_2_review_package.md) |
| Riproducibilità | [Build riproducibile](reproducible_build.md) · [Checkout CSV su Windows](windows_csv_checkout.md) |

## 4. I nove indicatori canonici

| # | Indicatore | Documento |
| --- | --- | --- |
| 01 | Popolazione 65+ | [Scheda](indicator_01_population_65_plus.md) |
| 02 | Vulnerabilità reddituale | [Scheda](indicator_02_income_vulnerability.md) · [Protocollo di validazione](indicator_02_validation_protocol.md) |
| 03 | Patrimonio edilizio | [Scheda](indicator_03_building_stock.md) · [Procedura canonica](building_stock_finalization.md) · [Audit fonte CPA 2011](building_stock_source_audit.md) |
| 04 | Gradi-giorno normativi | [Scheda](indicator_04_heating_degree_days.md) |
| 05 | Altitudine media | [Scheda](indicator_05_mean_altitude.md) |
| 06 | Classificazione SNAI | [Scheda](indicator_06_snai_isolation.md) |
| 07 | Accessibilità DEA I/II | [Scheda](indicator_07_dea_accessibility.md) · [QA](dea_accessibility_qa.md) |
| 08 | Accessibilità scuola superiore | [Scheda](indicator_08_upper_secondary_accessibility.md) |
| 09 | Accessibilità ferroviaria | [Scheda](indicator_09_rail_accessibility.md) |

Criteri e controlli comuni: [completamento e validazione](indicator_completion_criteria.md), [coerenza del framework](framework_consistency_checks.md), [aggiornamenti sicuri della matrice](matrix_safe_updates.md), [confini comunali](geography.md), [acquisizione originali di accessibilità](accessibility_original_source_intake.md).

## 5. Pilota v0.1 e pipeline canonica

- [Procedura del pilota](v0_1_owner_accepted_release.md), [perimetro dei 27 Comuni](release_v0_1_scope_27.md), [gate canonico](release_v0_1.md), [approvazioni umane](human_approval_workflow_v0_1.md).
- Controlli: [preflight degli input](pilot_input_preflight.md), [rotte campione](v0_1_pilot_route_samples.md), [pipeline tecnica automatizzata](automated_technical_pipeline.md).
- Completezza: [report](completeness_report.md), [esportazione CSV/Excel](completeness_export.md).

Documentazione necessaria per ricostruire gli input della v0.2, ma non percorso principale di lettura.

## 6. Prototipi e intake (non fanno parte della release)

Esperimenti di indicatori e fonti, conservati per riproducibilità e sviluppo futuro:

- Indicatori 10–15: [APE F/G tutte le destinazioni](indicator_10_ape_fg_all_uses.md), [carenza impianti di riscaldamento](indicator_10_heating_facilities_gap.md), [prestazione APE SIPEE](indicator_11_sipee_ape_performance.md), [gradi-giorno di raffrescamento](indicator_12_cooling_degree_days.md), [giorni di stress termico](indicator_13_heat_stress_days.md), [mix dei combustibili](indicator_14_heating_fuel_mix.md), [accessibilità economica dell'energia](indicator_15_local_energy_affordability.md).
- SIPEE: [specifica di estrazione SIPEE](sipee_extraction_specification.md).
- CIT Piemonte (**in quarantena**): [schemi CSV osservati](v0_2_cit_actual_wide_source_schemas.md), [dossier Pont Canavese](cit_source_review_packet.md).

## 7. Storia, revisioni datate e manutenzione

Documenti datati che descrivono lo stato **di quel giorno**: non usarli come istruzioni attuali.

- Revisioni delle fonti: [CPA 2011, 29 ottobre](building_2011_source_review_20261029.md), [bozze di accessibilità, 30 ottobre](accessibility_candidate_review_20261030.md), [DEA Piemonte vs Ministero 2025, 30 ottobre](dea_2025_ministry_reconciliation_20261030.md), [recupero delle 81 osservazioni prioritarie](priority_81_evidence_recovery.md), [audit delle tre fonti prioritarie](priority_source_audit.md).
- Manutenzione: [audit di script e artefatti](repository_hygiene.md), [inventario dei file locali](local_artifact_inventory.md).
- [Archivio tecnico](archive/README.md) (audit di pipeline, migrazioni, note di promozione; nella sottocartella `archive/v0_1-v0_3/` le note superate delle versioni v0.1–v0.3: anteprima APE v0.2, primi passi CIT e roadmap v0.2) e [review firmate](reviews/v0_1_owner_acceptance_20261030.md). Gli audit del 26–29 ottobre riportano stati **precedenti** al catalogo 9/243. Non cancellare le evidenze o gli originali.
