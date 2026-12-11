# Schede leggibili e identità EPAH negli output

Stato: proposta da approvare (11/12/2026). Non cambia valori, definizioni, anni o universi.

## Scopo
Chi riceve la scheda di un Comune (amministratori e partner) deve capire in una lettura i
numeri e dove stanno rispetto agli altri 26. Gli allegati devono riportare la versione
corretta e richiamare l'assistenza tecnica EPAH e il progetto.

## Fuori scopo
Nuovi indicatori (passo successivo), analisi sul campo (da gennaio), punteggi compositi,
classifiche, prevalenze, rilascio e tag v0.6.0.

## Strade considerate
1. **Schede, poi indicatori (scelta).** Pronte per il 15/12 senza scarichi o decisioni nuove.
2. Indicatori prima: più contenuto, ma le schede restano quelle attuali.
3. In parallelo: più veloce, con due revisioni insieme per il manutentore.

## Scheda comunale (3 pagine, come oggi)
- Pagine 1-2: indicatori per tema, con nomi in chiaro (senza codici interni). I temi vengono
  dal catalogo, così un nuovo indicatore entra senza rifare la scheda.
- Per ogni indicatore numerico: valore del Comune, anno, e minimo, mediana e massimo tra i
  Comuni con il dato (se meno di 27 si dice quanti). La mediana è tra Comuni, non pesata.
- Per le categorie: valore e quanti Comuni hanno la stessa classe.
- Arrotondamento solo nella scheda (percentuali a 1 decimale; minuti, metri e gradi-giorno
  interi; conteggi stimati con "circa"). CSV e dati restano invariati.
- Pagina 3: fonti, anni, limiti, senza nomi di comandi e cartelle (restano nel registro
  delle evidenze).

## Identità e allegati
- Intestazione comune a schede, sintesi, rapporto di revisione, hub, atlante e pagine:
  loghi EU Energy Poverty Advisory Hub e Technical Assistance, colori del template EPAH,
  riga "Assistenza tecnica EPAH 26-IT-Unione-TA26 · CERS FERVORES · Sinergie in Canavese".
- Il logo della Commissione europea **non** si usa: i terzi devono chiederne il permesso.
- La versione mostrata si legge dal pacchetto (oggi 0.5.0), non è più scritta "v0.4".
- Sui materiali pubblicati "NON PUBBLICARE / uso interno" diventa
  "Bozza tecnica · dati non validati, non usare per decisioni". Lo stato nei manifest
  (`technical_draft_do_not_publish`) non cambia.
- I file dei loghi stanno in `src/epah_diagnosis/assets/` con una nota: non sono coperti
  dalla licenza MIT. Nel README compare il richiamo al progetto.
- Font: il carattere del template non è distribuibile; si usano quelli di riserva.

## Controlli
Test sintetici su arrotondamento, mediana e dati mancanti; assenza di codici interni,
comandi e "v0.4" nei testi delle schede e delle pagine; loghi presenti; impaginazione
controllata su immagini; suite completa e controllo della documentazione.

## Consegna
Due PR: (1) schede; (2) identità, versione e dicitura sugli allegati. Merge del manutentore.
