# Gruppi termici CIT per Comune: combustibile ed età

Destinatari: esperto EPAH ed Enercade. Il comando `epah fonti impianti-termici`
scarica (o legge) i due CSV aggregati del Catasto Impianti Termici (CIT) della
Regione Piemonte e scrive un'anteprima per i 27 Comuni in
`work/fonti/impianti-termici-<data>/`. Stato sempre `technical_draft_do_not_publish`.

```powershell
uv run --locked epah fonti impianti-termici --data-riferimento AAAA-MM-GG
uv run --locked epah fonti impianti-termici --file-combustibili CIT_combustibili.csv --file-installazione CIT_data_installazione.csv --data-riferimento AAAA-MM-GG
```

## Fonte

- [Gruppi termici per Comune e combustibile](https://www.dati.gov.it/node/view-dataset/dataset?id=80540d5b-72af-4c45-901b-eb4a4f7ae9cf)
- [Gruppi termici per Comune e data di installazione](https://www.dati.gov.it/node/view-dataset/dataset?id=d34fb6c0-6ae3-4ff6-9915-387d21606807)

Il comando chiede al catalogo `package_show` (API CKAN di dati.gov.it) l'unica
risorsa CSV di ciascun dataset e la scarica (User-Agent `EPAH-diagnosis/0.5`,
limite 50 MB). Se il catalogo non risponde o elenca più CSV, si ferma con
`BLOCKED` e chiede i file scaricati a mano. Il manifest registra l'origine
(`download` o `file_locale`), gli SHA-256 e, per i download, il JSON del catalogo.

La lettura non è riscritta: il comando importa senza modifiche
`scripts/prepare_piemonte_cit_wide.py`, che controlla gli schemi osservati sui
file reali il 30/10/2026 (vedi [schemi CIT](v0_2_cit_actual_wide_source_schemas.md)).
Un tracciato diverso blocca il comando e mostra le colonne attese e trovate.

## Voci dell'anteprima

| Id | Voce | Indicatore EPAH (Handbook EPAH 1, Facilities/Housing) |
| --- | --- | --- |
| CIT01 | Gruppi termici a gasolio o GPL / tutti i gruppi con combustibile indicato | approssima "households with only oil boilers, wood-burning heaters, conventional gas boilers" |
| CIT02 | Gruppi a combustibili solidi (pellet, tronchetti, cippato, biomassa, carbone) / stesso totale | approssima la parte "wood-burning heaters" |
| CIT03 | Gruppi con almeno 20 anni / gruppi con classe di installazione | descrive "Ownership of heating and cooling systems" (età) |

Il CSV ha anche i conteggi (`comb_*`, `eta_*`). Le classi di installazione sono
di 5-10 anni: CIT03 è il **minimo certo**, con l'intervallo compatibile nel dettaglio.

## Data di riferimento

I CSV non contengono una data dei dati. Se il catalogo dichiara una copertura
temporale (`temporal_end`), il comando la usa ("letta dalla fonte"); altrimenti
serve `--data-riferimento`, registrata come "dichiarata da chi esegue". Le date
di modifica del catalogo (2020 nei metadati) non sono la data dei dati.

## Limiti

- Un gruppo termico non è una famiglia, un'abitazione né un edificio.
- L'età non prova inefficienza; nessuna quota misura la povertà energetica.
- La fonte non ha colonne per combustibile sconosciuto, elettrico o anno
  sconosciuto: questi gruppi non sono contati (colonne "non riportati dalla fonte").
- Righe discordanti per lo stesso Comune (osservato: Pont Canavese, 001199) sono
  messe in quarantena: né sommate né scelte, il Comune resta dato mancante.
- Un Comune assente è dato mancante, mai zero. Nessuna graduatoria.

## Prima prova sul PC

1. Eseguire il primo comando. Se `BLOCKED` per rete o catalogo, scaricare i due
   CSV dalle pagine sopra e usare il secondo comando.
2. Controllare nel `manifest.json`: `catalogue` (URL e licenza),
   `same_files_as_expert_inspection_2026_10_30`, `quarantined_municipalities`,
   `unmatched_key_samples` (deve essere vuoto per i 27 Comuni) e `coverage`.
3. Riportare al gruppo di lavoro data di riferimento e quarantene prima di usare i valori.
