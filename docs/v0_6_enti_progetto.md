# Enti del progetto e approvazione della piattaforma

L'assistenza tecnica EPAH **26-IT-Unione-TA26** è stata richiesta con una
candidatura aggregata. Il capofila è **CERS FERVORES**. La piattaforma
EPAH Diagnosis viene approvata da tutti gli enti della candidatura, ciascuno con
il proprio atto.

## Chi c'è nel progetto

| Ente | Ruolo nella candidatura | Contributo |
| --- | --- | --- |
| CERS FERVORES (Comunità Energetica Rinnovabile e Solidale, fondazione di partecipazione ETS) | Capofila | Governance della comunità energetica e canali verso soci e famiglie |
| Enercade srl | Partner | Architettura dei dati, strumenti digitali, analisi; primo utilizzatore della piattaforma con l'esperto EPAH |
| Unione Montana Valli Orco e Soana | Partner | Coordinamento degli enti locali, accesso ai dati, approvazione di indicatori e metodi |
| Unione Montana Alto Canavese | Ente locale aderente | Coordinamento e accesso ai dati per i propri Comuni |
| Unione Montana Gran Paradiso | Ente locale aderente | Coordinamento e accesso ai dati per i propri Comuni |
| Unione Montana Val Gallenca | Ente locale aderente | Coordinamento e accesso ai dati per i propri Comuni |
| Unione Montana Valle Sacra | Ente locale aderente | Coordinamento e accesso ai dati per i propri Comuni |
| Comune di Cuorgnè | Ente locale aderente | Coordinamento e accesso ai dati comunali |

Partecipa al lavoro anche il **C.I.S.S. 38**, per il contatto con i
gruppi vulnerabili e gli elementi sociali e sanitari. Non è tra gli enti che
approvano la piattaforma.

Il perimetro della diagnosi sono i 27 Comuni della Green Community Sinergie in
Canavese ([`data/municipalities.csv`](../data/municipalities.csv)).

## Catena decisionale

1. **CERS FERVORES**, come capofila, vede per primo ogni output.
2. **Partner ed enti locali** decidono nel proprio ambito. L'Unione Montana Valli
   Orco e Soana ha approvato il 9 dicembre 2026 indicatori, protocollo dati e
   metodo di scelta dei Comuni per il questionario
   ([registro delle convalide](v0_5_convalide_enti.json)).
3. **EPAH** riceve gli esiti tramite i report dell'assistenza tecnica. Climate
   Alliance, contraente EPAH, non approva il repository.

## Approvazione della piattaforma

Ogni ente della candidatura approva la piattaforma come strumento conoscitivo
comune, con un testo uguale per tutti:

- gli enti locali con **delibera di Giunta**;
- CERS FERVORES ed Enercade con un **atto del proprio organo amministrativo**.

Gli atti vanno a CERS FERVORES, che li raccoglie come capofila. Lo stato è nel
registro pubblico [`v0_6_approvazioni_piattaforma.json`](v0_6_approvazioni_piattaforma.json):
un ente passa da `da_avviare` a `richiesta` quando riceve la richiesta ufficiale,
e ad `approvata` con data ed estremi dell'atto quando l'atto è adottato.

L'approvazione riguarda l'uso della piattaforma come strumento conoscitivo. Non
cambia lo stato degli output, che restano bozze tecniche
(`technical_draft_do_not_publish`) fino alla validazione finale, e non rende i
segnali una graduatoria.

## Cosa non va in questo repository

Nomi e contatti delle persone di riferimento, il testo della candidatura, le
bozze di delibera e gli atti non ancora adottati restano sullo SharePoint del
progetto.
