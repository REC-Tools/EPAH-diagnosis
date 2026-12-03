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
## Fermate autobus per Comune (H27, primo passo)

```powershell
uv run --locked epah fonti fermate
```

Scarica a pagine (5.000 per richiesta) il layer `ms:FermateGomma` del WFS
regionale [Anagrafica Fermate TPL](https://www.geoportale.piemonte.it/geonetwork/srv/api/records/r_piemon:72d214c2-0e4d-4598-bc2f-54ccacf08919),
conserva ogni pagina in `raw/` e conta per Comune le fermate distinte
(`codice_fermata`) e i nodi (`codice_nodo`), usando `codice_istat_comune`.
Se la paginazione non termina o il servizio risponde con un errore il comando
si ferma. Uno zero significa nessuna fermata nel registro regionale, non
assenza di ogni servizio. La quota di popolazione oltre 1 km da una fermata
richiede le sezioni di censimento e sarà un passo successivo; anche le corse
medie giornaliere per nodo (WFS `wfs_tpl_indicatori`) sono una fonte candidata
per la frequenza (H28). Nella [dashboard per Comune](v0_4_municipal_dashboard.md)
il conteggio compare tra le anteprime.

## Prossime fonti candidate

Distanza di 1 km dalle fermate con le sezioni di censimento (H27), corse medie
per nodo (H28), griglie climatiche ARPA per H03/H04. Ciascuna in
una PR separata con lo stesso schema.
