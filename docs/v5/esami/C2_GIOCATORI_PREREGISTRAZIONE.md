# Esame C2 — probabilità per giocatore (preregistrazione)

Scritto il 05/12/2026 prima di eseguire l'esame (`v5_c2_giocatori_20261205`, `GET /api/cecchino/v5/c2-player-exam?start=true`,
codice `backend/app/services/cecchino_v5/player_exam.py`), dopo che C1 (formazioni → tiri della squadra) non è passato.
Nessuna quota entra nel calcolo.

## Mercati

Per ogni titolare, portieri esclusi: **almeno 1 tiro in porta**, **almeno 1 tiro**, **almeno 2 tiri**.

## Modello (solo dati prima del giorno della partita, stagione 2026/27)

- Giocatori con almeno 450 minuti giocati prima della partita.
- Ritmo per 90 minuti = (tiri del giocatore + 3 × media del suo ruolo nel campionato) / (minuti/90 + 3).
- Minuti attesi da titolare = (minuti da titolare + 2 × 80) / (partite da titolare + 2).
- lambda = ritmo × minuti attesi / 90; probabilità con Poisson(lambda).
- Variante A: così. Variante B: lambda × difesa dell'avversaria (forza dinamica V5 della statistica).
- Riferimento da battere: stesso calcolo con la sola media del ruolo (chi è il giocatore non conta).

## Regola di giudizio (fissata ora)

Variante scelta sulla **prima metà, 01/10–08/11/2026** (log-loss più bassa). Giudizio una sola volta sulla
**seconda metà, 09/11–04/12/2026**, per mercato. Passa se tutte e tre:

1. errore medio di taratura (fasce di 10 punti, pesato) **≤ 3 punti**;
2. linee "da giocare" (probabilità ≥ 60%), almeno 300: vinte ≥ probabilità media **meno 3 punti**;
3. log-loss migliore del riferimento "solo ruolo", limite inferiore dell'intervallo al 95% (bootstrap per partita,
   1.000 ricampionamenti, seme 20261205) **sopra zero**.

## Cosa succede dopo

- **Passa**: nella scheda partita, con la formazione ufficiale, un blocco "Giocatori" con le probabilità ≥ 60% e la
  quota minima (1,05 / probabilità) da cercare sul proprio bookmaker; sigillate in osservazione come le linee probabili,
  verifica in avanti a 300 linee (vinte ≥ probabilità media − 3 punti).
- **Non passa**: nulla dal vivo.
