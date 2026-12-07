# Fonte: consumo elettrico domestico, provincia di Torino e Italia (ARERA)

Bozza tecnica, da non pubblicare. Anteprima di **contesto**: il valore è della
Città metropolitana di Torino, non dei singoli Comuni.

## Cosa fa

`epah fonti consumi-elettrici` legge i file ARERA del prelievo medio mensile di
energia elettrica per cliente domestico, tiene solo i clienti **residenti** e
calcola, per la provincia di Torino e per l'Italia:

- il consumo medio annuo per cliente residente = somma dei 12 prelievi medi
  mensili, solo se l'anno ha tutti i 12 mesi (**metodo da confermare** dal gruppo
  di lavoro);
- il rapporto Torino/Italia.

Il dato nazionale si prende da una riga "Italia" della fonte; se manca, si
calcola come media pesata sul numero di clienti di tutte le regioni (o di tutte
le province) **solo se** il file dà il numero di clienti; altrimenti resta
mancante e l'anteprima lo dice. Se il file dà le classi di potenza e i mercati
senza riga "Totale", Torino si ottiene con la stessa media pesata.

Nell'anteprima ciascuno dei 27 Comuni riceve **la stessa voce**
"Consumo elettrico domestico medio della provincia di Torino" (kWh/anno per
cliente residente; dettaglio: rapporto con l'Italia e anno), con la nota
"Valore della Città metropolitana di Torino, non del Comune; non include il
riscaldamento". Nessun valore comunale stimato.

## Comando

```
uv run --locked epah fonti consumi-elettrici --file Dati_provincia_2024_-_Parte_I.zip Dati_regione_2024.zip
uv run --locked epah fonti consumi-elettrici --anno 2024          # scarica da ARERA
```

`--file` accetta uno o più ZIP già scaricati (il manifest dichiara l'origine
`file_locale` e lo SHA-256 di ogni ZIP). Senza `--file` il comando scarica il
file regionale e le parti provinciali dell'anno scelto, fermandosi alla prima
parte che contiene Torino, in `work/download/arera-consumi-elettrici/`.
I file sono letti in streaming: possono superare i 300 MB. Uscita in
`work/fonti/consumi-elettrici-AAAAMMGG-HHMMSS/`.

## Fonte

ARERA, [Analisi dei consumi dei clienti domestici](https://www.arera.it/dati-e-statistiche/dettaglio/analisi-dei-consumi-dei-clienti-domestici):
ZIP per regione e per provincia, anni 2021–2025, prelievo medio mensile in kWh
per cliente domestico, filtri per residenza, classe di potenza e mercato. Dati
dei distributori tramite il SII, outlier esclusi, prosumer inclusi al lordo
delle immissioni.

## Indicatore EPAH collegato

Handbook EPAH 1, tabella 5 (Facilities/Housing): "Energy consumption
(electricity + heating) per capita / national energy consumption per capita".
Questa anteprima **descrive il contesto provinciale** della sola parte
elettrica: non è pro capite (è per cliente), non include il riscaldamento e
non è un valore del Comune.

## Limiti

- Livello provinciale: non distingue i Comuni montani dal capoluogo.
- Per cliente (punto di prelievo), non per persona né per famiglia.
- Somma di medie mensili: approssima il consumo annuo di un cliente presente
  tutto l'anno; il metodo va confermato.
- Nessuna classifica e nessun punteggio.

## Da verificare la prima volta sul PC

Il tracciato interno degli ZIP non è stato verificato da qui. Al primo uso
controllare nel `manifest.json`: colonne riconosciute (`input_files[].members`),
valori di residenza trovati (`residence_values_seen`), etichette che hanno
identificato Torino (`torino_labels_matched`) e il metodo del dato nazionale
(`result.italia_method`). Se il comando si ferma con `BLOCKED:`, il messaggio
elenca le colonne trovate: vanno aggiunti gli alias nel modulo
`fonte_consumi_elettrici_v0_5.py`, mai indovinati. Vedi anche
[Aggiungere una fonte](v0_5_fonti_nuove.md).
