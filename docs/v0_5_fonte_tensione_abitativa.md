# Comuni ad alta tensione abitativa e classi di disagio abitativo

Destinatari: esperto EPAH ed Enercade. Il comando legge i due elenchi regionali
di classificazione dei Comuni per l'edilizia sociale e scrive, per i 27 Comuni,
se il Comune è "ad alta tensione abitativa" e la sua classe di disagio
abitativo. Uscita in `work/fonti/tensione-abitativa-<data>/`, stato
`technical_draft_do_not_publish`, come le altre [fonti online](v0_5_fonti_online.md).

```powershell
uv run --locked epah fonti tensione-abitativa
```

| Voce | Contenuto |
| --- | --- |
| Fonte | Regione Piemonte, pagina [Classificazione dei comuni piemontesi - edilizia sociale](https://www.regione.piemonte.it/web/temi/diritti-politiche-sociali/casa/classificazione-dei-comuni-piemontesi-edilizia-sociale) |
| Elenco ATA | "Elenco dei Comuni ATA", Delibera CIPE n. 87 del 13/11/2003 (link letto il 7/12/2026: `/web/media/42447/download`) |
| Elenco ADA | "Elenco Comuni ADA Piemonte", DGR n. 21-8447 del 22/02/2019 (link letto il 7/12/2026: `/web/media/42448/download`) |
| Indicatore EPAH | Handbook EPAH 1, tabella 5 (Policy and regulatory framework): "Existing rent regulation". Gli elenchi lo **descrivono** in parte, non lo misurano |
| Tabella | `tensione_abitativa_per_comune.csv`: voci `ATA` e `ADA`, più `ata_in_elenco` e `ada_classe_fonte` |

Il comando legge prima la pagina regionale e prende i link "Elenco ... ATA" ed
"Elenco ... ADA"; se la pagina non risponde usa i due link noti. Con
`--url-ata` / `--url-ada` si indica un altro indirizzo.

## Voci di anteprima

- **Comune ad alta tensione abitativa (CIPE 2003)**: `Sì`, oppure
  `No (assente dall'elenco regionale)`. Il controllo vale solo se il file letto
  contiene "Torino" (Comune ATA certo): altrimenti il comando si ferma.
- **Classe di disagio abitativo (DGR 2019)**: la classe **come scritta nella
  fonte** (per esempio "Alto disagio abitativo" o "MDA"), senza ricodifiche. Un
  Comune non trovato resta **dato mancante**, mai "nessun disagio".

Il dettaglio riporta l'atto, l'anno e la riga della fonte da cui viene il valore.

## Limiti

- Sono classificazioni **amministrative**: non misurano la povertà energetica,
  né il livello degli affitti, né quanto la regolazione degli affitti sia
  applicata. Nessuna graduatoria, nessun punteggio.
- Gli atti sono del 2003 e del 2019: verificare se gli elenchi sono stati
  aggiornati dopo l'atto (data del file sulla pagina, eventuali nuove delibere).
- Alcuni atti regionali successivi sembrano citare la DGR come "21-8477": il numero sulla
  pagina regionale e sul Bollettino è 21-8447. Da confermare con il Settore.
- Abbinamento per nome normalizzato (maiuscole, senza accenti e apostrofi:
  "Cuorgnè" = "CUORGNE'"; "S." vale "San") o per codice ISTAT se il file ha una
  colonna di codici. Righe con provincia diversa da TO sono ignorate. Se un
  Comune ha due classi diverse, o una riga senza classe, il comando si ferma con
  `BLOCKED` e mostra le righe.

## Formati accettati e prima prova sul PC

Il formato reale dei due file non era leggibile dall'ambiente di sviluppo.
Il comando accetta PDF con testo (pypdf), XLSX (openpyxl), CSV (`;`, `,` o
tabulazione, UTF-8 o Windows-1252) e testo semplice. Un `.xls` vecchio formato
o un PDF scansionato vanno convertiti a mano.

1. Eseguire il comando online. Se si ferma, scaricare i due elenchi dal browser
   e rilanciare con i file locali (nel manifest l'origine diventa `file_locale`):

   ```powershell
   uv run --locked epah fonti tensione-abitativa --file-ata "$HOME\Downloads\elenco_ata.pdf" --file-ada "$HOME\Downloads\elenco_ada.pdf"
   ```

2. Se il PDF ADA non ha la classe sulla stessa riga del Comune o sotto un titolo
   di classe ("Comuni ad alto disagio abitativo"), esportare un CSV con le
   colonne `Comune;Classe` (facoltative `Codice ISTAT` e `Provincia`) copiando
   le classi esattamente come scritte, e passarlo con `--file-ada`.
3. Controllare a campione 3 Comuni nella tabella contro il file originale,
   salvato con SHA-256 in `raw/`.
