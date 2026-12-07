# Sito GitHub Pages: dashboard dei 27 Comuni e del singolo Comune

Il sito pubblica l'ultima run riuscita sul PC: la pagina iniziale degli output,
l'atlante dei 27 Comuni (`atlas/`), le schede comunali (`sheets/`), la revisione
(`review/`), la sintesi PDF e la **Dashboard per Comune** (`comuni.html`).

Sono **bozze tecniche senza approvazione scientifica**: la pubblicazione è una
scelta del manutentore. Ogni pagina ha in alto una barra "BOZZA TECNICA" con i
collegamenti Home · 27 Comuni · Singolo Comune, più "Indicatori integrativi"
quando esiste la [sezione integrativa](v0_5_atlante_integrativi.md)
`atlas/integrativi.html`, e "Decisioni" quando esiste la pagina
`atlas/decisioni.html` ([decisioni sugli indicatori](v0_5_decisioni_indicatori.md#dal-sito-pagina-decisioni)).

## Impostazione (una volta)
1. Su GitHub: Settings → Pages → **Build and deployment → Source: GitHub Actions**.
   Non scegliere i workflow suggeriti (Jekyll o Static HTML): il workflow è già
   nel repository, [`.github/workflows/pages.yml`](../.github/workflows/pages.yml).
2. Lasciare attivo **Enforce HTTPS**; nessun dominio personalizzato serve.

## Aggiornare il sito
```
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete
uv run --locked epah sito prepara
git add site
git commit -m "sito: aggiorna"
git push
```
`epah sito prepara` sostituisce la cartella `site/` con l'ultima run riuscita,
ricrea `comuni.html` con le anteprime delle fonti online di `work/fonti/`
e la sezione `atlas/integrativi.html` con gli indicatori approvati per l'atlante,
toglie i percorsi del PC (`C:\Users\...`) e si ferma se trova file della
cartella `riservato/` o percorsi locali rimasti. Il push su `main` di file in
`site/` avvia il workflow: dopo un paio di minuti il sito è su
`https://rec-tools.github.io/EPAH-diagnosis/`.

Per sapere prima cosa verrebbe pubblicato, senza toccare `site/`:
`uv run --locked epah sito prepara --solo-controllo`. Il comando esegue gli
stessi controlli e stampa run, stato, numero di pagine HTML e PDF, dimensione
e file per cartella.

Il push va fatto su `main` (direttamente o con una PR). Il workflow controlla di
nuovo percorsi locali e cartella riservata prima di pubblicare.

## Cosa non va mai nel sito
- Dati del questionario o qualsiasi file di `work/dati-reali/riservato/`.
- Prevalenze comunali di povertà energetica, classifiche o punteggi compositi.
