# Nota per il gruppo di lavoro: decisioni aperte

Destinatari: gruppo di lavoro EPAH per i 27 Comuni di Sinergie in Canavese.
Stato di tutti gli output: `technical_draft_do_not_publish`. Questa nota non
approva nulla: elenca le decisioni ancora da prendere e la posizione attuale dei
documenti del repository ("default").

Il software è alla versione v0.6.1 (solo sorgenti). Il lavoro sui dati reali
resta in fase di revisione.

---

## 1. Criteri per la pagina hotspot

I criteri spettano all'Unione Montana. La pagina resta in attesa finché non sono
definiti.

- **Da decidere:** quali criteri usare. Non possono essere un punteggio composito,
  una graduatoria dei Comuni o una prevalenza di povertà energetica (punto 5).

## 2. Indicatori con questioni aperte

L'atlante contiene i 16 indicatori del nucleo più quelli da fonti aperte approvati
per l'atlante ([regole](v0_5_atlante_integrativi.md)). La tabella riporta le
questioni principali; i limiti delle fonti aperte sono nel
[registro delle decisioni](v0_5_decisioni_indicatori.md).

| Indicatore | Stato nei documenti | Decisione necessaria |
| --- | --- | --- |
| H03/H04, gradi-giorno climatici | Il programma accetta lo scarto di arrotondamento della griglia NWIOI (fino a 0,0005°) e legge i kelvin dai codici GRIB del file ([metodo](v0_5_fonti_online.md)). La quota della cella non rappresenta quella del Comune. | Revisione del metodo e dei limiti; chiudere i quesiti D1 (griglia) e D2 (unità) del [dossier](v0_4_scientific_decisions.md) (che descrive lo stato precedente a questo adattamento). |
| H05, APE residenziali F/G | 27 Comuni su 27 dalle fotografie scaricate dal 30/12/2026; prima Levone e Locana erano "dato mancante" per tre codici catastali sbagliati nella fonte. Il dossier D3 chiede un export SIPEE comunale residenziale, con accesso autorizzato. | Decidere se l'export SIPEE serve ancora: Levone e Locana ora hanno il dato aperto. |
| Abitazioni non occupate da residenti | Mapping A2/A3/A8, dati 2023. D4 chiede conferma di universo, data 31 dicembre 2023 e nomi dei Comuni. | Confermare il mapping. Il nome non significa case sfitte o seconde case. |
| H47, residenti 0–11 anni | Riprodotto dallo ZIP ufficiale con audit schema 2.0. Restano da verificare licenza e eventuali revisioni ISTAT. | Chi verifica la licenza. |
| H46 (disoccupazione) e H50 (istruzione) | Il dossier chiede revisione delle fonti e dei metodi. | Chi fa la revisione. |
| Dati JRC sulla mobilità (H26–H28) | Pista complementare collegata all'Osservatorio, ma l'accesso richiede EU Login. Nessun dato scaricato. | Se servono; in quel caso, chi richiede l'export autorizzato. |

**Regola comune:** un dato assente non vale zero. Gli indicatori mancanti restano
visibili come "non acquisito".

## 3. Questionario sulle famiglie

- **Stato:** non ci sono ancora dati di questionario. Il metodo richiede di fissare
  prima della raccolta: unità intervistata, periodo di richiamo, formulazione della
  domanda, campione, canale di reclutamento, copertura geografica, numero di
  eleggibili, contattati e rispondenti (documento metodologico v0.5).
- **Già fissato:** lo strumento è KoboToolbox, sul server UE. Si fa un solo conteggio, a raccolta
  chiusa, con le celle sotto 5 risposte nascoste; un Comune con meno di 10 risposte risulta "campione insufficiente"
  ([regole complete](v0_5_questionario.md)). Le risposte riga per riga restano in `riservato/`.
- **Da decidere:** testi delle domande e fasce, da validare prima di costruire il modulo;
  unità, periodo, campione e canale di reclutamento.
- **Dati personali:** si seguono le [note GDPR del questionario](v0_5_questionario.md).
- **Limite:** un'indagine di prossimità o con stakeholder descrive i partecipanti,
  non stima prevalenze comunali.

**Default attuale:** solo aggregati autorizzati.

## 4. Percorso di validazione prima di qualunque uso istituzionale

I documenti distinguono tre stati, da non confondere:

1. **Dato acquisito:** esiste un valore, non ancora verificato.
2. **Dato validato:** il valore per Comune, indicatore e periodo ha superato i controlli.
3. **Indicatore metodologicamente approvato:** definizione, interpretazione e limiti
   sono stati riesaminati da una persona.

Oggi le nove voci di base sono classificate come sperimentali. CI verde non è
approvazione scientifica.

**Percorso proposto dai documenti:** verifica della fonte (originale, licenza,
versione) → controllo indipendente dei numeri (replay) → revisione del metodo da
parte del revisore metodologico (esperto EPAH/progetto) → registrazione della
decisione con data, responsabile e hash in una ricevuta nuova.

**Da decidere:** chi è il revisore metodologico nominato; chi riceve la richiesta
di export ai detentori dei dati.

**Già deciso (21 dicembre 2026):** le Unioni Montane approvano la piattaforma con
delibera di Giunta e delegano CERS FERVORES; dopo le deleghe, CERS FERVORES la
approva in via definitiva con un atto del proprio organo amministrativo. Percorso:
[enti del progetto](v0_6_enti_progetto.md).

**Pubblicazione delle bozze:** `site/` si prepara solo con `epah sito prepara` e la
pubblica il manutentore ([istruzioni](v0_5_github_pages.md)).

## 5. Cosa non si fa

Regole già fissate nei documenti:

- nessuna prevalenza comunale di povertà energetica presentata come fatto;
- nessuna graduatoria dei Comuni né punteggio composito;
- nessuna priorità di policy;
- nessuna conversione del valore nazionale in valori comunali;
- nessun indicatore "UTCI" ricondotto ad altri gradi-giorno senza una decisione
  documentata.

## 6. Prossimi passi proposti

1. Definire i criteri della pagina hotspot (Unione Montana).
2. Decidere se l'export SIPEE per H05 serve ancora e confermare il
   mapping delle abitazioni.
3. Chiudere D1 e D2 e la revisione del metodo per H03/H04.
4. Nominare il revisore metodologico.
5. Validare i testi del questionario.

Per il dettaglio tecnico: [decisioni scientifiche aperte](v0_4_scientific_decisions.md),
[metodologia v0.5](v0_5_methodology.md), [governance](governance.md) e
[guida operativa](guida_operativa_esperto_enercade.md).
