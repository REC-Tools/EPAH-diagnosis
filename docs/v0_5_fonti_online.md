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

**Atlante (decisione del manutentore, 14/12/2026).** Entra solo `H32_1`, quota di famiglie di una sola persona, come **contesto** (nell'atlante, non nella pagina Segnali): non indica l'età, non sono necessariamente anziani soli. La tabella ha in testa le colonne mostrate `H32_1_*` e `H32_5_*` e il manifest il blocco `preview`; approvata solo la voce `H32_1`, la quota di famiglie di 5 o più componenti esce anche dalla Dashboard per Comune. Le cartelle create prima del 14/12/2026 non hanno il blocco `preview`: la Dashboard per Comune le mostra ancora come prima, l'atlante no; rilanciare il comando.

| Voce | Contenuto |
| --- | --- |
| Fonte | ISTAT, Censimento permanente, dataflow `DF_DCSS_FAMIGLIE_TV_1` (SDMX) |
| Richieste | Due: struttura del dataflow e dati dei 27 Comuni; nessun nuovo tentativo automatico |
| Anno | L'ultimo con tutti i 27 Comuni presenti: 2025 dal 22/12/2026 (prima 2024). Quando ISTAT pubblica un anno nuovo la tabella cambia e l'atlante lascia fuori l'indicatore finché il manutentore non lo approva di nuovo con `epah decisioni approva` |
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
reddito né la povertà energetica. Nell'atlante entra solo la voce approvata
(`H32_1`); le voci non approvate per l'atlante ne restano fuori. Nessuna graduatoria.

In modalità offline, per riprodurre un'esecuzione o lavorare su un export
scaricato a mano:

```powershell
uv run --locked epah fonti istat-famiglie --structure-file struttura.xml --data-file dati.csv
```

## Rete e consumo gas per Comune (H12, H06 parziale)

```powershell
uv run --locked epah fonti gas
```

**Atlante (decisione del manutentore, 14/12/2026).** Entra solo `H12`, la rete gas, **a categorie**: «Presente» (distributore indicato), «Comune non in gas» (dichiarato dalla fonte regionale), «Non indicato dalla fonte». Un Comune assente dalla fonte è **dato mancante**, non una categoria. Segnale solo per «Comune non in gas». Il consumo domestico (`H06_gas`) resta fuori finché le unità non sono verificate e, approvata solo `H12`, esce anche dalla Dashboard per Comune. Le cartelle create prima del 14/12/2026 non hanno il blocco `preview`: la Dashboard per Comune le mostra ancora come prima, l'atlante no; rilanciare il comando.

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

**Locana e Levone (30/12/2026).** Fino a questa data erano "dato mancante": tre certificati di altri Comuni
portavano per errore il loro codice catastale, e il programma scartava tutti i certificati con quel codice. Ora
scarta solo i tre che non tornano. Le fotografie APE scaricate prima vanno rifatte.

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
Con `epah aggiorna --con-fonti --maschera FILE` il clima entra nella catena
quotidiana, ma senza `--installa`: il pacchetto resta in
`work/fonti/clima-<data>/` e `h03/`/`h04/` si riempiono solo a mano con questo
comando. Senza `--maschera`, `aggiorna` salta il clima e lo dice nel riepilogo.

**Poligoni comunali.** Usa `data/geography/municipalities_2026.geojson` (o
`--confini FILE`); in assenza, prova il GeoJSON del bundle pilota se valido.
Se manca: `uv run --locked python scripts/acquire_municipality_boundaries.py`.
Il comando non scrive mai in `data/`.

Con `--installa` copia i pacchetti in `work/dati-reali/h03` e `h04` solo se
**entrambe** le cartelle sono vuote. Un anno incompleto, una griglia o
un'unità non riconosciuta fermano il comando: nessun valore è inventato. Una
cella da 0,125 gradi per Comune, senza correzione di quota: non sono i gradi-giorno
normativi DPR 412 e l'attribuzione resta da validare. Bozza tecnica.

### Come vengono letti gli originali ARPA

| Particolarità del file | Trattamento | Evidenza |
|---|---|---|
| La maschera ha un asse `time` di un solo passo | L'asse viene tolto; con più passi il file è rifiutato | Lettura del file |
| Le coordinate delle temperature hanno tre decimali (6,563), maschera e orografia 6,5625 | Scarto accettato fino a 0,0005° tra temperature e maschera; tra Tmin e Tmax resta esatto | Metodologia ARPA 2010, tabella 1: passo 0,125°, dominio 6,5–9,5 E, 44–46,5 N |
| Tmin e Tmax non hanno l'attributo `units` | Kelvin solo se il file dichiara tabella GRIB 2 e codice 16 (Tmin) o 15 (Tmax) | [Tabella 2 GRIB1](https://www.nco.ncep.noaa.gov/pmb/docs/on388/table2.html): parametri 15 e 16 in K |

`extraction_qa.json` registra l'unità applicata e lo scarto di griglia. Il
risultato resta una bozza tecnica: la quota della cella non rappresenta quella
del Comune.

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

**Atlante (decisione del manutentore, 14/12/2026).** Il valore mostrato è la quota di residenti **oltre** 1 km (`H27_valore`, es. `25,0 %`), come la formula del manuale EPAH, verso `higher`. Le colonne `entro 1 km` restano nella tabella. Un Comune senza residenti nelle sezioni è dato mancante. La cartella si chiama `distanza-fermate-*` (`DECIDABLE_BUILTIN`: `fermate-1km` → `distanza-fermate`). Le cartelle create prima del 14/12/2026 non hanno il blocco `preview`: la Dashboard per Comune le mostra ancora come prima, l'atlante no; rilanciare il comando.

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
| Dashboard | H27 è approvato per l'atlante: compare fra gli indicatori dell'atlante quando la run lo include, altrimenti come scheda di anteprima separata, con l'etichetta "Indicatore descrittivo di accessibilità, non misura la povertà energetica" |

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

## H28: corse di autobus all'ora in un giorno feriale (nell'atlante dal 14/12/2026)

```powershell
uv run --locked epah fonti frequenza-bus
uv run --locked epah fonti frequenza-bus --giorno 2026-03-11
uv run --locked epah fonti frequenza-bus --gtfs feed1.zip feed2.zip   # offline, uno o più feed
uv run --locked epah fonti frequenza-bus --run work/fonti/frequenza-bus-20261214-154012   # ricalcola sul feed già scaricato
```

Indicatore **descrittivo di accessibilità, non misura la povertà energetica**.
Risponde a: su quante corse di autobus (orario programmato) si può salire dentro ciascun
Comune, in un giorno feriale tipo tra le 06:00 e le 20:00. **Decisione del manutentore
(22/12/2026):** si contano le **corse distinte**: un autobus con quattro fermate nel Comune vale
una corsa. Prima si contavano le partenze da ogni fermata, e i Comuni con più fermate
sembravano serviti meglio (Locana: 91 partenze, 18 corse). Le partenze restano nella colonna
`partenze_giorno`. **Decisione del manutentore (14/12/2026):** il valore mostrato è il numero di
corse all'ora nella fascia 06:00-20:00 (corse divise per 14 ore), il verso di lettura è
`lower` (poche corse = lato meno favorevole) e H28 entra nell'atlante; i Comuni senza
partenze nel feed sono **dato mancante**, non zero. H28 è tra gli indicatori approvati
dall'Unione Montana il 9/12/2026.

| Voce | Contenuto |
| --- | --- |
| Feed predefinito | Regione Piemonte, *Servizio programmato del TPL - GTFS Autobus*, pubblicato da CSI Piemonte su dati.gov.it, licenza CC BY 4.0. Il file `GTFS_BUS_IT_PIE.zip` è un allegato OData: il comando trova l'indirizzo con `.../DataEntities` e `.../Binaries` e lo scarica (oggi `https://api.smartdatanet.it/api/Servizioprogrammatodeltrasportopubblicoregionepiemonteautobus_22942/attachment/22941/1/GTFS_BUS_IT_PIE.zip`); se il server risponde con una pagina di errore riprova fino a 5 volte. Verificato il 3/12/2026: validità 1/1/2026–31/12/2026, versione 20261027, con fermate di Levone, Cuorgnè e Pont Canavese. Esclude il servizio urbano di Torino e alcuni contratti minori; il file stesso sconsiglia l'uso per l'infomobilità. Validità e data di estrazione sono in `feed_info.txt` e nel manifest. Se lo ZIP scaricato contiene solo ZIP interni, si usa l'unico non `PARTIAL` |
| Altri feed | `--gtfs` accetta uno o più ZIP già scaricati (nessuna rete). Il feed GTT (`gtt_gtfs.zip`, Open Data di Torino, CC BY) non è scaricato in automatico: la pagina GTT sulla licenza parla di solo uso non commerciale, in contrasto con il portale; chiarire prima di usarlo. Con più feed lo stesso servizio può essere contato due volte: la colonna `possibile_doppio_conteggio` lo segnala |
| Giorno tipo | Primo mercoledì della validità comune dei feed che non sia festivo nazionale, settimana di Pasqua, 23 dic-6 gen o pausa estiva (10 giu-12 set, approssimata) e in cui il feed abbia corse. `--giorno AAAA-MM-GG` lo sostituisce; un giorno fuori validità blocca il comando. Il calendario scolastico regionale non è codificato |
| Calendario | `calendar.txt` e `calendar_dates.txt` (aggiunte `1` e rimozioni `2`); le corse del giorno prima con orari oltre le 24:00 che cadono nel giorno tipo sono incluse |
| Assegnazione | Punto in poligono delle coordinate della fermata sui confini dei 27 Comuni (`municipality_profile.geojson` del bundle pilota in `work/dati-reali/pilota/`, o `--confini`). Solo libreria standard: nessuna nuova dipendenza |
| Conteggio | Una corsa conta in un Comune se ha almeno una partenza da una sua fermata; più partenze della stessa corsa contano una volta, e così le corse pubblicate due volte (stessa linea, senso, fermate e orari nel Comune). Una partenza = riga di `stop_times` di una corsa autobus (`route_type` 3, 11, 200-299, 700-799, 800) con orario di partenza in `[06:00, 20:00)`. Sono esclusi l'ultima fermata di ogni corsa, le fermate senza salita (`pickup_type=1`) e i doppioni (stessa linea, senso, fermata e orario). Entrambi i sensi di marcia |
| Tabelle | `frequenza_bus_per_comune.csv`: colonne mostrate `H28_valore` (es. `0,64 corse/ora`, vuota senza partenze), `H28_dettaglio`, `H28_anno` (giorno tipo), `H28_nota`, `H28_segnala`; poi `corse_giorno` (numeratore), `partenze_giorno`, `ore_fascia` = 14 (denominatore), `corse_per_ora_fascia`, `linee`, `fermate_servite`, `fermate_nel_comune`, `orari_mancanti`, `esito`; `frequenza_bus_per_feed.csv`: lo stesso per feed. Manifest con URL, `feed_info`, SHA-256, giorno scelto e giorni scartati. Cartella `work/fonti/frequenza-bus-*`, scritta in staging e pubblicata solo se completa |
| Atlante e dashboard | Il manifest ha il blocco `preview` delle fonti `fonte_*`: `frequenza-bus` compare in `epah decisioni` (`DECIDABLE_BUILTIN` in `fonti_registry_v0_5.py`) e, approvato con atlante sì, entra nell'atlante dopo gli altri indicatori da fonti aperte (`config/atlas_indicators.json`). Le cartelle create prima del 14/12/2026 non hanno il blocco `preview`: la dashboard le mostra ancora come prima (partenze nel giorno), l'atlante no; rilanciare `epah fonti frequenza-bus`. Nella Dashboard per Comune la scheda dice «Indicatore descrittivo di accessibilità, non misura la povertà energetica» |

**Zeri.** Uno zero è un vero zero solo se il feed copre l'area. `esito` distingue
`servizio_nel_feed`, `corse_senza_orario` (la fonte indica corse di passaggio ma non l'orario),
`fermate_senza_corse_nel_giorno` e `nessuna_fermata_nel_feed`: gli ultimi tre **non** dimostrano l'assenza di servizio (il feed potrebbe non
includere il contratto che serve il Comune): `H28_valore` resta vuoto, la nota dice
«Dato mancante: non vale zero» e nell'atlante quei Comuni sono senza valore.

**Limiti del metodo.**

- *Un solo giorno.* Non descrive sabato, festivi né periodo non scolastico.
- *Programmato, non effettuato.* Orario dei feed, non corse realmente svolte.
- *Corse, non servizio utile.* Nessuna destinazione, coincidenza né regolarità (una corsa ogni 10 minuti e dieci corse al mattino valgono lo stesso).
- *Fermate elencate.* Per molte corse il feed riporta solo alcune fermate: un autobus che attraversa il Comune senza una fermata elencata non è contato.
- *Fermata, non residenti.* Non dice quanti residenti vivono vicino alle fermate (vedi H27).
- *Confini generalizzati.* Una fermata sul confine può essere assegnata al Comune vicino.
- *Orari mancanti.* Gli orari vuoti delle fermate intermedie non sono interpolati (`orari_mancanti`).
- *Non verificato su un feed reale.* Struttura e licenza sono state lette dalle schede del catalogo, non su un file scaricato: alla prima esecuzione sul PC controllare `manifest.json` (`feeds`, `esiti`, `avvisi`).
- Nessuna graduatoria né indice composto; non è una prevalenza di povertà energetica.

**Domande aperte per il gruppo di lavoro.** Fascia oraria e giorno tipo (mercoledì
scolastico, o anche sabato e festivo); se contare entrambi i sensi o solo
l'andata; soglia di "servizio utile"; uso del feed GTT urbano/suburbano e
chiarimento della licenza; gestione del doppio conteggio tra feed.

## Redditi MEF: reddito medio, quota da pensioni e pensione media (nell'atlante dal 14/12/2026, la pensione media dal 22/12/2026)

```powershell
uv run --locked epah fonti redditi-mef
uv run --locked epah fonti redditi-mef --file Redditi_e_principali_variabili_IRPEF_su_base_comunale_CSV_2024.zip
```

Dallo stesso file comunale MEF già usato per `income_vulnerability` (proposte 2 e 3 della issue #292):

| Voce | Definizione | Verso |
| --- | --- | --- |
| `reddito_medio` | `Reddito complessivo - Ammontare in euro` / `Reddito complessivo - Frequenza` (€ per contribuente) | `lower` |
| `quota_reddito_pensione` | `Reddito da pensione - Ammontare in euro` / `Reddito complessivo - Ammontare in euro` (%) | `contesto` |
| `pensione_media` | `Reddito da pensione - Ammontare in euro` / `Reddito da pensione - Frequenza` (€ lordi all'anno per contribuente con pensione) | `lower` |

**Pensione media** (decisione del manutentore, 22/12/2026): il
reddito medio può essere alto per pochi redditi elevati, mentre le pensioni restano basse. A Valprato Soana il
reddito medio è 33.400 €, la pensione media 16.623 € (anno d'imposta 2024). Sotto 50 pensionati il valore è
segnalato come instabile. Le cartelle create prima non hanno questa voce: rilanciare il comando.
Reddito medio e quota da pensioni non cambiano.

Decisione del manutentore del 14/12/2026. Non misurano la povertà energetica; solo redditi dichiarati
(esclusi i redditi sotto soglia e le pensioni esenti). Il reddito medio si sovrappone a
`income_vulnerability`, la quota da pensioni alla quota 65+. Con meno di 100 contribuenti il valore è
segnalato come instabile. Un Comune assente dal file o con una cella vuota è dato mancante, mai zero.
I nomi delle colonne sono stati verificati sul file 2024; se una colonna manca il
comando si ferma (`BLOCKED`) ed elenca le colonne del file, senza indovinare. Licenza CC BY 3.0 IT da
verificare sulla pagina dell'anno scaricato.

## Residenti con 80 anni e più (nell'atlante dal 14/12/2026)

```powershell
uv run --locked epah fonti anziani-80
```

Quota di residenti con 80 anni compiuti o più sul totale (`quota_80_piu`), dallo stesso file ISTAT
POSAS letto per la quota 65+ (proposta 4 della issue #292). Decisione del manutentore del 14/12/2026:
nell'atlante, verso `higher` (i grandi anziani sono più sensibili al freddo e passano più ore in casa).
Si sovrappone molto alla quota 65+ e non misura la povertà energetica; POSAS 2026 è una stima
provvisoria. Provato sul file reale il 14/12/2026: copertura 27/27.

## PM10 da riscaldamento a legna (nell'atlante dal 29/12/2026)

```powershell
uv run --locked epah fonti pm10-legna
```

Kg di PM10 all'anno per famiglia residente, dall'inventario regionale delle emissioni IREA (2019).
Serve prima `epah fonti istat-famiglie`. Sono stime, non misure della qualità dell'aria, e riguardano
solo la legna. Verso `contesto`: [fonte, formula e limiti](v0_5_fonte_pm10_legna.md).

## Soci fondatori della CERS Fervores (anteprima, fuori dall'atlante)

```powershell
uv run --locked epah fonti cers-fervores
```

Legge l'elenco "I soci fondatori" dalla [pagina pubblica della fondazione](https://fervores.it/chi-siamo)
e indica, per ogni Comune, "Socio fondatore" o "Non tra i fondatori". Un Comune può avere aderito
successivamente o partecipare tramite la propria Unione Montana: l'elenco non lo dice. Non misura la
povertà energetica. Se la pagina cambia, il comando si ferma invece di indovinare.

## Auto sotto la classe Euro 4 (nell'atlante dal 29/12/2026)

```powershell
uv run --locked epah fonti auto-euro4
uv run --locked epah fonti auto-euro4 --file 11-Territorio-e-ambiente.xlsx
```

Quota di autovetture sotto la classe Euro 4 sul totale delle auto circolanti nel Comune
(`auto_sotto_euro4`), dal file "11 Territorio e ambiente" di
[ISTAT, A misura di Comune](https://www.istat.it/statistica-sperimentale/aggiornamento-degli-indicatori-del-sistema-informativo-a-misura-di-comune/),
che usa i dati ACI. Il comando legge l'anno più recente della tavola (2023 al 29/12/2026); `--anno` ne sceglie un altro.

- **Natura del dato:** misura da registro amministrativo. **Dettaglio:** Comune.
- **Numeratore e denominatore:** non pubblicati nella tavola. Nei Comuni piccoli poche auto possono spostare molto la quota.
- **Verso di lettura (deciso il 29/12/2026):** `higher`. Un'auto vecchia non indica da sola una difficoltà economica e il dato non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

Un valore non disponibile resta dato mancante, mai zero. Se la tavola cambia, il comando si ferma.

## Famiglie con un solo genitore (nell'atlante dal 29/12/2026)

```powershell
uv run --locked epah fonti monogenitori
```

Quota di famiglie formate da una madre o un padre con figli sul totale delle famiglie
(`famiglie_monogenitore`), dal Censimento permanente ISTAT 2021, tavola "Famiglie per tipologia della
famiglia - comuni" (`DF_DCSS_POPHH_PHH_4_COM`) su [IstatData](https://esploradati.istat.it/databrowser/).
Il comando fa una sola richiesta, che può durare un minuto.

- **Natura del dato:** misura censuaria. **Dettaglio:** Comune.
- **Numeratore e denominatore:** conteggi pubblicati, riportati nella tabella. Sotto 100 famiglie il valore è segnalato.
- **Categorie assenti:** ISTAT non pubblica le righe a zero. Valgono zero solo se le altre sommano esattamente al totale delle famiglie con un nucleo; altrimenti il Comune è dato mancante.
- **Verso di lettura (deciso il 29/12/2026):** `higher`.
- **Limiti:** i figli possono essere adulti; il reddito non è noto; i genitori soli che vivono in famiglie con più nuclei non sono contati. Si sovrappone in parte ad altri descrittori delle famiglie e non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## Abitazioni in edifici con un solo alloggio (nell'atlante dal 29/12/2026)

```powershell
uv run --locked epah fonti case-singole
```

Quota di abitazioni occupate da residenti che sono l'unico alloggio dell'edificio, sul totale di quelle
occupate da residenti (`abitazioni_edificio_singolo`), dal Censimento permanente ISTAT 2021, tavola
"Abitazioni occupate e non occupate per tipo di edificio - comuni" (`DF_DCSS_HCUE_COM_7_COM`) su
[IstatData](https://esploradati.istat.it/databrowser/). Una casa di questo tipo in genere disperde più
calore di un appartamento.

- **Natura del dato:** stima, con conteggi decimali. **Dettaglio:** Comune.
- **Numeratore e denominatore:** riportati nella tabella. Il denominatore comprende le poche abitazioni in edifici non residenziali. Sotto 100 abitazioni il valore è segnalato.
- **Categorie assenti:** valgono zero solo se le altre sommano al totale; altrimenti il Comune è dato mancante.
- **Verso di lettura (deciso il 29/12/2026):** `higher`.
- **Limiti:** la fonte non dice se la casa è isolata, ristrutturata, grande o attaccata ad altre. Le abitazioni non occupate da residenti sono escluse. Non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## Occupati tra 20 e 64 anni (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti occupati
```

Residenti tra 20 e 64 anni che hanno un lavoro, su tutti i residenti della stessa età (`occupati_20_64`).
Il tasso è calcolato da ISTAT e pubblicato nella tavola comunale `DF_COMP_FRA_IND_MUNICIPAL_01` su
[IstatData](https://esploradati.istat.it/databrowser/); il comando legge l'anno più recente (2023). Dove
lavorano meno adulti, meno famiglie possono contare su uno stipendio.

- **Natura del dato:** elaborazione ISTAT sul Censimento permanente. **Dettaglio:** Comune.
- **Numeratore e denominatore:** la tavola non li pubblica. Nei Comuni più piccoli bastano poche persone per cambiare molto la quota, e il comando non può segnalare quali.
- **Indice di fragilità:** la stessa tavola contiene l'indice composito ISTAT. Il comando non lo usa.
- **Verso di lettura (deciso il 29/12/2026):** `lower`. Si sovrappone in parte a H46 (disoccupati sulle forze di lavoro), che però non conta chi non cerca lavoro.
- **Limiti:** la fonte non dice quanto si guadagna, quante ore si lavora o con quale contratto. Non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## Stress da caldo e da freddo, UTCI (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti stress-termico --file annuale.nc
```

Giorni dell'anno in cui la temperatura percepita all'aperto (indice UTCI) supera 26 °C nel momento più caldo
(`stress_caldo`) o scende sotto 9 °C nel momento più freddo (`stress_freddo`). La fonte è Copernicus ERA5-HEAT,
dataset [derived-utci-historical](https://cds.climate.copernicus.eu/datasets/derived-utci-historical) 1.1.

**Prima di lanciare il comando** scaricare dal CDS, con un account, le statistiche annuali
(`universal_thermal_climate_index_yearly_statistics`, versione 1.1, `consolidated_dataset`) di un solo anno; la
[richiesta già usata per il 2025](v0_5_utci_2025_request.md) riporta anche l'area. Servono i confini comunali in
`data/geography`, oppure `--confini FILE`.

- **Natura del dato:** stima da rianalisi meteorologica, non misura di stazioni. **Dettaglio:** celle di 0,25°, circa 20 × 28 km.
- **Valore del Comune:** media dei giorni delle celle, pesata sulla superficie del Comune in ogni cella.
- **Pochi valori diversi:** celle vicine possono ripetere lo stesso numero. Nel 2025 le celle dei 27 Comuni hanno solo tre valori: due Comuni confinanti possono differire solo perché cadono in celle diverse. Il manifest riporta quanti sono.
- **Dato mancante:** se il Comune esce dalla griglia, o se in una sua cella le classi non sommano ai giorni dell'anno.
- **Verso di lettura (deciso il 29/12/2026):** `contesto` per entrambe le voci.
- **Limiti:** la quota non si vede. Descrive il clima esterno, non il comfort in casa, e non misura la povertà energetica. Le ondate di calore dell'atlante sono invece [proiezioni](v0_5_fonte_ondate_calore_freddo.md): non vanno confrontate.

## Chi lavora fuori Comune (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti pendolari
```

Fra i residenti che ogni giorno si spostano per lavoro, quota di chi va in un altro Comune
(`lavoro_fuori_comune`), dal Censimento permanente ISTAT, tavola `DF_DCSS_ISTR_LAV_PEN_2_TV_5` su
[IstatData](https://esploradati.istat.it/databrowser/). Il comando legge l'anno più recente della tavola (2019).
Chi lavora altrove dipende ogni giorno dall'auto o dai mezzi pubblici.

- **Natura del dato:** conteggio del Censimento permanente. **Dettaglio:** Comune.
- **Numeratore e denominatore:** riportati nella tabella. Sotto 100 persone il valore è segnalato.
- **Dato mancante:** se fuori Comune e dentro Comune non sommano al totale. ISTAT contrassegna alcuni zeri come errati (stato `JTEST`): il comando non li legge.
- **Verso di lettura (deciso il 29/12/2026):** `contesto`.
- **Limiti:** il 2019 precede la pandemia. La fonte non dice con quale mezzo si viaggia, quanto lontano o a quale costo. Chi non lavora o lavora da casa non è contato. Non misura la povertà energetica o dei trasporti.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## Famiglie in affitto 2021 (V05-19, nell'atlante dal 14/12/2026)

```powershell
uv run --locked epah fonti affitto
uv run --locked epah fonti affitto --source-pack work/source-review
```

Non è un nuovo calcolo. Definizione e calcolo della quota V05-19 (100 × famiglie in affitto / famiglie
totali, ISTAT 2021, conteggi originali, sei residui conservati) sono stati approvati con riserve il
24/11/2026 ([decisione](v0_4_rent_decision_20261124.json)). Il comando ripete lo stesso calcolo sul
pacchetto delle fonti revisionato (`work/source-review`, dopo il controllo `audit_hub`) e verifica che
la decisione corrisponda ancora ai dati (impronta `evidence_sha256`); solo allora scrive l'anteprima per
l'atlante (`quota_affitto`). Si ferma se il pacchetto manca (e spiega come ricrearlo, vedi
[acquisizione affitto](v0_5_tenure_intake.md)), se gli originali sono cambiati o se la decisione non
corrisponde più. Decisione del manutentore del 14/12/2026: nell'atlante, verso `higher` (chi è in
affitto difficilmente può riqualificare la casa). Restano le cinque riserve: 2021 e non 2025, famiglie
senza tetto escluse, conteggi decimali da chiarire, sei residui senza correzione, non è una prevalenza
di povertà energetica. I sei Comuni con residuo sono segnalati.

## Residenti fuori dai centri abitati (nell'atlante dal 22/12/2026)

```powershell
uv run --locked epah fonti localita
uv run --locked epah fonti localita --file R01_21.zip
```

ISTAT assegna ogni sezione di censimento a un tipo di località: centro abitato, nucleo abitato, località
produttiva o case sparse ([descrizione dei dati](https://www.istat.it/wp-content/uploads/2024/07/Descrizione-dei-dati-Basi-territoriali.pdf)).
`fuori_centro` è la quota di residenti che non vive in un centro abitato (censimento 2021). Verso
`contesto` (decisione del manutentore, 22/12/2026): dice quanto è dispersa la popolazione e aiuta a decidere come raggiungere le famiglie; non entra nei
Segnali e non misura la povertà energetica. Il file
è lo stesso di `epah fonti fermate-1km`: se quel comando lo ha già scaricato viene riusato, altrimenti si
scarica (77 MB). Sotto 100 residenti la quota è segnalata.

## Case certificate senza riscaldamento o con solare (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti ape-impianti
```

Dai certificati energetici della Regione Piemonte (dati degli impianti,
`Sicee_v_datigen_impianti_v2_8399`, dalla [piattaforma regionale](https://api.smartdatanet.it)) il comando ricava due quote
sui certificati residenziali validi:

- `ape_senza_riscaldamento`: l'impianto di riscaldamento invernale manca. In questo caso il certificatore ne simula uno per calcolare la classe e scrive "simulato in quanto assente".
- `ape_solare`: c'è almeno un impianto fotovoltaico o solare termico.

- **Natura del dato:** misura, conteggio dei certificati registrati. **Dettaglio:** Comune.
- **Numeratore e denominatore:** riportati nella tabella. Contano i certificati residenziali, attivi e non scaduti il giorno dello scarico. Sotto 100 certificati il valore è segnalato.
- **Più impianti:** un certificato conta come "senza riscaldamento" solo se tutti i suoi impianti invernali sono assenti. Se nessuna riga parla di riscaldamento, il certificato resta fuori dal conto.
- **Comune:** nome e codice catastale devono indicare lo stesso Comune. Nei pochi certificati in cui non coincidono (6 su circa 7.400 il 30/12/2026) il certificato è escluso, senza indovinare.
- **Verso di lettura (deciso il 29/12/2026):** `higher` per le case senza riscaldamento, `contesto` per il solare.
- **Limiti:** il certificato serve soprattutto per vendere o affittare, quindi non rappresenta tutte le case. Molte senza riscaldamento possono essere seconde case o case vuote, e una stufa può non risultare. Le descrizioni sono scritte a mano: chi scrive solo "impianto simulato" non è contato. Non misura la povertà energetica.
- **Riservatezza:** il comando non chiede indirizzi né particelle. Il file originale con i codici dei certificati resta in `work/fonti/`, fuori da Git.
- **Tempi:** la Regione risponde un Comune alla volta; servono uno o due minuti. Con `--file` si rifanno i conti sul file `raw/righe_impianti.json` già salvato, alla stessa data.
- **Licenza:** CC BY 4.0, Regione Piemonte.

## Reddito medio da lavoro dipendente (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti reddito-lavoro
```

Reddito da lavoro dipendente e assimilati diviso per le persone che lo dichiarano (`reddito_lavoro_dipendente`),
dallo stesso file MEF di `redditi-mef`, anno d'imposta 2024. Il reddito medio per contribuente mescola stipendi,
pensioni e altri redditi; questa voce guarda solo chi ha uno stipendio.

- **Natura del dato:** misura, dichiarazioni dei redditi. **Dettaglio:** Comune.
- **Numeratore e denominatore:** riportati nella tabella. Sotto 100 lavoratori dipendenti il valore è segnalato.
- **Comando separato:** una colonna in più in `redditi-mef` cambierebbe la tabella già approvata e toglierebbe dall'atlante le sue tre voci fino a una nuova conferma.
- **File già scaricato:** `--file` accetta lo ZIP salvato da `redditi-mef` nella cartella `raw`.
- **Verso di lettura (deciso il 29/12/2026):** `lower`. Si sovrappone in parte a `reddito_medio`.
- **Limiti:** euro lordi all'anno. Part-time e lavori di pochi mesi abbassano la media e la fonte non li distingue. Non misura la povertà energetica.
- **Licenza:** quella di `redditi-mef`.

## Famiglie di soli stranieri (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti famiglie-straniere
```

Quota di famiglie in cui tutti i componenti sono stranieri, sul totale delle famiglie al 31 dicembre
(`famiglie_soli_stranieri`), dal file "3 Famiglie" di
[ISTAT, A misura di Comune](https://www.istat.it/statistica-sperimentale/aggiornamento-degli-indicatori-del-sistema-informativo-a-misura-di-comune/).
Il comando legge l'anno più recente (2023 al 29/12/2026); `--anno` ne sceglie un altro.

- **A che cosa serve:** a scegliere lingue e canali per raggiungere le famiglie.
- **Natura del dato:** misura, Censimento permanente. **Dettaglio:** Comune.
- **Numeratore e denominatore:** la fonte pubblica la quota e il totale delle famiglie, non il numeratore. Sotto 100 famiglie il valore è segnalato.
- **Verso di lettura (deciso il 29/12/2026):** `contesto`, quindi non entra nei Segnali.
- **Limiti:** non dice nulla su reddito, casa, bollette o lingua parlata e non indica di per sé un disagio. Non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## Copertura della fibra (nell'atlante dal 29/12/2026)

```bash
uv run --locked epah fonti fibra
```

Quota delle celle della mappa AGCOM raggiunte dalla fibra fino a casa, FTTH (`copertura_fibra`), dal file
"13 Ricerca e innovazione" di
[ISTAT, A misura di Comune](https://www.istat.it/statistica-sperimentale/aggiornamento-degli-indicatori-del-sistema-informativo-a-misura-di-comune/).
Dove la fibra manca, servizi online e comunità energetiche possono essere più difficili da usare, e contano di più
sportelli e volantini.

- **Natura del dato:** stima, copertura calcolata per celle. **Dettaglio:** Comune.
- **Conta aree, non famiglie:** non dice quante case sono raggiunte né chi ha un abbonamento.
- **Numeratore e denominatore:** non pubblicati nella tavola.
- **Anni:** il comando legge il 2024. In molti Comuni il valore cambia di colpo dal 2023 al 2024, quindi gli anni non vanno confrontati.
- **Verso di lettura (deciso il 29/12/2026):** `contesto`, quindi non entra nei Segnali.
- **Limiti:** altre reti veloci, come la fibra fino all'armadio o il 5G, non sono contate. Non misura la povertà energetica.
- **Licenza:** CC BY 4.0, salvo diversa indicazione ([note legali ISTAT](https://www.istat.it/note-legali/)).

## File scaricati a metà

Se la connessione cade durante lo scarico, il comando si ferma con `BLOCKED` e la frase `file incompleto`,
senza lasciare file a metà né cartelle in `work/fonti/`. Basta rilanciarlo, oppure scaricare il file a mano
dove il comando lo permette. Il controllo confronta i byte ricevuti con quelli dichiarati dal server: se il
server non li dichiara, si vedono solo gli errori della connessione. Per `consumi-elettrici` un file già
scaricato ma guasto viene riscaricato da solo.

## Prossime fonti candidate

Griglie climatiche ARPA per H03/H04. Ciascuna in
una PR separata con lo stesso schema.
