# Nota per il gruppo di lavoro: decisioni aperte

Destinatari: gruppo di lavoro EPAH per i 27 Comuni di Sinergie in Canavese.
Stato di tutti gli output: `technical_draft_do_not_publish`. Questa nota non
approva nulla: elenca le decisioni ancora da prendere, le opzioni e la posizione
attuale dei documenti del repository ("default"). Dove i documenti non sono
concordi o non chiudono un punto, è segnalato con "da verificare".

Il software è alla versione v0.5.0 (solo sorgenti). Il lavoro sui dati reali
resta in fase di revisione.

---

## 1. Pubblicazione delle bozze tecniche su GitHub Pages

- **Decisione già presa:** il 3 dicembre 2026 il manutentore ha deciso che le bozze
  possono essere pubblicate solo tramite `epah sito prepara` → cartella `site/`.
  Ogni pagina mostra la barra "bozza tecnica", i percorsi del PC vengono rimossi e
  la cartella `riservato/` è esclusa.
- **Default attuale:** pubblicare solo l'ultima run riuscita, previa conferma del
  manutentore. Nessun agente o persona committa `site/` a mano.
- **Da decidere:** se il push va direttamente su `main` o tramite PR (da verificare);
  chi ha il permesso di push; chi conferma ogni pubblicazione.

## 2. Indicatori senza dati o con dati parziali

Dei 16 indicatori dell'atlante, il README indica quali cartelle servono. Lo stato
dei documenti:

| Indicatore | Stato nei documenti | Decisione necessaria |
| --- | --- | --- |
| H03/H04, gradi-giorno climatici | Rinviati (chiusura v0.5 del 26 novembre). Restano aperte D1 (griglia NWIOI: coordinate che differiscono di circa 0,0005°) e D2 (unità di Tmin/Tmax, non dichiarata). | Chi certifica l'unità e la maschera; se accettare una normalizzazione documentata. Il README chiama la fonte "griglie ARPA", il dossier "NWIOI": da verificare. |
| H05, APE residenziali F/G | Il README prevede l'anteprima da fonte aperta. Il dossier D3 chiede un export SIPEE comunale residenziale, con accesso autorizzato; la chiusura v0.5 lo rinvia. | Tenere l'anteprima con filtro residenziale non verificato, oppure aspettare l'export SIPEE. |
| Abitazioni non occupate da residenti | Anteprima (mapping A2/A3/A8, dati 2023). D4 chiede conferma di universo, data 31 dicembre 2023 e nomi dei Comuni. | Confermare il mapping. Il nome non significa case sfitte o seconde case. |
| H47, residenti 0–11 anni | Riprodotto dallo ZIP ufficiale con audit schema 2.0. Restano da verificare licenza e eventuali revisioni ISTAT. | Accettare l'artefatto come candidato; chi verifica la licenza. |
| H46 (disoccupazione) e H50 (istruzione) | Candidati con anteprima. Il dossier chiede revisione delle fonti e dei metodi. | Accettare come candidati o restare in attesa di revisione. |
| H28, frequenza del servizio bus | Non è tra i 16 indicatori del README. È una fonte candidata (orari/GTFS) non ancora acquisita. Il primo passo è `epah fonti fermate`, che conta le fermate (H27) ma non la frequenza. | Scegliere se aprire la fonte degli orari, con quali giorni, fasce e destinazioni. |
| Mobilità H26–H28 (JRC) | Pista collegata all'Osservatorio, ma l'accesso richiede EU Login. Nessun dato scaricato. | Chi richiede l'export autorizzato. |

**Regola comune:** un dato assente non vale zero. Gli indicatori mancanti restano
visibili come "non acquisito".

## 3. Questionario sulle famiglie

- **Stato:** non ci sono ancora dati di questionario. Il metodo richiede di fissare
  prima della raccolta: unità intervistata, periodo di richiamo, formulazione della
  domanda, campione, canale di reclutamento, copertura geografica, numero di
  eleggibili, contattati e rispondenti (documento metodologico v0.5).
- **Strumento:** lo strumento di raccolta non è scelto nei documenti (da verificare).
- **Consenso e trattamento:** i documenti prevedono solo aggregati autorizzati nel
  progetto, nessun dato personale nel repository, e la cartella `riservato/` per
  il materiale personale. Le modalità di consenso informato non sono descritte
  (da verificare con il titolare del trattamento).
- **Soppressione dei piccoli numeri:** per l'indicatore locale sull'accessibilità
  energetica le percentuali sono soppresse con meno di 10 rispondenti per Comune
  (documento dell'indicatore 15). Nelle anteprime ISTAT, le famiglie sotto 100 sono
  segnalate come denominatore piccolo. Non c'è ancora una regola unica per il
  questionario: da decidere.
- **Limite:** un'indagine di prossimità o con stakeholder descrive i partecipanti,
  non stima prevalenze comunali.

**Default attuale:** nessun questionario lanciato; solo aggregati autorizzati.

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
di export ai detentori dei dati; se serve un'approvazione dell'Unione Montana o
di EPAH prima di un uso istituzionale (il README lo indica; da verificare).

## 5. Cosa non si fa

Confermato da più documenti, da riconfermare con il gruppo:

- nessuna prevalenza comunale di povertà energetica presentata come fatto;
- nessuna graduatoria dei Comuni né punteggio composito;
- nessuna priorità di policy;
- nessuna conversione del valore nazionale in valori comunali;
- nessun indicatore "UTCI" ricondotto ad altri gradi-giorno senza una decisione
  documentata.

## 6. Prossimi passi proposti

1. Confermare la modalità di pubblicazione del sito (punto 1).
2. Decidere per H05 e abitazioni se tenere le anteprime o attendere le fonti complete.
3. Chiudere D1 e D2 con il detentore della griglia climatica (H03/H04).
4. Nominare il revisore metodologico e fissare il primo protocollo del questionario.
5. Decidere se aprire la fonte degli orari per H28.

Per il dettaglio tecnico: [decisioni scientifiche aperte](v0_4_scientific_decisions.md),
[metodologia v0.5](v0_5_methodology.md), [governance](governance.md) e
[guida operativa](guida_operativa_esperto_enercade.md).
