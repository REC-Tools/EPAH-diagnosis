# Sicurezza delle informazioni: controlli automatici

Destinatari: manutentore ed esperto, prima di un commit o della pubblicazione del sito.
I controlli riducono il rischio di pubblicare per errore dati riservati. **Non dimostrano
che un file sia anonimo**: nomi, indirizzi e testo dentro le immagini non sono riconosciuti.

## Prima di un commit

```bash
git add <file>
uv run --locked python scripts/check_public_content.py
```

Il controllo legge solo i file versionati o aggiunti con `git add` e segnala chiavi di
accesso, codici fiscali (anche con omocodia), IBAN, e-mail, numeri di telefono con prefisso
+39, file del questionario, file dentro `riservato/`, fogli di calcolo e archivi compressi.
Stampa il file e il tipo di problema, mai il valore. Lo stesso controllo gira con i test,
quindi anche nella CI: lì però il file è già su GitHub, perciò va lanciato prima.

Una chiave già pubblicata va **revocata**: cancellarla dal repository non basta.

Le caselle degli enti pubblici citate come fonti sono ammesse per dominio
(`EMAIL_DOMAINS` in `src/epah_diagnosis/public_content.py`).

## Quando si prepara il sito

`epah sito prepara` si ferma, senza toccare `site/`, se una pagina, un CSV, un JSON o il
testo di un PDF contiene uno di questi problemi, oppure se trova un tipo di file non
previsto (per esempio `.xlsx`). `--solo-controllo` fa la stessa verifica senza pubblicare.

Le pagine che non hanno già una regola propria ricevono una Content Security Policy:
non possono caricare contenuti da altri siti né inviare dati all'esterno.

## Quando si scaricano le fonti

I download accettano solo indirizzi HTTPS, anche dopo un reindirizzamento. Le richieste
che contengono una chiave (revisione delle schede) non seguono nessun reindirizzamento.

## Questionario

`epah questionario controlla` rifiuta un identificativo che contiene un codice fiscale,
anche con omocodia o dopo un `_`, oppure un IBAN.

## Limite noto

Al 28/12/2026 Pillow 13.0.0 ha una vulnerabilità senza versione corretta
(CVE-2026-137940). Riguarda le divisioni di `ImageMath`, che questo progetto non usa.
Aggiornare Pillow quando esce la correzione.
