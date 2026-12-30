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

## Il flusso in breve

| Fase | Cosa si fa | Fatto quando |
| --- | --- | --- |
| 1. Preparare | Validare domande e informativa, generare il modulo con `modulo --informativa FILE` | il modulo vero è scritto |
| 2. Pubblicare | Creare un progetto KoboToolbox nuovo, attivare l'invio senza account | una risposta di verifica supera `controlla` ed è stata poi eliminata da KoboToolbox |
| 3. Raccogliere | Seguire il numero di risposte in KoboToolbox, senza fare conteggi | la data di chiusura è passata |
| 4. Chiudere | Disattivare l'invio in KoboToolbox, esportare una volta sola il CSV in `riservato/questionario/` | nella cartella c'è solo l'export finale |
| 5. Contare | `controlla`, poi `aggrega`, una volta sola | `conteggi.html` si apre e il numero di risposte torna con KoboToolbox |
| 6. Leggere | Usare solo i numeri visibili, mai ricostruire gli `n.d.` | il gruppo di lavoro ha rivisto i conteggi |
| 7. Cancellare | Eliminare export e progetto online entro il termine fissato dal titolare | restano solo i conteggi aggregati |

Se in `riservato/questionario/` c'è un solo CSV, oltre al modello vuoto, le fasi 4 e 5 si riducono a:

```powershell
uv run --locked epah questionario controlla
uv run --locked epah questionario aggrega
```

Per provare il flusso con **risposte inventate** usare `aggrega --prova`: i conteggi finiscono in una cartella
`PROVA-…` e non bloccano quello vero. Serve quando il modulo online non ha più l'avviso di prova. Non usarla mai
con risposte vere: aggirerebbe la regola del conteggio unico, che protegge le famiglie. Prima della raccolta
vera togliere gli export di prova dalla cartella.

## 1. Lo schema

Schema versionato: `src/epah_diagnosis/questionnaire/schema_v0_4.json`. Ogni domanda ha
identificativo, testo italiano, tipo, valori ammessi, obbligatorietà e un flag "sensibile".
Sezioni: abitazione (tipo, periodo, superficie, riscaldamento e combustibile, isolamento),
comfort termico (caldo e fresco, impostazione EU-SILC), arretrati sulle bollette, fascia di
spesa energetica, composizione della famiglia (fasce, presenza di ≥65 e 0–11 anni), reddito
(facoltativo) e consenso. Non esistono campi liberi: niente nome, indirizzo, telefono, e-mail.
Il Comune è il codice ISTAT a 6 cifre di `data/municipalities.csv`. Ingria, Noasca, Ribordone e Valprato Soana
hanno meno di 100 residenti (ISTAT, 1 gennaio 2026): nel modulo sono una voce sola, `sotto_100`, perché l'insieme
delle risposte potrebbe far riconoscere una famiglia.

I testi delle domande e le fasce sono una proposta tecnica: vanno validati dal gruppo di
lavoro prima di costruire il modulo.

Dalla versione 0.4 i quattro Comuni più piccoli sono una voce sola. Dalla versione 0.3 le domande su casa calda e casa fresca sono in positivo e senza anno di riferimento, gli
arretrati sono Sì / No, e a tutte e tre si può rispondere "Preferisco non rispondere". Dalla versione 0.2 dello schema il sistema di riscaldamento e il combustibile principali restano a risposta
unica, seguiti da due domande a scelta multipla sugli altri sistemi e sugli altri combustibili usati. "Nessun
altro" si può scegliere solo da solo. Gli export dei moduli di prova precedenti non hanno queste domande e non
superano più il controllo.

## 2. Preparare il modulo e l'esportazione

```powershell
uv run --locked epah questionario modulo --prova
```

Scrive in `work/dati-reali/riservato/questionario/` il modulo Excel (XLSForm) da importare in
KoboToolbox, con testi e codici presi dallo schema. Con `--prova` il titolo e la prima riga
avvisano di usare risposte inventate. Non sovrascrive file esistenti.

Il modulo si apre con l'informativa (art. 13 GDPR) e il consenso; il Comune e le altre domande vengono
dopo. Finché il testo manca, il modulo di prova mostra uno spazio segnato. Il testo del titolare del
trattamento si salva in un file `.txt` o `.md` in UTF-8 e si aggiunge così:

```powershell
uv run --locked epah questionario modulo --informativa work\dati-reali\riservato\questionario\informativa.txt
```

Il testo compare per intero, a grandezza normale. Una riga vuota separa i paragrafi, `**testo**` è in
grassetto e gli indirizzi `https://` diventano link. Nell'export l'informativa torna come nome della prima
colonna: `controlla` la riconosce dal titolo, che quindi non va cambiato in KoboToolbox.

`--informativa` funziona anche con `--prova`. Senza `--prova` è obbligatoria: il modulo vero non viene
scritto se manca. Non usarlo comunque con le famiglie finché il gruppo di lavoro non ha validato le
domande e il titolare non ha approvato l'informativa.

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
   codici ("Question & choice names" o "XML values and headers"). Per le domande a scelta multipla lasciare
   l'opzione predefinita "Single and separate columns": con le etichette in una colonna sola il controllo si ferma.

Con altri strumenti le colonne devono chiamarsi come nel codebook e contenere i codici, più una
colonna `response_id` con un codice casuale per riga, mai con e-mail o nomi. La colonna di data e ora
di Google Forms ("Informazioni cronologiche" o "Timestamp") è accettata e ignorata. Ogni altra
colonna blocca il controllo.

## 3. Controllare, poi aggregare

```powershell
uv run --locked epah questionario controlla work\dati-reali\riservato\questionario\export.csv
uv run --locked epah questionario aggrega  work\dati-reali\riservato\questionario\export.csv
```

`controlla` è di sola lettura e verifica: intestazioni e schema, valori ammessi, codici dei Comuni,
consenso "yes" in ogni riga, identificativi duplicati, colonne non previste. Una colonna che
somiglia a nome, e-mail, telefono, indirizzo o codice fiscale, o una cella con forma di e-mail,
telefono o codice fiscale, dà **BLOCKED**. Le colonne di servizio di KoboToolbox (identificativo, data,
stato, versione, account) sono riconosciute e scartate; `_uuid` diventa `response_id`. Le risposte segnate in KoboToolbox come non approvate o in sospeso
(*Not approved*, *On hold*) sono escluse e contate. Un export del modulo di prova è segnalato: i suoi
conteggi finiscono in una cartella `PROVA-…`, con `test_data: true` nel manifest. I messaggi indicano riga e colonna, mai il contenuto
delle celle. Con `--json` l'esito è leggibile da altri strumenti.

`aggrega` ripete il controllo e, solo se è tutto a posto, scrive in
`work/dati-reali/questionario-aggregato/AAAAMMGG-HHMMSS/` (fuori da `riservato/`):

| File | Contenuto |
| --- | --- |
| `conteggi.html` | gli stessi conteggi in una pagina da leggere o stampare: risposte in riga |
| `conteggi_area.csv` | conteggi dell'intera area per domanda e valore, con la nota "conteggio descrittivo, non stima di prevalenza" |
| `campione_per_comune.csv` | risposte per Comune (`<10` sotto soglia) e stato |
| `manifest.json` | versione dello schema, risposte contate nelle tabelle, regola di soppressione, SHA-256 dell'input e dei file prodotti |
| `LEGGIMI.txt` | come leggere i file |

**Un conteggio per tutta l'area.** L'obiettivo è di circa 100 risposte nei 27 Comuni, senza un minimo per
Comune: divise per Comune resterebbero quasi tutte nascoste. Per questo `aggrega` conta l'area intera e di ogni
Comune, o del gruppo dei più piccoli, dice solo quante risposte sono arrivate. Con molte risposte per Comune si può usare invece
`aggrega --per-comune`, che scrive `conteggi_per_comune.csv`: i due conteggi non si fanno mai insieme, perché
dalla differenza si ricaverebbero le risposte di poche famiglie.

**Un solo conteggio, a raccolta chiusa.** `aggrega` si ferma se esiste già un conteggio vero: dal confronto
fra due conteggi successivi si ricaverebbero le risposte di una famiglia. Durante la raccolta il numero di
risposte si vede in KoboToolbox. Se il conteggio va rifatto e **non è mai stato condiviso**, cancellarne la
cartella e ripetere. I conteggi di prova si possono ripetere.

Celle nascoste, tutte con lo stesso simbolo `n.d.`:

- ogni cella con meno di 5 risposte, zero compreso;
- poi le celle visibili più piccole, finché nessuna cella sotto 5 è ricavabile dal totale, dalle celle
  visibili e dalla regola stessa, che è pubblica; se non basta, tutta la domanda.

Nelle domande a scelta multipla ogni risposta è protetta da sola: è nascosta se l'hanno scelta, o non scelta,
meno di 5 famiglie. Una cella in più, di solito "Nessun altro", è nascosta quando il totale permetterebbe di
ricavare quelle piccole. La somma può superare le risposte ricevute.

Un Comune, o l'area intera, con meno di 10 risposte ha `<10`, `campione insufficiente` e nessun conteggio per domanda: il
numero vero non compare nei file. Le celle vuote delle domande facoltative sono contate come `non_risposto`.
Ogni domanda è protetta da sola, non nei legami con le altre.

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
- **Conservazione.** Fissare con il titolare un termine breve dopo la chiusura della raccolta, verificati i
  conteggi, e cancellare allora le esportazioni e il modulo online, conservando solo gli
  aggregati. Il software non cancella nulla da solo.
- **Aggregati.** Anche i conteggi sono bozza tecnica: non pubblicarli senza la revisione del
  gruppo di lavoro.
- **Valutazione d'impatto.** Se il trattamento riguarda dati su condizioni economiche di
  famiglie, il titolare valuti con il DPO se serve una DPIA.
