# Esame C1 — chi scende in campo cambia i tiri? (preregistrazione)

Scritto il 05/12/2026 prima di eseguire l'esame (`v5_c1_formazioni_20261205`, `GET /api/cecchino/v5/c1-lineup-exam?start=true`,
codice `backend/app/services/cecchino_v5/lineup_exam.py`). Nessuna quota entra nel calcolo.

## Dati

Stagione 2026/27, 16 campionati: 2.286 partite finite dal 07/08 con formazione ufficiale e statistiche di ogni giocatore
(minuti, tiri, tiri in porta). Un tiro vuoto per un giocatore che ha giocato vale 0 (API-Football scrive vuoto invece di 0).

## Cosa si misura

Per ogni squadra e partita, **solo con le partite precedenti al giorno della partita**:

1. ritmo di ogni giocatore per 90 minuti, ristretto verso la media del suo ruolo (portiere, difensore, centrocampista,
   attaccante) nel campionato: `(tiri + 5 × media ruolo) / (minuti/90 + 5)`, cioè 5 partite intere di peso alla media;
2. indice della formazione = somma dei ritmi degli 11 titolari;
3. riferimento = media dell'indice delle ultime 6 formazioni della squadra (almeno 4), con gli stessi ritmi di oggi;
4. **R = indice / riferimento**, limitato tra 0,6 e 1,6.

L'attesa dal vivo della V5 per l'attacco della squadra (forza dinamica, arbitro: `playable.breakdown`) si moltiplica
per R^alpha.

## Regola di giudizio (fissata ora)

- alpha in {0; 0,25; 0,5; 0,75; 1} si sceglie sulla **prima metà, 01/10–08/11/2026**, con la log-verosimiglianza
  binomiale negativa media (dispersione dal vivo `r_team`).
- Si giudica una sola volta sulla **seconda metà, 09/11–04/12/2026**, per tiri e tiri in porta separatamente. Passa se:
  1. alpha scelto > 0;
  2. il guadagno di log-verosimiglianza per partita ha limite inferiore dell'intervallo al 95% (bootstrap per partita,
     1.000 ricampionamenti, seme 20261205) **sopra zero**;
  3. con la regola delle linee probabili (la più esigente con probabilità tarata ≥ 70%) sull'attesa corretta, le linee
     vinte sono almeno la probabilità tarata media **meno 3 punti**.
- Angoli: corretti con l'indice dei tiri, **solo riportati**, non decidono.

## Cosa succede dopo

- **Passa**: dal vivo, quando c'è la formazione ufficiale (circa un'ora prima), le attese di tiri e/o tiri in porta della
  squadra si correggono con R^alpha e il verdetto si aggiorna. Le giocate già sigillate restano com'erano; le nuove si
  sigillano come specialista a parte, per misurarle in avanti.
- **Non passa**: nulla cambia dal vivo; i numeri si scrivono nel risultato e si decide il passo successivo
  (assenze previste al mattino, avversaria, ruoli).

## Prima dell'esame, correzione dati (non è una scelta di modello)

Il 05/12 si è visto che 500 partite 2026/27 su 2.291 avevano una squadra non collegata allo storico (neopromosse e
retrocesse con nome API diverso, es. "Hull City" / "Hull"): la V5 le trattava come squadre senza passato. Il job
`team_map` (ogni 15 minuti, nessuna chiamata API) le collega confrontando le partite presenti sia nel Lab sia in V4
(stesso campionato, giorno ±1, stesso risultato, avversaria già collegata; almeno 5 partite concordi e 75% dei casi).
L'esame gira dopo questa correzione.
