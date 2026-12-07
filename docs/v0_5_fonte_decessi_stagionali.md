# Decessi in estate e in inverno nell'area dei 27 Comuni

Destinatari: esperto EPAH ed Enercade. Il comando prepara i **conteggi
descrittivi** che servono per decidere se e come calcolare un eccesso di
mortalità estivo o invernale. **Non calcola alcun eccesso**, z-score o rapporto
con una baseline: il metodo non è deciso (vedi la decisione aperta "Mortalità,
p.17" in [v0_5_methodology.md](v0_5_methodology.md)).

```powershell
uv run --locked epah fonti decessi-stagionali
uv run --locked epah fonti decessi-stagionali --file C:\Download\decessi-comunali-giornalieri-provvisori-4.zip
uv run --locked epah fonti decessi-stagionali --url https://www.istat.it/storage/dati_mortalita/<nuovo>/<file>.zip
```

| Voce | Contenuto |
| --- | --- |
| Fonte | ISTAT, [decessi giornalieri per comune di residenza](https://www.istat.it/it/archivio/240401), dati provvisori, CSV in ZIP |
| File predefinito | Aggiornamento del 16/11/2026: 2011–2025 e gennaio–settembre 2026. L'indirizzo cambia a ogni aggiornamento trimestrale: `--url` o `--file` |
| Uscita | `work/fonti/decessi-stagionali-<data>/decessi_stagionali_area.csv` e `manifest.json`; con il download, lo ZIP in `raw/` |
| Livello | **Area dei 27 Comuni sommati**. Nessuna tabella per Comune, nessuna anteprima nella Dashboard per Comune |
| Stato | `technical_draft_do_not_publish`, `publication_allowed: false`, `excess_computed: false` |

Per ogni anno della fonte la tabella riporta:

- **estate**: decessi dal 1 giugno al 31 agosto dell'anno;
- **inverno**: decessi dal 1 dicembre dell'anno precedente alla fine di febbraio;
- per ciascuna stagione il totale e i **75 anni e più** (classi `CL_ETA` 16–21);
- quanti dei 27 Comuni compaiono nel file, se l'anno è parziale, l'ultimo
  giorno coperto e se il dato è provvisorio.

Il manifest registra origine (`download` o `file_locale`), nome, dimensione e
SHA-256 del file grezzo, colonne trovate, anni coperti, anno parziale, Comuni
assenti e la regola sui dati provvisori.

## Indicatore EPAH collegato

Rapporto EPAH 2026 *Expanding energy poverty measurement in the EU*: eccesso di
mortalità estivo (§4.1, scheda `V05-01`) e invernale (§3.1, scheda `V05-10`) in
[v0_5_indicator_contracts.json](v0_5_indicator_contracts.json). Il rapporto usa
z-score settimanali EUROMOMO **nazionali**. Questi conteggi **descrivono** i
decessi dell'area nelle stesse stagioni: non sono l'indicatore, non stimano un
eccesso e non attribuiscono alcun decesso alla povertà energetica.

## Regole e limiti

- Una stagione resta **vuota** se il file non copre tutti i suoi giorni (per
  esempio l'inverno del primo anno, che richiede il dicembre precedente), se
  manca anche uno dei 27 Comuni o se una cella dell'area è `n.d.`/`9999`.
  Un dato mancante non vale mai zero.
- Una combinazione Comune/classe d'età/giorno **assente** nel file vale zero
  decessi (formato sparso ISTAT): da confermare con il tracciato nel ZIP.
- L'ultimo giorno coperto di ogni anno è l'ultimo con almeno un decesso in
  Italia: così l'anno in corso è riconosciuto come parziale.
- Con meno di 10 decessi in una stagione la nota segnala il valore instabile.
- Gli anni dal penultimo del file sono "provvisori"; i precedenti possono
  differire lievemente dai bilanci definitivi (pagina ISTAT). Cambiare con
  `--primo-anno-provvisorio` se ISTAT indica altro.
- Se le colonne non sono riconosciute il comando si ferma con `BLOCKED:` e
  l'elenco delle colonne trovate; se le classi d'età non sono i codici 0–21 la
  colonna 75+ resta vuota.

## Da verificare la prima volta sul PC

1. Il tracciato record nel ZIP: nomi `COD_PROVCOM`, `CL_ETA`, `GE` (mese e
   giorno, `MMGG`), `T_aa`; codici `CL_ETA` 0 = 0 anni, 1 = 1–4, … 16 = 75–79,
   21 = 100 e più; codifica dei valori mancanti.
2. Che `comuni_presenti` sia `27/27` e che le righe assenti significhino zero.
3. Che l'ultimo giorno dell'anno parziale coincida con quanto dichiarato da ISTAT.
4. Prima di qualsiasi eccesso: decisione del gruppo di lavoro su baseline,
   finestra stagionale (il rapporto usa settimane, qui mesi) e piccoli numeri.
