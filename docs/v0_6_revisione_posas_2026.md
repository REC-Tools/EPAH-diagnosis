# Revisione dei dati ISTAT sulla popolazione 2026 (POSAS)

Destinatari: manutentore, CERS FERVORES ed Enercade. Decisione del manutentore del
28 dicembre 2026: usare il nuovo file ISTAT al posto di quello scaricato a novembre.
I prodotti restano bozze tecniche (`technical_draft_do_not_publish`).

## Che cosa è cambiato

ISTAT ha sostituito `POSAS_2026_it_Comuni.zip` allo stesso indirizzo. La data di
riferimento è la stessa, 1° gennaio 2026; definizioni, formule e 27 Comuni non cambiano.

| | File di novembre | File nuovo |
| --- | --- | --- |
| SHA-256 dello ZIP | `910639e5f7b1bb8256637eee824655ba76fb8459670c9559fea1ac0922667eac` | `398fb24dda25871cfdc328d25294ecfe4d7fe94ee293431c67c52dfdb085c697` |
| SHA-256 del CSV | `a4c0f87fdf23618578c2a8bff25425103d0e3794cfbdbeee3aff2be4b3414f87` | `d845832aa2bbdf3ba5ac93e6daf00f4383eaeba72e75440cf58de69fd091f70b` |
| Data | acquisito il 6 novembre 2026 | CSV del 14 dicembre, pubblicato il 17 dicembre 2026 |
| Titolo del file | indicato come stima o dato provvisorio | "Popolazione residente per età, sesso e stato civile al 1° gennaio 2026" |

Il nuovo file non è più indicato come stima e contiene anche lo stato civile. È
probabile che sia il dato definitivo, ma **non abbiamo trovato una nota ISTAT che lo
dica**: non presentarlo come "definitivo" senza conferma.

## Indicatori interessati

- `population_65_plus`: aggiornato in `data/verification_matrix.csv` (tabella sotto).
- H47 (0–11 anni) e `quota_80_piu`: si aggiornano sul PC con i comandi più avanti.

Nei Comuni piccoli poche persone spostano molto la percentuale: a Ribordone due
residenti in meno valgono 4,65 punti.

## Popolazione 65+: prima e dopo

| Comune | Novembre: residenti 65+ | % | Dicembre: residenti 65+ | % |
| --- | --- | --- | --- | --- |
| Alpette | 87 su 235 | 37,02 | 88 su 236 | 37,29 |
| Borgiallo | 157 su 587 | 26,75 | 153 su 585 | 26,15 |
| Canischio | 90 su 269 | 33,46 | 88 su 269 | 32,71 |
| Castellamonte | 2580 su 9839 | 26,22 | 2588 su 9820 | 26,35 |
| Castelnuovo Nigra | 141 su 417 | 33,81 | 147 su 417 | 35,25 |
| Ceresole Reale | 46 su 139 | 33,09 | 48 su 139 | 34,53 |
| Chiesanuova | 58 su 229 | 25,33 | 63 su 231 | 27,27 |
| Cintano | 66 su 225 | 29,33 | 71 su 225 | 31,56 |
| Colleretto Castelnuovo | 93 su 354 | 26,27 | 95 su 347 | 27,38 |
| Cuorgnè | 2609 su 9483 | 27,51 | 2632 su 9468 | 27,80 |
| Forno Canavese | 948 su 3152 | 30,08 | 947 su 3131 | 30,25 |
| Frassinetto | 88 su 272 | 32,35 | 86 su 272 | 31,62 |
| Ingria | 19 su 44 | 43,18 | 20 su 44 | 45,45 |
| Levone | 143 su 476 | 30,04 | 139 su 478 | 29,08 |
| Locana | 481 su 1280 | 37,58 | 486 su 1283 | 37,88 |
| Noasca | 41 su 97 | 42,27 | 43 su 97 | 44,33 |
| Pertusio | 198 su 744 | 26,61 | 190 su 745 | 25,50 |
| Pont Canavese | 925 su 3017 | 30,66 | 932 su 3018 | 30,88 |
| Prascorsano | 217 su 686 | 31,63 | 216 su 686 | 31,49 |
| Pratiglione | 143 su 444 | 32,21 | 142 su 445 | 31,91 |
| Ribordone | 23 su 43 | 53,49 | 21 su 43 | 48,84 |
| Rivara | 683 su 2421 | 28,21 | 673 su 2422 | 27,79 |
| Ronco Canavese | 111 su 383 | 28,98 | 116 su 366 | 31,69 |
| San Colombano Belmonte | 82 su 359 | 22,84 | 83 su 359 | 23,12 |
| Sparone | 272 su 903 | 30,12 | 284 su 904 | 31,42 |
| Valperga | 817 su 2977 | 27,44 | 829 su 2976 | 27,86 |
| Valprato Soana | 25 su 88 | 28,41 | 25 su 88 | 28,41 |

I valori di novembre restano in `data/reference/verification_matrix_baseline_81.csv`.

## Aggiornare i dati sul PC e il sito

Da PowerShell, nella cartella del repository, dopo aver unito la PR. Eseguire un blocco
alla volta e fermarsi se compare `BLOCKED` o un errore.

1. Scaricare la versione aggiornata del progetto.

```powershell
git switch main
git pull
uv sync --python 3.11 --locked
```

2. Rigenerare il bundle pilota, che contiene la quota 65+. Quello vecchio resta dov'è.
   Servono le bozze e i confini elencati in
   [procedura del pilota](v0_1_owner_accepted_release.md).

```powershell
uv run --locked python scripts/build_v0_1_owner_accepted.py --output-dir outputs/v0.1.0-pilot-posas-dic2026 --archive outputs/epah_diagnosis_v0.1.0_pilot_posas_dic2026.zip
```

3. Mettere da parte i vecchi input, senza cancellarli, e installare quelli nuovi.

```powershell
New-Item -ItemType Directory -Force work\archivio-posas-nov2026
Move-Item work\dati-reali\pilota work\archivio-posas-nov2026\pilota
Move-Item work\dati-reali\h47 work\archivio-posas-nov2026\h47
uv run --locked epah dati init
Copy-Item outputs\v0.1.0-pilot-posas-dic2026\* work\dati-reali\pilota\ -Recurse
uv run --locked epah fonti residenti-0-11 --installa
uv run --locked epah fonti anziani-80
```

4. Riconfermare la quota 80+. L'approvazione del 14 dicembre vale solo per i dati esaminati
   quel giorno: senza conferma l'indicatore **esce dall'atlante**. Guardare i nuovi valori e,
   se vanno bene, approvare con il proprio nome e cognome.

```powershell
uv run --locked epah decisioni mostra anziani-80
uv run --locked epah decisioni approva anziani-80 --da "Nome Cognome" --nota "File ISTAT ripubblicato il 17 dicembre 2026" --limite "Forte sovrapposizione con la quota 65+." --limite "Descrittore demografico: non misura la povertà energetica."
```

5. Controllare gli input, costruire gli output e preparare `site/`.

```powershell
uv run --locked epah dati inventario
uv run --locked epah aggiorna
```

6. Aprire `site/index.html` e controllare Alpette: 65+ **37,29%**, 0–11 anni **2,97%**,
   80 anni e più **9,75%**. Se si vedono ancora 37,02, 5,53 o 10,64, oppure manca la quota 80+, non pubblicare.

7. Pubblicare il sito insieme alla decisione registrata al punto 4.

```powershell
git add site docs/v0_5_decisioni_indicatori.json
git commit -m "sito: popolazione ISTAT aggiornata a dicembre 2026" -- site docs/v0_5_decisioni_indicatori.json
git push
```

Per tornare indietro prima della pubblicazione: rimettere in `work\dati-reali\` le due
cartelle archiviate. L'archivio va conservato: ISTAT non distribuisce più il file di novembre.

## Se ISTAT cambia di nuovo il file

Il controllo del lunedì (`source-monitor.yml`) confronta il file con l'impronta
`sha256` di `config/sources.json` e apre un avviso se è diverso. `epah fonti
residenti-0-11` si ferma nello stesso caso. L'impronta si aggiorna solo con una PR,
dopo aver confrontato i valori.
