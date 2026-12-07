# Fonte: ondate di calore e di freddo (proiezioni Copernicus C3S)

Per l'esperto e per Enercade. `epah fonti ondate-calore-freddo` legge i file
NetCDF del dataset Copernicus C3S e scrive, per ciascuno dei 27 Comuni, i
**giorni di ondata di calore all'anno** e i **giorni di ondata di freddo
all'anno** previsti dai modelli climatici. Bozza tecnica: non pubblicare.

## Indicatore EPAH collegato

Handbook EPAH 1, tabella 5 (Clima): "Frequency of heat waves" e "Frequency of
cold waves". Le voci **descrivono** questi indicatori come **proiezioni** di
modelli (EURO-CORDEX corretti, media d'insieme, media trentennale): non sono
osservazioni e restano separate dalle serie UTCI osservate già nel progetto
(`utci_*`). Nessuna classifica, nessun punteggio composito.

## Fonte

[Heat waves and cold spells in Europe derived from climate projections](https://cds.climate.copernicus.eu/datasets/sis-heat-and-cold-spells),
DOI 10.24381/cds.9e7ca677, licenza CC-BY. Documentazione:
[Copernicus Knowledge Base](https://confluence.ecmwf.int/spaces/CKB/pages/288331544/Heat+waves+and+cold+spells+in+Europe+derived+from+climate+projections+documentation).
NetCDF4 CF, griglia regolare 0,1 gradi; un valore per anno centrale (1986-2085)
che è la media mobile trentennale dei giorni/anno, scenari RCP4.5 e RCP8.5.
La documentazione dice che il dataset **non è più supportato** e sarà tolto dal
CDS: conservare i file scaricati.

## Scaricare i file (serve un account CDS)

Il comando non scarica. Dalla scheda "Download" del dataset scegliere (tra
parentesi il valore della richiesta API, verificato in un esempio pubblico;
le etichette del modulo web sono da confermare a schermo):

- **Variable**: heat wave days (`heat_wave_days`) e, in una seconda
  richiesta, cold spell days (valore API atteso `cold_spell_days`, non verificato);
- **Definition**: health related (`health_related`, europea EuroHEAT) oppure
  country related (`country_related`, nazionale: per l'Italia soglie per
  città, tra cui Torino);
- **Experiment**: un solo scenario per prova, RCP4.5 (`rcp4_5`) o RCP8.5 (`rcp8_5`);
- **Ensemble statistic**: ensemble members average (`ensemble_members_average`);
  il file della deviazione standard viene rifiutato;
- **Format**: zip. Non rinominare i file: nome e variabile dicono tipo,
  scenario e definizione (es. `HWD_EU_health_rcp45_mean_v1.0.nc`, variabile
  `HWD_EU_health`).

## Comando

```
uv run --locked epah fonti ondate-calore-freddo --file C:\Scaricati\calore.zip --file C:\Scaricati\freddo.zip --anno 2030
```

`--anno` è l'anno centrale della media trentennale; `--confini` indica il
GeoJSON dei Comuni se non è in `data/geography/municipalities_2026.geojson`
(stessi confini e stessi controlli di `epah fonti clima`). Un solo file per
tipo: per un altro scenario si rilancia il comando. L'uscita va in
`work/fonti/ondate-calore-freddo-<data>/`.

## Dalla griglia al Comune (scelta da confermare)

Valore del Comune = media semplice delle celle valide con centro nel Comune;
se nessuna, la cella valida più vicina al confine entro 10 km. Il dettaglio
dice quante celle e se sono condivise con altri Comuni: a 0,1 gradi (circa
8 x 11 km) più Comuni piccoli possono avere la stessa cella. Nessuna media
pesata per area, nessuna correzione di quota. Comune senza celle = dato
mancante, mai zero.

## Limiti e prima prova sul PC

- Verificati via web: nomi di file e variabili `HWD_EU_health`, `HWD_merged`,
  dimensioni `time`/`lat`/`lon`, unità `day`, tempo al 1° gennaio 1986-2085.
- **Da verificare**: il nome della variabile delle ondate di freddo (atteso
  `CSD_...`) e se per l'Italia contiene valori: la documentazione descrive
  definizioni di freddo solo per alcuni Paesi. Se il comando si ferma con
  `BLOCKED`, il messaggio elenca le variabili trovate.
- Controllare che il Canavese montano (Ceresole Reale, Locana) abbia celle
  valide e che i valori siano plausibili rispetto alla mappa del CDS.
