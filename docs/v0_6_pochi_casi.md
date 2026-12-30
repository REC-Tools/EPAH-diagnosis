# Regola "pochi casi" (v0.6.1)

**A chi serve:** a chi legge o cita un valore dell'atlante dei 27 Comuni e a chi aggiunge un indicatore.

Con pochi casi basta una persona o un certificato in più per spostare molto una percentuale.
Un valore che poggia su **meno di 100 casi** (residenti, famiglie, contribuenti, pensionati,
abitazioni, edifici, certificati APE) porta un avviso. Per i gruppi termici la soglia è **20**.

L'avviso **non toglie il valore e non cambia i segnali**. Compare, con il numero di casi, nelle
schede PDF, nell'atlante, nella Dashboard per Comune, nel CSV delle osservazioni e nella pagina Segnali.

## Indicatori controllati

| Indicatore | Casi contati | Da dove viene il numero |
|---|---|---|
| Residenti con 65 anni e più | residenti | `data/verification_matrix.csv` |
| Contribuenti con reddito fino a 15.000 € | contribuenti | `data/indicators/income_vulnerability_2024.csv` |
| Edifici residenziali precedenti al 1981 | edifici residenziali | `data/indicators/building_stock_2011.csv` |
| H46 | persone nella forza lavoro (stima ISTAT) | anteprima H46 |
| H47 | residenti | anteprima H47 |
| H50 | residenti tra 25 e 64 anni | anteprima H50 |
| H05, APE_A | certificati APE validi | denominatore della fonte |
| ape_senza_riscaldamento, ape_solare | certificati APE validi | anteprima |
| ADD-HOUSING-01 | abitazioni | denominatore della fonte |
| CIT01, CIT02, CIT03 | gruppi termici (soglia 20) | anteprima |
| H27, quota_80_piu, fuori_centro | residenti | anteprima |
| H32_1, quota_affitto, pm10_legna_famiglia, famiglie_monogenitore, famiglie_soli_stranieri | famiglie | anteprima |
| reddito_medio, quota_reddito_pensione | contribuenti | anteprima |
| pensione_media | pensionati | anteprima |
| reddito_lavoro_dipendente | lavoratori dipendenti | anteprima |
| abitazioni_edificio_singolo | abitazioni | anteprima |
| lavoro_fuori_comune | persone che si spostano per lavoro | anteprima |

I numeri di `data/` si usano solo se la quota del file coincide con il valore dell'atlante.

## Indicatori senza un denominatore da controllare

Non sono quote o medie di casi contati, quindi non ricevono l'avviso: heating_degree_days,
mean_altitude, dea_accessibility, upper_secondary_accessibility, rail_accessibility,
snai_classification, H03, H04, ondate_calore, stress_caldo, stress_freddo, ATA, ADA, degurba, H28, H12,
copertura_fibra.

Per auto_sotto_euro4 e occupati_20_64 la fonte pubblica solo la percentuale: l'avviso non è possibile, anche se nei
Comuni piccoli il valore può cambiare molto con pochi casi.

## Dove si applica

La regola sta in `src/epah_diagnosis/pochi_casi_v0_6.py` e agisce quando si costruisce l'atlante.
Le tabelle in `work/fonti/` non cambiano, quindi le impronte registrate all'approvazione restano
valide. La tabella dei redditi scrive ancora "meno di 50 pensionati": l'atlante la porta a 100.
Per vedere gli avvisi serve una nuova run (`epah aggiorna` o `epah outputs run`).
