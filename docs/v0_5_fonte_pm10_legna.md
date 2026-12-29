# PM10 da riscaldamento a legna, per famiglia (IREA)

Destinatari: esperto EPAH, Enercade e manutentore. Il comando stima, per ciascuno dei 27 Comuni,
quanti kg di PM10 all'anno vengono dal riscaldamento a legna per ogni famiglia residente. Aiuta a
vedere dove la legna pesa di più, spesso dove manca la rete del gas.

```powershell
uv run --locked epah fonti istat-famiglie    # serve prima: dà il numero di famiglie
uv run --locked epah fonti pm10-legna
uv run --locked epah fonti pm10-legna --anno 2015
```

L'uscita va in `work/fonti/pm10-legna-AAAAMMGG-HHMMSS/` (esclusa da Git), stato
`technical_draft_do_not_publish`.

| Voce | Contenuto |
| --- | --- |
| Fonte | Inventario regionale delle emissioni IREA, [servizio Arpa Piemonte](https://webgis.arpa.piemonte.it/server/rest/services/aria/aria_irea_anni/MapServer/0), campo `p2l` (tonnellate all'anno) |
| Anni | 2010, 2013, 2015 e 2019; predefinito il più recente |
| Formula | tonnellate × 1000 / famiglie residenti ISTAT |
| Anno delle famiglie | il più vicino alle emissioni fra quelli completi: 2020 per il 2019, perché la serie ISTAT letta parte dal 2020. Per gli anni precedenti la distanza cresce |
| Voce di anteprima | `pm10_legna_famiglia`, in kg per famiglia |
| Controlli | si ferma con risposte incomplete, righe doppie o valori negativi |
| Dati mancanti | un Comune assente dalla fonte resta vuoto, mai zero. Lo zero della fonte resta zero |
| Licenza | CC BY 4.0, dalla [scheda su dati.gov.it](https://www.dati.gov.it/) "Arpa Piemonte - Emissioni in atmosfera IREA dal 2010" |

## Limiti

- Sono **emissioni stimate** da un inventario, non misure della qualità dell'aria. Fra Comuni vicini le
  differenze possono dipendere dal metodo di stima.
- Riguarda **solo la legna**: il servizio non dà il PM10 degli altri combustibili domestici, quindi da
  qui non si ricava la quota sul riscaldamento totale.
- Il denominatore conta le famiglie **residenti**. Con molte seconde case il valore può risultare più alto.
- Sotto 100 famiglie il valore è segnalato come poco stabile (soglia provvisoria).
- Usare legna non è di per sé povertà energetica. Nessuna graduatoria, nessun punteggio.

## Stato

Nell'atlante dal 29 dicembre 2026, verso `contesto` (decisione del manutentore, registrata in
`v0_5_decisioni_indicatori.json`): un valore alto non è un segnale sfavorevole. Provato lo stesso giorno sul
servizio reale: copertura 27/27.
