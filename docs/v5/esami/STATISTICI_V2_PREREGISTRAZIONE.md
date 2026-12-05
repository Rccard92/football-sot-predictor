# Preregistrazione — V5 specialisti statistici v2

Scritta il 05/12/2026, **prima** di calcolare qualsiasi risultato di questo esame sulle quote registrate.

## Perché

Dal vivo (23/10–04/12) gli specialisti statistici hanno CLV senza margine intorno a −5% e una probabilità media
superiore di 7-15 punti alla frequenza reale delle giocate. Sono stati diagnosticati tre problemi.

1. **Storico fermo.** La V5 legge solo `cecchino_lab_matches`, aggiornato l'ultima volta con partite fino al
   21/10/2026. Da allora la forza delle squadre e le medie dei campionati sono ferme.
   Le partite V4 (`cecchino_v4_fixtures.stats_json`, dal 20/09) hanno le stesse statistiche: su 336 partite in
   comune lo scarto medio è 0,12 tiri, 0,05 tiri in porta, 0,04 angoli e 0,05 gialli. Hanno inoltre l'arbitro
   nell'80% delle partite, contro il 38% del Lab.
2. **Linee estreme.** La regola attuale prende, tra tutte le linee (fino a 10 per mercato), quella con
   probabilità prudente × quota più alta. Così sceglie le linee dove il modello si scosta di più dal book, cioè
   le code della distribuzione, dove l'errore del modello è massimo. Ad esempio gli angoli totali sono stati
   giocati a quota media 2,62 con il 39% di vinte.
3. **Manca lo specialista dei tiri totali**, anche se Bet365 li quota in 6 campionati, da 23,5 a 31,5.

## Dati

- **Partite.** Partite V4 dei 16 campionati dal 20/09/2026 al 04/12/2026, con tutti questi requisiti:
  - finite (FT/AET/PEN), con `stats_json`;
  - entrambe le squadre mappate sullo storico (`home_team_history`, `away_team_history`);
  - almeno un'istantanea `mattina` Bet365 o Betfair presa il giorno della partita (ora di Roma). Le quote
    usate sono quelle del mattino, perché si gioca al mattino.
- **Quota presa.** Per ogni book si usa l'ultima istantanea `mattina` del giorno della partita.
- **Chiusura.** Si usa l'istantanea `chiusura` dello stesso book della quota presa.
- **Gol attesi** (per γ). Si usa l'ultima previsione V4 `goals` calcolata prima del calcio d'inizio, come dal vivo.
- **Sviluppo**: partite dal 20/09 al 31/10/2026. **Esame**: partite dal 01/11 al 04/12/2026, valutate una sola volta.

## Probabilità (nessuna quota entra qui)

Il modello comune è quello della v1 (`docs/v5/esami/STATISTICI_V1_PREREGISTRAZIONE.md`), con i parametri dal vivo di
`constants.py`. Si confrontano due storici, sempre usati solo con le partite precedenti al giorno della partita:

- **M1** — come oggi dal vivo: solo `cecchino_lab_matches` dal 01/07/2023.
- **M2** — Lab + partite V4 con `stats_json`. Quando la stessa partita è in entrambi (stessa divisione, giorno,
  casa, ospite) vale la riga del Lab. Se una squadra V4 non è mappata si usa il suo nome V4.

**Nuovo specialista Tiri totali** (statistica `shots`, linee totali 18,5–36,5 e per squadra 6,5–20,5):

- stessi parametri dei tiri in porta: k = 20, γ = 0,25, δ = 0;
- dispersioni r_squadra e r_totale stimate sul Lab 2024/25 (fuori dalla finestra delle quote), con
  r = Σμ² / Σ((x − μ)² − μ) e i limiti 5 ≤ r ≤ 500;
- le attese μ sono quelle del modello con γ = 0. Lo stesso stimatore si riporta anche per i tiri in porta,
  come controllo rispetto alle costanti in uso.

Probabilità prudente come oggi: 0,5 + 0,8 × (p − 0,5).

## Regole di giocata (le quote decidono solo quando si gioca)

Comuni a tutte: quota fra 1,50 e 3,00, probabilità prudente × quota ≥ 1,03, una giocata per partita e per
specialista (quella con il punteggio più alto), con la quota migliore fra Bet365 e Betfair.

- **R0** — come oggi: tutte le linee ammesse.
- **R1** — solo la linea principale di ogni mercato (totale, casa, ospite). È la linea con le quote over e
  under più vicine fra loro nell'istantanea Bet365, oppure Betfair se Bet365 non c'è; si gioca il lato migliore.

## Misure

- **Profitto**, primo riferimento:
  - CLV senza margine = quota presa × probabilità senza margine alla chiusura − 1;
  - ROI a quota presa (1 unità a giocata);
  - percentuale di vinte contro probabilità prudente media.
  Le misure principali usano tutte le giocate, senza massimo giornaliero, per avere più campione. Il massimo
  di 5 al giorno si riporta a parte.
- **Diagnosi, non decide nulla.** Log-loss sulle linee principali di M1, M2, della probabilità senza margine
  del mattino e di quella di chiusura. Dice se il modello sa qualcosa che il book non sa già.

## Scelta sullo Sviluppo e Esame

1. Per ogni specialista (Tiri totali, Tiri in porta, Angoli, Cartellini), sullo Sviluppo si sceglie fra
   M1/M2 × R0/R1 la combinazione con il CLV senza margine medio più alto, fra quelle con almeno 30 giocate.
   In caso di parità vince M2/R1.
2. Sull'Esame la combinazione scelta rende lo specialista **consigliato** se valgono tutte e quattro:
   1. almeno 30 giocate;
   2. CLV senza margine medio > 0;
   3. ROI > 0;
   4. |probabilità prudente media − frequenza di vinte| ≤ 5 punti.
3. Chi non passa resta (o torna) in **osservazione**: lista calcolata e registrata ma non consigliata. Vale
   anche per Tiri in porta, oggi consigliato.
4. **Lo storico fresco M2 va dal vivo per tutti gli specialisti** se la sua log-loss media sulle linee
   principali dell'intera finestra non è peggiore di quella di M1. È una correzione di dati, non una scelta di
   strategia.
5. La regola R1 va dal vivo solo per gli specialisti in cui è stata scelta sullo Sviluppo.

Con circa 600 partite nell'Esame il campione resta piccolo: un passaggio è un permesso a giocare con piccole
puntate e a continuare a misurare, non una prova definitiva.
