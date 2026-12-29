# Natura del dato e dettaglio territoriale (v0.6.1)

**A chi serve:** a chi scrive un report e deve sapere quali valori dell'atlante si possono confrontare.

Ogni indicatore di `config/atlas_indicators.json` dichiara due campi, `natura` e `dettaglio`.
Si leggono nell'atlante, nella pagina "Fonti e limiti" delle schede PDF, in `observations.csv`
(`data_nature`, `spatial_detail`) e nei [valori citabili](v0_6_valori_citabili.md).

| Natura | Significato |
|---|---|
| misura | conteggio o rilevazione da registri, censimenti o dichiarazioni |
| stima | valore ottenuto con un modello, un calcolo o un'indagine; anche i conteggi ISTAT con decimali |
| proiezione | valore futuro previsto da un modello |
| norma | valore fissato da una legge |
| elenco amministrativo | classe o presenza in un elenco di un ente |

Il **dettaglio** è il livello più fine a cui la fonte dà il dato: Comune, sezione di censimento,
cella di griglia o punto. Il valore mostrato è sempre riferito al Comune.

## Come usarli in un report

- Non confrontare una proiezione con una misura come se fossero due anni della stessa serie.
- Con le celle di griglia più Comuni hanno lo stesso numero: la scheda dice quanti sono i valori
  diversi. Una differenza fra Comuni vicini può mancare solo perché la fonte non la vede.
- Una misura è un conteggio, non una prova di qualità: valgono i limiti della fonte.

## Classificazione

| Indicatore | Natura | Dettaglio | Perché |
|---|---|---|---|
| Residenti con 65 anni e più (`population_65_plus`) | misura | Comune | conteggio ISTAT POSAS |
| Contribuenti con reddito fino a 15.000 € (`income_vulnerability`) | misura | Comune | dichiarazioni IRPEF |
| Edifici residenziali precedenti al 1981 (`old_building_stock`) | misura | sezione di censimento | conteggi del censimento 2011 per sezione |
| Gradi-giorno normativi DPR 412 (`heating_degree_days`) | norma | Comune | valore fissato dal DPR 412/1993 |
| Altitudine media comunale (`mean_altitude`) | misura | Comune | quota calcolata da ISTAT sul territorio |
| Tempo stradale verso DEA I/II (`dea_accessibility`) | stima | Comune | tempi di un modello stradale |
| Tempo stradale verso scuola superiore (`upper_secondary_accessibility`) | stima | Comune | tempi di un modello stradale |
| Tempo stradale verso ferrovia (`rail_accessibility`) | stima | Comune | tempi di un modello stradale |
| Classe SNAI 2020 (`snai_classification`) | elenco amministrativo | Comune | classificazione della strategia Aree interne |
| Residenti 0–11 anni (`H47`) | misura | Comune | conteggio ISTAT POSAS |
| Adulti 25–64 senza licenza media (`H50`) | misura | Comune | Censimento permanente, conteggi interi |
| Disoccupati sulle forze di lavoro 15+ (`H46`) | stima | Comune | Censimento permanente, stime con decimali |
| HDD climatici stimati 2025 (`H03`) | stima | cella di griglia | temperature ARPA interpolate su griglia di 0,125° |
| CDD climatici annui stimati 2025 (`H04`) | stima | cella di griglia | temperature ARPA interpolate su griglia di 0,125° |
| APE residenziali validi in classe F/G (`H05`) | misura | Comune | conteggio dei certificati registrati |
| Abitazioni non occupate da residenti (`ADD-HOUSING-01`) | misura | sezione di censimento | Censimento permanente, conteggi per sezione |
| APE residenziali validi in classe A4–A1 (migliori di B) (`APE_A`) | misura | Comune | conteggio dei certificati registrati |
| Gruppi termici a gasolio o GPL (`CIT01`) | misura | Comune | conteggio del catasto impianti |
| Gruppi termici a combustibili solidi (`CIT02`) | misura | Comune | conteggio del catasto impianti |
| Gruppi termici con almeno 20 anni (`CIT03`) | misura | Comune | conteggio del catasto impianti |
| Giorni di ondata di calore all'anno (proiezione) (`ondate_calore`) | proiezione | cella di griglia | modelli climatici, griglia di 0,1° |
| Comune ad alta tensione abitativa (CIPE 2003) (`ATA`) | elenco amministrativo | Comune | elenco CIPE |
| Classe di disagio abitativo (DGR 2019) (`ADA`) | elenco amministrativo | Comune | classe della DGR regionale |
| Grado di urbanizzazione (DEGURBA, Eurostat) (`degurba`) | elenco amministrativo | Comune | classe Eurostat |
| Corse di autobus all'ora in un giorno feriale (06:00-20:00) (`H28`) | misura | punto | orario programmato, corse alle fermate |
| Rete gas nel Comune (fonte regionale) (`H12`) | elenco amministrativo | Comune | dichiarazione nella fonte regionale |
| Residenti oltre 1 km da una fermata autobus (`H27`) | stima | sezione di censimento | distanza calcolata dal punto della sezione |
| Famiglie di una sola persona (`H32_1`) | misura | Comune | Censimento permanente |
| Reddito complessivo medio per contribuente (`reddito_medio`) | misura | Comune | dichiarazioni IRPEF |
| Quota del reddito complessivo da pensioni (`quota_reddito_pensione`) | misura | Comune | dichiarazioni IRPEF |
| Residenti con 80 anni e più (`quota_80_piu`) | misura | Comune | conteggio ISTAT POSAS |
| Famiglie in affitto (2021) (`quota_affitto`) | stima | Comune | Censimento permanente, stime con decimali |
| Reddito medio da pensione (`pensione_media`) | misura | Comune | dichiarazioni IRPEF |
| Residenti fuori dai centri abitati (`fuori_centro`) | misura | sezione di censimento | residenti del censimento 2021 per sezione |
| PM10 da riscaldamento a legna, per famiglia (`pm10_legna_famiglia`) | stima | Comune | inventario delle emissioni da modello |
| Auto sotto la classe Euro 4 (`auto_sotto_euro4`) | misura | Comune | registro ACI |
| Famiglie con un solo genitore (2021) (`famiglie_monogenitore`) | misura | Comune | Censimento permanente |
| Abitazioni in edifici con un solo alloggio (2021) (`abitazioni_edificio_singolo`) | stima | Comune | Censimento permanente, stime con decimali |
| Occupati tra 20 e 64 anni (`occupati_20_64`) | stima | Comune | elaborazione ISTAT sul Censimento permanente |
| Giorni di stress da caldo (UTCI oltre 26 °C) (`stress_caldo`) | stima | cella di griglia | rianalisi meteorologica, griglia di 0,25° |
| Giorni di stress da freddo (UTCI sotto 9 °C) (`stress_freddo`) | stima | cella di griglia | rianalisi meteorologica, griglia di 0,25° |
| Chi lavora fuori Comune, fra i pendolari per lavoro (2019) (`lavoro_fuori_comune`) | misura | Comune | conteggio del Censimento permanente |
| Case certificate senza impianto di riscaldamento (`ape_senza_riscaldamento`) | misura | Comune | conteggio dei certificati registrati |
| Case certificate con fotovoltaico o solare termico (`ape_solare`) | misura | Comune | conteggio dei certificati registrati |
| Reddito medio da lavoro dipendente (`reddito_lavoro_dipendente`) | misura | Comune | dichiarazioni IRPEF |
| Famiglie di soli stranieri (`famiglie_soli_stranieri`) | misura | Comune | Censimento permanente |
| Copertura della fibra FTTH (`copertura_fibra`) | stima | Comune | copertura della rete calcolata per celle della mappa AGCOM |

Senza i due campi, o con un valore non ammesso, il registro non si carica e la run si ferma.
Cambiare una riga è una decisione del manutentore: si aggiornano insieme registro e tabella.
