# Verifica manuale della fonte DPR 412/1993, Allegato A

Fonte `dpr412_annex_a` in `config/sources.json` (gradi giorno e zona climatica
normativi, indicatore `heating_degree_days`).

## Perché la verifica è manuale

Dal novembre 2026 il Source monitor settimanale (issue #175) segnalava la fonte come
«current source is not reachable», senza alcun codice HTTP: la connessione dai server
di GitHub Actions non riceve risposta. Lo stesso accade da altri server fuori dall'Italia.
La pagina invece si apre normalmente da un browser in Italia: il sito del Dipartimento
delle Finanze rifiuta gli accessi automatici o esteri, il link non è cambiato.

Per questo la fonte è marcata `"checks": ["manual"]`: il monitor non la interroga e la
riporta come «manuale» con la data dell'ultima verifica (`last_manual_check`). Se la data
manca o ha più di 365 giorni il monitor torna a segnalarla come errore.

## Verifica del 13/12/2026

- Pagina aperta dal manutentore da un browser in Italia, all'URL registrato in
  `config/sources.json` (`data_url`).
- Titolo: «Decreto del Presidente della Repubblica del 26/08/1993 n. 412 – Allegato A –
  Tabella dei gradi/giorno dei Comuni italiani raggruppati per regione e provincia».
- Pubblicato in Gazzetta Ufficiale n. 242 del 14 ottobre 1993, supplemento ordinario.
- Versione mostrata: in vigore dal 09/08/2016, modificata dal Decreto del 27/06/2016,
  articolo 1.
- Confronto con `data/reference/climate_dpr412_green_community.csv`: per tutti i 27
  Comuni zona climatica, gradi giorno e altitudine della casa comunale coincidono con la
  tabella della pagina (27 su 27). Tra questi anche Levone (E, 2779 GG, 353 m) e Locana
  (F, 3273 GG, 613 m).

Nessun valore, definizione o stato di verifica dell'indicatore è stato modificato.

## Come ripetere la verifica

1. Aprire da un browser in Italia l'URL `data_url` della voce `dpr412_annex_a`.
2. Controllare che la pagina mostri ancora l'Allegato A e la data di entrata in vigore.
3. Confrontare le righe dei 27 Comuni con il CSV di riferimento.
4. Aggiornare `last_manual_check` in `config/sources.json` (file protetto: la PR richiede
   `Data-change: yes` e `Data-evidence`, vedi `docs/data_change_protection.md`) e annotare
   qui l'esito.
