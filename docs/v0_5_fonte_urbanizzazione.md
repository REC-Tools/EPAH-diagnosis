# Grado di urbanizzazione per Comune (DEGURBA, Eurostat)

Destinatari: esperto EPAH ed Enercade. Il comando registra per ciascuno dei 27
Comuni la classe del **grado di urbanizzazione** (DEGURBA) assegnata da
Eurostat: 1 città, 2 piccole città e sobborghi, 3 aree rurali. Uscita in
`work/fonti/urbanizzazione-AAAAMMGG-HHMMSS/` (esclusa da Git), stato
`technical_draft_do_not_publish`. Convenzioni comuni in
[Aggiungere una fonte](v0_5_fonti_nuove.md).

```powershell
uv run --locked epah fonti urbanizzazione                  # scarica il file LAU 2024
uv run --locked epah fonti urbanizzazione --anno 2021      # un altro anno LAU noto
uv run --locked epah fonti urbanizzazione --file EU-27-LAU-2024-NUTS-2024.xlsx
uv run --locked epah fonti urbanizzazione --file lau_italia.csv --anno 2024
```

| Voce | Contenuto |
| --- | --- |
| Fonte | Eurostat, tabelle LAU–NUTS con DEGURBA, una per anno LAU ([pagina LAU](https://ec.europa.eu/eurostat/web/nuts/local-administrative-units), [DEGURBA](https://ec.europa.eu/eurostat/web/degree-of-urbanisation/information-data)) |
| Anni con link noto | 2021, 2022, 2023, 2024 (predefinito: 2024, ultimo "validated"); `--url` se Eurostat cambia il link |
| Formato | XLSX (letto con openpyxl, già nelle dipendenze) oppure CSV esportato dal foglio Italia (`;` o `,`) |
| Colonne cercate | codice: `LAU CODE` / `LAU ID`; classe: `DEGURBA` / `DGURBA`; facoltative: `LAU NAME NATIONAL`, `POPULATION`, `NUTS 3 CODE` |
| Voce di anteprima | `degurba` — "Grado di urbanizzazione (DEGURBA, Eurostat)": classe in parole, dettaglio con anno LAU e popolazione della fonte |
| Colonne macchina | `degurba_classe` (1/2/3), `popolazione_fonte`, `nome_fonte` |
| Licenza | Riutilizzo consentito citando la fonte ([avviso di copyright Eurostat](https://ec.europa.eu/eurostat/help/copyright-notice)) |

## Legame con EPAH

La [dashboard degli indicatori EPAH](https://energy-poverty.ec.europa.eu/epah-indicators)
divide vari indicatori per grado di urbanizzazione. La classe del Comune
**descrive** il territorio e servirà, più avanti, ad affiancare il valore
**nazionale** italiano della stessa classe come confronto, mai come valore del
Comune. Questa versione non importa alcun valore EPAH.

## Limiti

- Descrittore territoriale del Comune intero: non misura la povertà energetica
  e non dice nulla sulle famiglie. Nessuna graduatoria.
- La classe dipende dall'anno LAU e dalla griglia di popolazione usata da
  Eurostat; anni diversi possono dare classi diverse.
- Un Comune assente dal file (fusioni, codici cambiati) resta **dato
  mancante**. Codici con classi in conflitto o classe non valida non vengono
  usati e sono segnalati. Se il nome nella fonte differisce dal registro, la
  voce è segnalata per controllare il codice.
- Un foglio diverso da quello italiano è accettato solo se ha la colonna del
  Paese o del codice NUTS 3, per non confondere codici di altri Paesi.
- Formato o colonne non riconosciuti: il comando si ferma con `BLOCKED:` ed
  elenca le colonne trovate. Nessuna colonna viene indovinata.

## Da verificare la prima volta sul PC

1. Che il download riesca (altrimenti scaricare il file dalla pagina LAU e usare `--file`).
2. Nel manifest, `reading.sheet` e `reading.columns`: foglio e colonne usati.
3. Che i codici italiani siano i codici ISTAT a 6 cifre (copertura attesa 27/27).
4. `missing_codes` e le voci segnalate per nome diverso.

Per un CSV: aprire l'XLSX in Excel, foglio dell'Italia, *File > Salva con nome >
CSV UTF-8*; nel nome non c'è l'anno, quindi aggiungere `--anno`.
