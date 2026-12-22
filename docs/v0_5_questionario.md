# Questionario famiglie: raccolta locale e conteggi aggregati

Destinatari: l'esperto EPAH ed Enercade, che raccoglieranno risposte delle famiglie
con un modulo online e le elaboreranno sul proprio computer. Il modulo si costruisce a
parte: qui c'è lo schema, il controllo dei dati esportati e i conteggi aggregati.
**Bozza tecnica, non pubblicare.**

**Strumento del questionario:** KoboToolbox, sul server UE (`eu.kobotoolbox.org`), decisione del
22 dicembre 2026. Sostituisce EUSurvey, scelto il 10 dicembre: dal 30 giugno 2026 chi non lavora
in un'istituzione UE non può più [creare indagini su EUSurvey](https://github.com/EUSurvey/EUSURVEY/issues/605).
Oggi `epah questionario controlla` accetta solo le colonne dello schema e la data di Google Forms:
il supporto all'export di KoboToolbox, che aggiunge colonne di servizio, è in preparazione. Le
indicazioni su Google Forms qui sotto descrivono il comportamento attuale del controllo.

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
uv run --locked epah questionario modello
```

Scrive in `work/dati-reali/riservato/questionario/` un CSV vuoto con le intestazioni e il
codebook in Markdown (testi, codici ammessi, codici ISTAT). Non sovrascrive file esistenti.

Nel modulo:

1. usare per ogni domanda **i codici** del codebook come valori di esportazione (in KoboToolbox
   sono i "nomi" delle opzioni). Google Forms esporta il **testo** delle opzioni, non un codice:
   perciò in Google Forms il testo di ogni opzione deve essere uguale al codice (per esempio
   `natural_gas` o `yes`). Il Comune non è un'opzione ma una risposta breve, vedi punto 3.
   Se si preferisce mostrare le etichette italiane alle famiglie, la sostituzione etichetta→codice
   va fatta in un foglio di calcolo prima di salvare il CSV. In ogni caso `controlla` blocca le
   etichette sconosciute ("valore non ammesso"): un disallineamento non passa in silenzio;
2. non raccogliere indirizzo e-mail né altri dati identificativi: in Google Forms non attivare
   "Raccogli indirizzi email" né "Limita a 1 risposta"; in Microsoft Forms disattivare la raccolta
   dell'identità e le risposte anonime con account. Google Forms aggiunge sempre la colonna della
   data e ora di risposta (intestazione "Informazioni cronologiche" in italiano, "Timestamp" in
   inglese): `controlla` la accetta, la ignora e non la copia in nessun conteggio;
3. il Comune è una domanda a **risposta breve** (testo), non numerica, per non perdere gli zeri
   iniziali del codice ISTAT a 6 cifre;
4. generare un identificativo di risposta casuale (in Kobo `_uuid`). Google Forms non ne genera
   uno: aggiungere nel foglio, prima di salvare il CSV, una colonna `response_id` con un codice
   casuale per riga (per esempio con una formula di generazione casuale), mai con e-mail o nomi;
5. rendere obbligatorio il consenso e far terminare il modulo se la risposta è "no";
6. esportare in **CSV UTF-8** e salvarlo direttamente in `work/dati-reali/riservato/questionario/`.

Qualunque altra colonna extra (per esempio "Punteggio" o "Commento") blocca il controllo: va
eliminata dal foglio prima di salvare il CSV.

## 3. Controllare, poi aggregare

```powershell
uv run --locked epah questionario controlla work\dati-reali\riservato\questionario\export.csv
uv run --locked epah questionario aggrega  work\dati-reali\riservato\questionario\export.csv
```

`controlla` è di sola lettura e verifica: intestazioni e schema, valori ammessi, codici ISTAT,
consenso "yes" in ogni riga, identificativi duplicati, colonne non previste. Una colonna che
somiglia a nome, e-mail, telefono, indirizzo o codice fiscale, o una cella con forma di e-mail,
telefono o codice fiscale, dà **BLOCKED**. I messaggi indicano riga e colonna, mai il contenuto
delle celle. Con `--json` l'esito è leggibile da altri strumenti.

`aggrega` ripete il controllo e, solo se è tutto a posto, scrive in
`work/dati-reali/questionario-aggregato/AAAAMMGG-HHMMSS/` (fuori da `riservato/`, una cartella
nuova a ogni esecuzione):

| File | Contenuto |
| --- | --- |
| `conteggi_per_comune.csv` | conteggi per Comune, domanda e valore, con la nota "conteggio descrittivo, non stima di prevalenza" |
| `campione_per_comune.csv` | risposte per Comune e stato |
| `manifest.json` | versione dello schema, numero di risposte, regola di soppressione, SHA-256 dell'input e dei file prodotti |
| `LEGGIMI.txt` | come leggere i file |

Regole di soppressione:

- cella con meno di 5 risposte (zero compreso): `<5`;
- se in una domanda di un Comune è soppressa **una sola** cella, anche la cella visibile più
  piccola diventa `n.d.`, altrimenti si ricaverebbe per differenza dal totale;
- se le celle `<5` insieme sommano meno di 5 (la somma si ricava dal totale), o una di esse resta
  ricavabile (per esempio due celle soppresse con somma 8 valgono per forza 4 ciascuna), diventano
  `n.d.` altre celle, fino all'intera domanda;
- Comune con meno di 10 risposte: `campione insufficiente` e nessun conteggio per domanda;
- le celle vuote delle domande facoltative sono contate come `non_risposto`.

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
