# Sito GitHub Pages: dashboard dei 27 Comuni e del singolo Comune

Il sito pubblica l'ultima run riuscita sul PC: una pagina iniziale con la mappa, l'atlante dei 27 Comuni (`atlas/`), le schede comunali (`sheets/`), la revisione
(`review/`), la sintesi PDF e la **Dashboard per Comune** (`comuni.html`).

Sono **bozze tecniche senza approvazione scientifica**: la pubblicazione è una
scelta del manutentore. Ogni pagina ha in alto una barra "BOZZA TECNICA" con i
collegamenti Home · 27 Comuni · Singolo Comune, più "Decisioni" quando esiste la pagina
`atlas/decisioni.html` ([decisioni sugli indicatori](v0_5_decisioni_indicatori.md#dal-sito-pagina-decisioni))
e "Segnali per il questionario" quando esiste la pagina `atlas/segnali.html`
([segnali per scegliere i Comuni del questionario](v0_5_segnali_questionario.md)).
La preparazione si blocca se una pagina non ha la barra, o ne ha più di una.

Barra, menu, caratteri, intestazione e piè di pagina sono uguali in tutte le pagine: li aggiunge
`site_shell_v0_7.py` durante `epah sito prepara`. Valgono solo a schermo. La stampa e le pagine della run
sul PC tengono l'aspetto di [`brand_v0_5.py`](v0_4_identita_visiva.md).

Finché il sito è una bozza, ogni pagina chiede ai motori di ricerca di non mostrarla
(`noindex,nofollow`, scelta del manutentore del 2026-12-29). Chi ha il collegamento la apre
normalmente. È una richiesta, non una protezione, e non si può scrivere dentro PDF, CSV e JSON.
Per togliere la richiesta si modificano `ROBOTS` e il suo controllo in `pages_site_v0_5.py` e le quattro
pagine che la scrivono da sole. `epah sito prepara` aggiunge anche icona e descrizione delle pagine.

## Pagina in inglese
`english.html` (`english_page_v0_7.py`) mostra tutti gli indicatori di un Comune alla volta, con la mediana, l'anno
e la fonte. I valori sono quelli di `atlas/atlas_data.json`; nomi, unità e frasi stanno in
[`v0_7_indicators_en.json`](v0_7_indicators_en.json) e hanno lo stesso significato dei testi italiani. Un indicatore
senza traduzione compare in italiano. Mappe, grafici, note tecniche e schede PDF restano in italiano.

## Pagina iniziale
La pagina iniziale (`site_home_v0_7.py`) apre le altre pagine da tre punti:

- la **mappa** e l'**elenco per Unione Montana** dei 27 Comuni, con una ricerca per nome:
  ogni Comune apre la sua scheda in `comuni.html`;
- gli **indicatori disponibili** divisi per tema: ognuno apre l'atlante già su
  quell'indicatore (`atlas/index.html#<id indicatore>`);
- i **documenti**: schede, sintesi, segnali, decisioni, registro delle evidenze e CSV.

La mappa mostra solo dove si trova un Comune. Non riporta valori, confronti o
graduatorie. La pagina contiene i propri caratteri e non chiama siti esterni.

La pagina iniziale del pacchetto della run, con l'inventario dei file e i manifest,
diventa `documenti.html`. In alto ha la presentazione del sito in inglese e in italiano.
Se la run non riguarda i 27 Comuni della mappa, la pagina del pacchetto resta quella iniziale.

Il collegamento diretto a un indicatore funziona solo negli atlanti creati da questa
versione in poi: prima di preparare il sito va rifatta la run.

## Impostazione (una volta)
1. Su GitHub: Settings → Pages → **Build and deployment → Source: GitHub Actions**.
   Non scegliere i workflow suggeriti (Jekyll o Static HTML): il workflow è già
   nel repository, [`.github/workflows/pages.yml`](../.github/workflows/pages.yml).
2. Lasciare attivo **Enforce HTTPS**; nessun dominio personalizzato serve.

## Aggiornare il sito
```
uv run --locked epah outputs run --data-dir work/dati-reali --allow-incomplete
uv run --locked epah sito prepara --solo-controllo
```
Solo se il controllo riesce:
```
uv run --locked epah sito prepara
```
Solo se è riuscito:
```
git add site
git status
git commit -m "sito: aggiorna" -- site
```
Infine, da solo:
```
git push
```
`epah sito prepara` sostituisce la cartella `site/` con l'ultima run riuscita,
ricrea `comuni.html` con le anteprime delle fonti online di `work/fonti/`
e la pagina `atlas/integrativi.html` ("Indicatori da fonti aperte") con gli indicatori approvati per l'atlante,
toglie i percorsi del PC (`C:\Users\...`), rifiuta le run fallite o con dati di prova
(anche se indicate con `--run-dir`) e si ferma se trova file della
cartella `riservato/` o percorsi locali rimasti. Il push su `main` di file in
`site/` avvia il workflow: dopo un paio di minuti il sito è su
`https://rec-tools.github.io/EPAH-diagnosis/`.

Per sapere prima cosa verrebbe pubblicato, senza toccare `site/`:
`uv run --locked epah sito prepara --solo-controllo`. Il comando esegue gli
stessi controlli e stampa run, stato, numero di pagine HTML e PDF, dimensione
e file per cartella.

Il file `site-manifest.json` elenca gli SHA-256 dei file finali di `site/`,
escluso il manifest stesso. `epah sito prepara` li controlla prima di sostituire
il sito. I manifest copiati dal pacchetto della run riportano
`output_hash_scope: local_run_before_site_preparation`: i loro hash documentano
i file della run locale prima dell'aggiunta delle pagine, dei banner e della
rimozione dei percorsi del PC.

Il push va fatto su `main` (direttamente o con una PR). Il workflow controlla di
nuovo percorsi locali e cartella riservata prima di pubblicare.

## Se la pubblicazione fallisce
GitHub a volte non trova subito il pacchetto del sito appena caricato (errore
`No artifacts named "github-pages" were found`). Il workflow aspetta un minuto e
riprova una volta. Se resta rosso: **Actions → Pubblica il sito (GitHub Pages) →
Run workflow**. Non usare "Re-run jobs", che può creare un secondo pacchetto con lo
stesso nome. Finché la pubblicazione non riesce resta online la versione precedente.

## Cosa non va mai nel sito
- Dati del questionario o qualsiasi file di `work/dati-reali/riservato/`.
- Prevalenze comunali di povertà energetica, classifiche o punteggi compositi.
