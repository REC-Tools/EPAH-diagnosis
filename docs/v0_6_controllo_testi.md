# Controllo dei testi (v0.6.1)

**A chi serve:** a chi scrive i report dell'assistenza tecnica EPAH e a chi rilegge pagine e schede.

La regola del progetto è: niente graduatorie, punteggi o stime delle famiglie in povertà energetica.
Questo comando trova le frasi che potrebbero contraddirla e dice dove sono:

```powershell
uv run --locked epah report testi "C:\percorso\report.docx"
uv run --locked epah report testi
```

Il primo controlla un file, il secondo pagine e schede dell'ultima run riuscita. Si possono indicare più file
o cartelle, nei formati `.docx`, `.html`, `.pdf`, `.md` e `.txt`. I file restano sul computer e non cambiano.

| Segnalazione | Esempio segnalato | Esempio ammesso |
|---|---|---|
| Graduatoria | "Alfa è il Comune più vulnerabile" | "Non è una graduatoria" |
| Punteggio | "Il punteggio di Alfa è alto" | "Nessun punteggio composito" |
| Prevalenza | "Il 12 % delle famiglie è in povertà energetica" | "Non misura la povertà energetica" |
| Nesso causale | "Il freddo provoca più decessi" | "I due valori sono alti negli stessi Comuni" |

## Limiti

- Cerca parole, non significati. Una segnalazione può essere infondata: **decide una persona**.
- Nessuna segnalazione non vuol dire che il testo sia corretto: una frase può suggerire una classifica con altre parole.
- Una negazione vale fino a "ma", "però" e simili o fino a una nuova affermazione; nelle frasi lunghe può sbagliare.
- Le regole sono per l'italiano. Non legge immagini e grafici.
- Una frase ripetuta su più pagine compare una volta, con il numero dei punti.
