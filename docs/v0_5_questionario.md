# Questionario famiglie: raccolta locale e conteggi aggregati

Destinatari: l'esperto EPAH ed Enercade, che raccoglieranno risposte delle famiglie
con un modulo online e le elaboreranno sul proprio computer. Il modulo si costruisce a
parte: qui c'è lo schema, il controllo dei dati esportati e i conteggi aggregati.
**Bozza tecnica, non pubblicare.**

**Strumento del questionario:** KoboToolbox, sul server UE (`eu.kobotoolbox.org`), decisione del
22 dicembre 2026. Sostituisce EUSurvey, scelto il 10 dicembre: dal 30 giugno 2026 chi non lavora
in un'istituzione UE non può più [creare indagini su EUSurvey](https://github.com/EUSurvey/EUSURVEY/issues/605).
`epah questionario controlla` legge il CSV esportato da KoboToolbox così com'è; i file con le sole
colonne dello schema, per esempio da Google Forms, restano accettati.

> [!IMPORTANT]
> I conteggi sono **descrittivi**: contano le risposte di un campione auto-selezionato.
> Non sono stime di prevalenza della povertà energetica, né graduatorie o punteggi dei Comuni.

## 1. Lo schema

Schema versionato: `src/epah_diagnosis/questionnaire/schema_v0_1.json`. Ogni domanda ha
identificativo, testo italiano, tipo, valori ammessi, obbligatorietà e un flag "sensibile".
Sezioni: abitazione (tipo, periodo, superficie, riscaldamento e combustibile, isolamento),
comfort termico (caldo e fresco, impostazione EU-SILC), arretrati sulle bollette, fascia di
spesa energetica, composizione della famiglia (fasce, presenza di ≥65 e 0–11 anni), reddito
(facoltativo) e consenso. Non esistono campi liberi: niente nome, indirizzo, telefono, e-mail.
Il Comune è il codice ISTAT a 6 cifre di `data/municipalities.csv`.

I testi delle domande e le fasce sono una proposta tecnica: vanno validati dal gruppo di
lavoro prima di costruire il modulo.

## 2. Preparare il modulo e l'esportazione

```powershell
uv run --locked epah questionario modulo --prova
```

Scrive in `work/dati-reali/riservato/questionario/` il modulo Excel (XLSForm) da importare in
KoboToolbox, con testi e codici presi dallo schema. Con `--prova` il titolo e la prima riga
avvisano di usare risposte inventate. Senza `--prova` manca l'avviso: non usarlo con le famiglie
finché il gruppo di lavoro non ha validato i testi e il titolare del trattamento non ha fornito
l'informativa (art. 13 GDPR), da mostrare prima del consenso. Non sovrascrive file esistenti.
`epah questionario modello` scrive invece un CSV vuoto e il codebook dei codici.

In KoboToolbox:

1. usare un account sul **server UE** (`eu.kobotoolbox.org`): i progetti non si spostano da un
   server all'altro;
2. **NEW → Upload an XLSForm**, poi controllare l'anteprima e pubblicare con **Deploy**. Non cambiare
   testi e codici nel sito: vanno cambiati nello schema, rigenerando il modulo. Per la raccolta vera
   creare un **progetto nuovo**, senza riusare quello di prova: l'export unisce tutte le versioni;
3. per far rispondere senza account attivare **Allow submissions to this form without a username
   and password**. Non aggiungere domande su nome, recapiti o dispositivo: il controllo le blocca;
4. il consenso è obbligatorio e ha una sola risposta: chi non acconsente non può inviare;
5. esportare da **DATA → Downloads** in **CSV** e salvare il file direttamente in
   `work/dati-reali/riservato/questionario/`. Vanno bene sia le etichette (scelta predefinita) sia i
   codici ("Question & choice names" o "XML values and headers").

Con altri strumenti le colonne devono chiamarsi come nel codebook e contenere i codici, più una
colonna `response_id` con un codice casuale per riga, mai con e-mail o nomi. La colonna di data e ora
di Google Forms ("Informazioni cronologiche" o "Timestamp") è accettata e ignorata. Ogni altra
colonna blocca il controllo.

## 3. Controllare, poi aggregare

```powershell
uv run --locked epah questionario controlla work\dati-reali\riservato\questionario\export.csv
uv run --locked epah questionario aggrega  work\dati-reali\riservato\questionario\export.csv
```

`controlla` è di sola lettura e verifica: intestazioni e schema, valori ammessi, codici ISTAT,
consenso "yes" in ogni riga, identificativi duplicati, colonne non previste. Una colonna che
somiglia a nome, e-mail, telefono, indirizzo o codice fiscale, o una cella con forma di e-mail,
telefono o codice fiscale, dà **BLOCKED**. Le colonne di servizio di KoboToolbox (identificativo, data,
stato, versione, account) sono riconosciute e scartate; `_uuid` diventa `response_id`. Le risposte segnate in KoboToolbox come non approvate o in sospeso
(*Not approved*, *On hold*) sono escluse e contate. Un export del modulo di prova è segnalato: i suoi
conteggi finiscono in una cartella `PROVA-…`, con `test_data: true` nel manifest. I messaggi indicano riga e colonna, mai il contenuto
delle celle. Con `--json` l'esito è leggibile da altri strumenti.

`aggrega` ripete il controllo e, solo se è tutto a posto, scrive in
`work/dati-reali/questionario-aggregato/AAAAMMGG-HHMMSS/` (fuori da `riservato/`, una cartella
nuova a ogni esecuzione):

| File | Contenuto |
| --- | --- |
| `conteggi_per_comune.csv` | conteggi per Comune, domanda e valore, con la nota "conteggio descrittivo, non stima di prevalenza" |
| `campione_per_comune.csv` | risposte contate per Comune (`<10` sotto soglia) e stato |
| `manifest.json` | versione dello schema, numero di risposte contate nelle tabelle, regola di soppressione, SHA-256 dell'input e dei file prodotti |
| `LEGGIMI.txt` | come leggere i file |

Celle nascoste, tutte con lo stesso simbolo `n.d.`:

- ogni cella con meno di 5 risposte, zero compreso;
- poi le celle visibili più piccole, finché nessuna cella sotto 5 è ricavabile dal totale, dalle celle
  visibili e dalla regola stessa, che è pubblica; se non basta, tutta la domanda;
- tutta la domanda anche quando la tabella da sola andrebbe bene, ma il confronto con quelle precedenti
  darebbe il valore esatto di una cella sotto 5.

Un Comune con meno di 10 risposte ha `<10`, `campione insufficiente` e nessun conteggio per domanda: il
numero vero non compare in nessun file aggregato. Le celle vuote delle domande facoltative sono contate
come `non_risposto`.

### Aggiornamento, al più ogni 5 risposte

Si può eseguire `aggrega` quando si vuole. La tabella di un Comune si aggiorna
**al più ogni 5 risposte; spesso ne servono di più**. Con meno di 5 risposte nuove rispetto all'ultima
pubblicata è ripetuta identica. È ripetuta anche se:

- alcune risposte già contate non ci sono più (ritirate, modificate o non approvate). Serve che le tolte siano
  almeno 5, e le aggiunte nessuna o almeno 5: con una sola risposta ritirata il Comune resta fermo
  all'ultima tabella;
- le risposte nuove, o quelle tolte, sono tutte uguali in una domanda sensibile;
- neppure nascondere un'intera domanda basta a proteggere le celle piccole.

Il riepilogo a schermo dice quanti Comuni sono aggiornati, invariati o sotto soglia, e il numero vero di
risposte: resta sul computer, non va inoltrato.

Lo stato è in `riservato/questionario/registro_conteggi.json`: impronte SHA-256 dei `response_id` già contati
e tabelle pubblicate, con i conteggi esatti. **Non cancellarlo, non condividerlo, conservarne una copia
in `riservato/`**, da rifare dopo ogni `aggrega`, e usare sempre la stessa cartella dati. Se manca, è illeggibile, è di un'altra versione dello schema
o non conosce una cartella di conteggi già presente, `aggrega` si ferma senza scrivere nulla e dice che
cosa fare. Gli export di prova non lo usano.

> [!WARNING]
> **Limite.** Fra due conteggi resta visibile come ha risposto, nel complesso, un gruppo di almeno
> 5 famiglie. Chi conosce già le risposte di alcune di loro può ricavare quelle delle altre. Le domande
> sono protette una per una, non nei loro legami (per esempio impianto "nessuno" e combustibile
> "nessuno"). Se un Comune resta fermo, non dire a nessuno quante risposte sono arrivate né perché è
> fermo: insieme alla tabella può rivelare un numero piccolo. Per il minimo rischio fare **un solo conteggio, a raccolta chiusa**.

Con `--dir` si usa una cartella dati diversa da `work/dati-reali`. I file da elaborare devono
stare dentro `riservato/`: altrimenti i comandi si fermano.

## 4. Note GDPR

- **Base e consenso.** Il consenso è una colonna obbligatoria e va raccolto con un'informativa
  (art. 13 GDPR) scritta insieme al titolare del trattamento. Le righe senza consenso non devono
  essere esportate e il controllo le rifiuta.
- **Minimizzazione.** Solo fasce e codici, nessun testo libero, nessun recapito; il Comune è
  l'unico dato territoriale. Reddito e spesa sono facoltativi o per fasce. Comune e fasce
  possono comunque rendere identificabile una famiglia in un paese piccolo: per questo i
  conteggi piccoli sono soppressi.
- **Dove stanno i file.** I dati riga per riga restano in `work/dati-reali/riservato/`, esclusa
  da Git. `epah dati inventario` conta i file di `riservato/` senza elencarne nomi o contenuti
  e `epah outputs run` non li legge. Non vanno in e-mail, GitHub, chat o servizi di IA.
- **Conservazione.** Fissare con il titolare un termine (per esempio la chiusura dell'attività
  di diagnosi) e cancellare allora le esportazioni e il modulo online, conservando solo gli
  aggregati. Il software non cancella nulla da solo.
- **Aggregati.** Anche i conteggi sono bozza tecnica: non pubblicarli senza la revisione del
  gruppo di lavoro.
- **Valutazione d'impatto.** Se il trattamento riguarda dati su condizioni economiche di
  famiglie, il titolare valuti con il DPO se serve una DPIA.
