# Fonti pubbliche online: primo passo senza accordi sui dati

Destinatari: esperto EPAH ed Enercade. Raccoglie con un comando le fonti
pubbliche che non richiedono accordi, questionari o credenziali, per coprire
indicatori dell'EPAH Handbook 1 che oggi non hanno dati. Ogni comando scrive una
cartella nuova in `work/fonti/` (esclusa da Git) con originali, codebook,
tabella per Comune e manifest SHA-256. Stato sempre `technical_draft_do_not_publish`.

## Famiglie per numero di componenti (H32, parziale)

```powershell
uv run --locked epah fonti istat-famiglie
```

| Voce | Contenuto |
| --- | --- |
| Fonte | ISTAT, Censimento permanente, dataflow `DF_DCSS_FAMIGLIE_TV_1` (SDMX) |
| Richieste | Due: struttura del dataflow e dati dei 27 Comuni; nessun nuovo tentativo automatico |
| Anno | L'ultimo con tutti i 27 Comuni presenti |
| Tabella | `famiglie_per_comune.csv`: famiglie totali, di 1 componente, di 5 o più, quote %, `denominatore_piccolo` sotto 100 famiglie |
| Riconoscimento delle categorie | Dalle etichette italiane ufficiali ("Totale", "1 componente", "6 componenti e più"…). Se sono ambigue o c'è un'altra dimensione che varia, il comando si ferma, conserva gli originali e scrive `codebook.json` con `mapping_needed` |

**Celle vuote.** ISTAT non pubblica le righe con valore zero. Se le classi
pubblicate (1…5, "6 e più") sommano esattamente al totale del Comune, le classi
assenti valgono zero e sono elencate in `zeri_ricostruiti`; altrimenti il
valore resta vuoto. Nella prima esecuzione reale (anno 2024) la regola si applica
a 11 Comuni e in tutti la somma coincide con il totale.

**Cosa misura e cosa no.** Le famiglie di una persona e quelle numerose sono
profili di vulnerabilità indicati dall'Handbook 1 (H32) e dal JRC (composizione
familiare). **Non** identificano anziani soli o genitori soli, non misurano il
reddito né la povertà energetica e non entrano nell'atlante a 16 indicatori:
sono un'anteprima per la revisione, come i candidati H46/H50 prima della loro
integrazione. Nessuna graduatoria.

In modalità offline, per riprodurre un'esecuzione o lavorare su un export
scaricato a mano:

```powershell
uv run --locked epah fonti istat-famiglie --structure-file struttura.xml --data-file dati.csv
```

## Rete e consumo gas per Comune (H12, H06 parziale)

```powershell
uv run --locked epah fonti gas
```

| Voce | Contenuto |
| --- | --- |
| Fonte | Regione Piemonte, `Gan_vista_compl_comune_13662`, tramite l'acquisizione verificata di [`epah sources acquire gas`](v0_4_open_energy_intake.md), salvata in `acquisizione/` |
| Anni | Gli ultimi sei; la tabella usa l'anno con più Comuni presenti (a parità il più recente). `--anni` per sceglierli, `--run` per riusare un'acquisizione già fatta senza rete |
| Tabella | `gas_per_comune.csv`: `rete_gas` (`distributore_indicato`, `comune_non_in_gas_secondo_la_fonte`, `nessun_distributore_nella_fonte`, `sconosciuto`), anno in cui la fonte indica il distributore, distributori, consumo domestico con il suo stato (`observed`, `source_zero`, `unknown`, …), famiglie ISTAT e consumo domestico per famiglia se esiste una run `istat-famiglie` completa |

**Distributore e Comuni senza gas.** La fonte compila il distributore solo in
alcuni anni (nell'acquisizione reale del 3 dicembre 2026 solo il 2020): il
comando usa l'anno più recente che lo indica. Per i Comuni non serviti la fonte
scrive esplicitamente "COMUNE NON IN GAS": è una dichiarazione della Regione,
non una deduzione da un consumo zero. Il manifest elenca eventuali Comuni
dichiarati senza gas ma con consumo domestico osservato
(`declared_not_in_gas_with_consumption`). Nell'acquisizione reale: 13 Comuni
con distributore, 14 dichiarati senza gas, nessuna incoerenza.

**Cautele della fonte, mantenute.** Le unità sono ancora da verificare
(`unita_da_verificare`), uno zero non dimostra l'assenza di rete o di famiglie
e un Comune assente dalla fonte resta `sconosciuto`, mai "non servito". Il
consumo per famiglia è calcolato solo da valori osservati; anni di gas e di
famiglie possono differire e sono riportati entrambi.

## H05: APE residenziali in classe F/G (slot dell'atlante)

```powershell
uv run --locked epah fonti ape-fg --installa
```

Scarica la fotografia corrente degli APE della Regione Piemonte con
[`epah sources acquire ape`](v0_4_open_energy_intake.md), conta per Comune i
certificati `eligible` (residenziali secondo il flag della fonte, attivi, non
scaduti, classe e date validi), li normalizza e chiama lo script esistente
`prepare_v0_3_housing_candidates.py --indicator h05_ape_fg`. Con `--installa`
copia il pacchetto in `work/dati-reali/h05` solo se la cartella è vuota; alla
run successiva di `epah outputs run --data-dir work/dati-reali` H05 entra
nell'atlante come candidato. Il filtro residenziale resta **non verificato** e
la data di riferimento è quella della fotografia, non uno stock storico. Se un
Comune non ha certificati validi il comando si ferma senza inventare zeri.
`--run` riusa un'acquisizione già fatta.

## H03/H04: gradi-giorno climatici da ARPA NWIOI (slot `h03/` e `h04/`)

```powershell
uv run --locked epah fonti clima --maschera C:\percorso\maschera_NWIOI.nc --installa
```

Costruisce insieme H03 (HDD) e H04 (CDD) per un anno civile completo
(`--anno`, predefinito 2025; l'atlante v0.4 accetta solo il 2025) senza chiamare
a mano gli script: scarica
[`NWIOItminDAY.nc`](https://www.arpa.piemonte.it/static/data/NWIOItminDAY.nc) e
[`NWIOItmaxDAY.nc`](https://www.arpa.piemonte.it/static/data/NWIOItmaxDAY.nc)
in `work/fonti/clima-<data>-originali/` (o usa `--tmin FILE --tmax FILE` già
scaricati), poi esegue `scripts/extract_nwioi_hdd_2025_v0_3.py` e
`scripts/prepare_cdd_eurostat_2025_v0_3.py` con la convenzione documentata in
[H03 da NetCDF](v0_3_h03_nwioi_netcdf_extraction.md). Il pacchetto in
`work/fonti/clima-<data>/` contiene `h03/`, `h04/`, `estrazione/` (CSV
giornaliero e `extraction_qa.json`) e `riepilogo.json` con gli SHA-256 degli
originali; viene pubblicato solo a lavoro concluso.

**Maschera obbligatoria.** La maschera regionale 0/1 di ARPA esclude le celle
fuori dal Piemonte, dove le interpolazioni non sono attendibili. Non è stato
verificato alcun URL diretto: il comando si ferma con `BLOCKED` se manca
`--maschera FILE`; scaricarla a mano dalla
[pagina del dataset](https://www.arpa.piemonte.it/scheda-informativa/dataset-griglia-nwioi).

**Poligoni comunali.** Usa `data/geography/municipalities_2026.geojson` (o
`--confini FILE`); in assenza, prova il GeoJSON del bundle pilota se valido.
Se manca: `uv run --locked python scripts/acquire_municipality_boundaries.py`.
Il comando non scrive mai in `data/`.

Con `--installa` copia i pacchetti in `work/dati-reali/h03` e `h04` solo se
**entrambe** le cartelle sono vuote. Un anno incompleto, una griglia o
un'unità non riconosciuta fermano il comando: nessun valore è inventato. Una
cella da 0,125 gradi per Comune, senza correzione di quota: non sono i gradi-giorno
normativi DPR 412 e l'attribuzione resta da validare. Bozza tecnica.

## Abitazioni non occupate da residenti (slot ADD-HOUSING-01)

```powershell
uv run --locked epah fonti abitazioni --installa
```

Scarica lo ZIP ufficiale ISTAT
[`Dati_regionali_2023.zip`](https://esploradati.istat.it/databrowser/DWL/PERMPOP/SUBCOM/Dati_regionali_2023.zip)
(dati per sezione di censimento al 31/12/2023), estrae il file Piemonte `R01…2023….xlsx`,
somma per Comune `A2` (occupate da residenti), `A3` (vuote o occupate solo da
non residenti) e `A8` (totale) e si ferma se `A2 + A3` non coincide con `A8`.
Poi chiama `prepare_v0_3_housing_candidates.py --indicator
dwellings_not_occupied_by_residents`. `--zip` o `--xlsx` usano file già
scaricati; `--installa` copia in `work/dati-reali/abitazioni` solo se vuota.
"Non occupate da residenti" **non** significa sfitte né seconde case.

## H27: residenti entro 1 km da una fermata (sezioni di censimento)

```powershell
uv run --locked epah fonti fermate          # prima, se non c'è già una run fermate-*
uv run --locked epah fonti fermate-1km
```

Indicatore **descrittivo di accessibilità, non misura la povertà energetica**.
Risponde a: quale quota dei residenti vive in una sezione di censimento il cui
punto rappresentativo dista al massimo 1 000 m, in linea retta, da una fermata
autobus del registro regionale. Si ispira alla voce dell'Handbook 1 sulle persone
che vivono a più di 1 km dalla stazione di trasporto pubblico più vicina.

| Voce | Contenuto |
| --- | --- |
| Fermate | Pagine GML della run `fermate-*` più recente e completa in `work/fonti` (o `--fermate-run`, o `--pagine` offline). Si usano **tutte** le fermate del Piemonte, anche di Comuni fuori dai 27, perché una fermata oltre il confine comunale può servire una sezione di confine. Le pagine sono verificate contro gli SHA-256 del manifest. Data di riferimento: quella dello scarico (`fermate_run_created_at_utc`) |
| Sezioni | ISTAT, Basi territoriali 2021, [`R01_21.zip`](https://www.istat.it/storage/cartografia/basi_territoriali/2021/R01_21.zip) (sezioni di censimento Piemonte, shapefile, WGS 84 UTM 32N, EPSG:32632), pagina [basi territoriali e variabili censuarie](https://www.istat.it/notizia/basi-territoriali-e-variabili-censuarie/). `--zip` usa un file già scaricato |
| Popolazione | Attributo `POP21` dello stesso shapefile: residenti al censimento 2021. Stesso anno della geometria, nessun incrocio tra file. I dati per sezione 2023 ([`Dati_regionali_2023.zip`](https://esploradati.istat.it/databrowser/DWL/PERMPOP/SUBCOM/Dati_regionali_2023.zip), usato da `abitazioni`) usano le stesse basi 2021 e potrebbero sostituire `POP21` in una PR successiva |
| Calcolo | Un punto per sezione (centroide di area; se cade fuori dalla sezione, un punto interno), distanza dalla fermata più vicina in EPSG:32632, soglia `<= 1000 m`. Solo `pyshp`, `pyproj` e matematica elementare (già nel lockfile) |
| Tabelle | `fermate_entro_1km_per_comune.csv`: sezioni e residenti totali e entro 1 km (numeratore e denominatore), quote %, anno; `sezioni_distanza_fermate.csv`: una riga per sezione con punto, distanza e esito. Cartella `work/fonti/distanza-fermate-*`, scritta in staging e pubblicata solo se completa |
| Dashboard | Scheda di anteprima per Comune, separata dai 16 indicatori dell'atlante, con l'etichetta "Indicatore descrittivo di accessibilità, non misura la povertà energetica" |

Il comando si ferma, senza lasciare cartelle parziali, se mancano i campi
`PRO_COM`, `SEZ21_ID`, `POP21`, se una sezione è ripetuta, se un Comune non ha
sezioni con geometria, se una sezione con residenti non ha geometria o se le
fermate non dichiarano il sistema di riferimento (`--crs-fermate` per indicarlo).
I campi sono stati verificati sulla documentazione ISTAT (descrizione dei dati
delle basi territoriali), **non** su un file reale scaricato: alla prima
esecuzione sul PC controllare `manifest.json` (`campo_*`, `crs_sezioni`,
`centroidi_fuori_sezione`, `sezioni_senza_geometria`).

**Limiti del metodo.**

- *Centroide, non popolazione.* La popolazione di una sezione è concentrata in un
  punto che non conosce: il centroide può cadere lontano dalle case, soprattutto
  nelle sezioni grandi e montane. Un baricentro pesato sulle abitazioni o sugli
  edifici non è disponibile in forma aperta a livello di sezione.
- *Linea retta, non percorso a piedi.* Dislivelli, fiumi, assenza di marciapiedi o
  strade non sono considerati: in montagna la distanza a piedi è molto maggiore.
- *Fermate senza frequenza.* Una fermata conta anche con poche corse al giorno o
  servizio sospeso: "entro 1 km" non significa "servito".
- *Soglia unica e brusca.* 1 000 m inclusi; una sezione a 1 001 m è "fuori".
- *Anni diversi.* Residenti 2021, fermate allo scarico; sezioni 2021 contro confini
  comunali successivi non sono riallineate.
- *Bordo regionale.* Le fermate fuori Piemonte (per esempio in Valle d'Aosta) non
  sono nel registro e possono far risultare "fuori" sezioni di confine.
- Nessuna graduatoria né indice composto; non è una prevalenza di povertà energetica.

## Prossime fonti candidate

Corse medie per nodo (H28; completerebbe la distanza di 1 km con la frequenza), griglie climatiche ARPA per H03/H04. Ciascuna in
una PR separata con lo stesso schema.
