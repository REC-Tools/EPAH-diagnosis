# Segnali per scegliere i Comuni del questionario

Pagina `atlas/segnali.html` (con `atlas/segnali.json`), scritta insieme alla pagina
Decisioni quando si genera la Dashboard per Comune (`epah dashboard comuni`,
`epah aggiorna`) e pubblicata con `epah sito prepara`.

**A chi serve:** al gruppo di lavoro che sceglie i Comuni da cui partire con il
questionario alle famiglie (Task 4 del piano di lavoro).

## Metodo

- Si usano solo gli indicatori dell'atlante con verso definito nel catalogo
  (`config/indicators.json`, `interpretation_direction` = `higher`): per questi un
  valore più alto è il lato meno favorevole.
- Per ciascuno, un Comune ha un **segnale** se il suo valore è nel quarto meno
  favorevole dei Comuni con un valore: pari o superiore al terzo quartile
  (`statistics.quantiles`, metodo `inclusive`). Con valori uguali il segnale può
  riguardare più di un quarto dei Comuni.
- La tabella elenca i 27 Comuni per codice ISTAT, una colonna per indicatore.
  I segnali **non si sommano, non si contano e non formano una graduatoria**.
- Gli indicatori contestuali o senza verso nel catalogo sono elencati come non usati.
  Un valore mancante è scritto "dato mancante", mai zero.

La scelta dei Comuni spetta all'Unione Montana. Gli indicatori descrivono il
territorio, non misurano la povertà energetica delle famiglie. Lo stato resta
`technical_draft_do_not_publish`.

## Limiti

- Indicatori senza verso nel catalogo (per esempio H05, H46, H47, H50) restano fuori
  finché il verso non è deciso: questa pagina non lo sceglie.
- Serie numericamente identiche nell'atlante (scuola superiore e ferrovia) mostrano
  lo stesso segnale in due colonne: la pagina lo dichiara.

## Convalide degli enti

Le pagine Segnali e Decisioni mostrano il riquadro "Convalide degli enti", letto dal
registro pubblico `docs/v0_5_convalide_enti.json`. Nel registro vanno solo le convalide
che gli enti hanno autorizzato a citare in pubblico: ente, data, oggetto e dove è
conservata l'evidenza scritta (documentazione interna, mai nella repo). Una convalida
non cambia lo stato delle uscite, che restano bozze tecniche.
