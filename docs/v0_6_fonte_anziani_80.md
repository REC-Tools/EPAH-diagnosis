# Residenti con 80 anni e più per Comune (ISTAT POSAS)

Destinatari: esperto EPAH, Enercade e manutentore. Il comando registra per
ciascuno dei 27 Comuni la quota di residenti con 80 anni compiuti o più. Uscita
in `work/fonti/anziani-80-AAAAMMGG-HHMMSS/` (esclusa da Git), stato
`technical_draft_do_not_publish`. Convenzioni comuni in
[Aggiungere una fonte](v0_5_fonti_nuove.md). Proposta nata dalla issue
"Proposte di nuovi indicatori (weekend 12/12)".

```powershell
uv run --locked epah fonti anziani-80                              # scarica POSAS 2026
uv run --locked epah fonti anziani-80 --file POSAS_2026_it_Comuni.zip
uv run --locked epah fonti anziani-80 --file posas.csv --anno 2026
```

| Voce | Contenuto |
| --- | --- |
| Fonte | ISTAT, popolazione residente per età singola e Comune (POSAS), lo stesso file che legge `istat_posas.py` per le quote 65+ e 0–11 (H47) |
| Anno | 2026 (stima provvisoria ISTAT, riferimento 1° gennaio); `--anno` e `--url` per altri file, l'anno si legge anche dal nome `POSAS_AAAA…` |
| Formula | residenti con età ≥ 80 / somma dei residenti di tutte le età, per Comune; la riga età 999 (totale) è esclusa dalle somme |
| Voce di anteprima | `quota_80_piu`: quota in %, dettaglio "N su M residenti al 1° gennaio AAAA" |
| Colonne macchina | `residenti_80_piu`, `popolazione_totale`, `quota_80_piu_pct`, `denominatore_piccolo`, `nome_fonte` |
| Controlli | codice a 6 cifre confrontato con i 27 Comuni; somma delle età confrontata con la riga 999 (se diverge la voce è segnalata); righe duplicate per la stessa età fermano il comando (raddoppierebbero i residenti) |
| Dati mancanti | un Comune assente dal file ha valore vuoto e segnalato, mai zero |
| Licenza | riutilizzo citando la fonte ISTAT: verificare le note legali dell'anno scaricato |

## Cosa misura e cosa no

I grandi anziani passano più tempo in casa e sono più sensibili al freddo: la
quota 80+ affina la quota 65+ già nell'atlante. È un **descrittore demografico**:
non misura reddito, qualità dell'abitazione o povertà energetica e si
sovrappone fortemente a `population_65_plus`. Sotto 100 residenti
(`SMALL_POPULATION`, soglia provvisoria da confermare) la quota cambia di molto
con poche persone e la voce è segnalata. Nessuna graduatoria, nessun punteggio.

## Stato e passi successivi

- Il comando è un'anteprima: **non** è nell'atlante né in `config/`.
- Prima dell'uso servono una esecuzione sul file reale sul PC del manutentore
  (il formato è stato ricostruito dal lettore POSAS esistente, non verificato in
  rete da chi ha scritto il comando) e la decisione dell'Unione Montana
  (`epah decisioni approva anziani-80`, verso di lettura proposto `higher`),
  poi i passi di [Aggiungere un indicatore all'atlante](v0_6_aggiungere_indicatore.md).
