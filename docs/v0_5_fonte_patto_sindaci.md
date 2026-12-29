# Patto dei Sindaci: firmatari, piani d'azione e misure dichiarate

Destinatari: esperto EPAH ed Enercade. Il comando aiuta a raccogliere **a mano**,
Comune per Comune, ciò che il sito pubblico del Patto dei Sindaci (Covenant of
Mayors) mostra sui 27 Comuni, e a trasformarlo in un'anteprima per la Dashboard
per Comune. Non scarica nulla: il sito non offre un'esportazione CSV verificata.
Stato sempre `technical_draft_do_not_publish`; nessun punteggio, nessuna classifica.

## Comandi

```powershell
uv run --locked epah fonti patto-sindaci modello
uv run --locked epah fonti patto-sindaci controlla work/dati-reali/patto-sindaci/patto_sindaci_27_comuni.csv
uv run --locked epah fonti patto-sindaci work/dati-reali/patto-sindaci/patto_sindaci_27_comuni.csv
```

1. `modello` crea `work/dati-reali/patto-sindaci/patto_sindaci_27_comuni.csv`
   con i 27 Comuni e `firmatario=da_verificare`. Se il file esiste già non lo tocca.
2. `controlla FILE` elenca gli errori riga per riga (numero di riga come nell'editor)
   e gli avvisi: 27 righe, codici ISTAT, valori ammessi, date `AAAA-MM-GG` non
   future, `url_fonte` e `data_verifica` obbligatori se `firmatario=si`, nessun
   dettaglio compilato se il Comune non è confermato firmatario, nessun segnaposto
   (`?`, `n.d.`, `TODO`…). Accetta anche il CSV salvato da Excel con `;`.
3. `FILE` crea `work/fonti/patto-sindaci-<data>/` con `patto_sindaci_per_comune.csv`,
   `manifest.json` (origine `file_locale`) e una copia del file in `raw/` con SHA-256.

## Colonne del modello

| Colonna | Valori |
| --- | --- |
| `firmatario` | `si`, `no`, `da_verificare` |
| `aderisce_tramite` | nome dell'Unione o Comunità montana, se la scheda è dell'aggregazione |
| `id_scheda_firmatario` | il numero in fondo a `https://eu-mayors.ec.europa.eu/en/signatory/<numero>` |
| `anno_adesione` | "Committed since AAAA" nella scheda (facoltativo) |
| `impegno` | `2020`, `2030`, `2050` (più valori separati da `;`) |
| `data_piano_azione` | "Approval date" del piano nella scheda, o "Action Plan submission date" nell'elenco |
| `data_ultimo_monitoraggio` | "Monitoring latest Action Plan" nell'elenco, se presente |
| `misure_poverta_energetica` | `si`, `no`, `non_indicato` |
| `descrizione_misure` | breve (max 300 caratteri), solo se `si` |
| `url_fonte`, `data_verifica` | pagina consultata e giorno del controllo |
| `note` | testo libero (facoltativo) |

## Voci dell'anteprima

| Id | Etichetta | Valore |
| --- | --- | --- |
| PS01 | Firmatario del Patto dei Sindaci | Sì / No / Da verificare, con impegno e aggregazione |
| PS02 | Piano d'azione (PAESC/PAES) consegnato | data, oppure "non risulta" |
| PS03 | Misure contro la povertà energetica dichiarate | Sì / No / Non indicato, con breve descrizione |

## Fonte e indicatore EPAH

- Elenco dei firmatari: <https://eu-mayors.ec.europa.eu/en/signatories> (filtro Paese "Italy"). Il codice
  della pagina contiene l'elenco completo con il codice ISTAT (`lau_code`): un Comune assente da lì non è
  firmatario. Le schede singole vanno aperte con calma, perché il sito limita le richieste ravvicinate.
- Linee guida di rendicontazione sulla povertà energetica (gennaio 2025):
  <https://eu-mayors.ec.europa.eu/sites/default/files/2025-01/Covenant-reporting-guidelines-energy%20poverty-2025-EN.pdf>.
- Indicatore EPAH Handbook 1, tabella 5 (Policy and regulatory framework):
  "Existence of energy poverty strategy / specific measures related to energy poverty".
  PS01 e PS02 lo **descrivono** solo in parte (aderire o avere un PAESC non è una
  strategia contro la povertà energetica); PS03 lo **approssima** con quanto il
  firmatario dichiara.

## Limiti

- Dati dichiarati dal firmatario in MyCovenant, non verificati sul territorio;
  la scheda mostra quando sono stati inviati l'ultima volta.
- Il pilastro povertà energetica delle linee guida 2025 è in gran parte facoltativo:
  "Non indicato" non vuol dire "No".
- Con un'adesione tramite aggregazione impegni e piano possono riguardare l'insieme
  dei Comuni: la voce è segnalata e la nota lo dice.
- `da_verificare` resta dato mancante, mai "No". Raccolta di una sola persona:
  serve un secondo controllo a campione prima di qualsiasi uso.

## Prima volta sul PC

Verificare su due o tre schede reali che le etichette citate sopra ("Approval date",
"Committed since", tag "Energy Poverty" sulle azioni) siano ancora quelle; se il
sito cambia, aggiornare questa pagina prima di compilare il resto.
