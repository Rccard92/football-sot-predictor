# Esami M1b, F1, P1 — risultato (05/12/2026 notte)

Eseguiti una volta dopo la preregistrazione (`M1B_F1_P1_PREREGISTRAZIONE.md`, commit 3a49b8cb), in 14,5 secondi.
Prima metà 01/10–08/11/2026, seconda metà 09/11–04/12/2026.

## M1b — taratura delle linee alte dei tiri (stimata ora, giudizio solo in avanti dal 06/12)

Stimata su 16.215 titolari. Parametri congelati nel codice (`player_markets.M1B_PARAMS`):

| Mercato | a | b | Linee ≥ 40% prima: vinte / stimate | Errore di taratura prima → dopo (sugli stessi dati) |
|---|---|---|---|---|
| Almeno 2 tiri | 0,158 | 0,939 | 60,2% / 54,5% (3.625) | 3,3 → 1,7 punti |
| Almeno 3 tiri | 0,301 | 1,099 | 54,6% / 45,9% (474) | 1,3 → 0,6 |
| Almeno 4 tiri | 0,151 | 1,102 | 69,8% / 44,6% (43) | 0,6 → 0,3 |
| Almeno 5 tiri | −0,120 | 1,106 | 40,0% / 44,6% (5) | 1,0 → 0,2 |
| Almeno 2 tiri in porta | −0,289 | 0,909 | 43,6% / 45,3% (140) | 0,8 → 0,5 |

Il "dopo" è sugli stessi dati della stima: non prova niente. Si giudica sulle partite dal 06/12 a 300 linee con
p' ≥ 40% per mercato (`GET /api/cecchino/v5/m1b-forward?start=true`), con il profitto alla quota Bet365.

## F1 — falli commessi del giocatore

Scelta sulla prima metà: quota del giocatore × falli attesi della squadra con **k = 5** e **arbitro a peso pieno
(delta = 1)**, binomiale negativa r = 8 (almeno 1), r = 2 (almeno 2); almeno 3: vince il riferimento A.

| Mercato | Taratura | Linee ≥ 50%: vinte / stimate | Contro A (IC 95%) | Esito |
|---|---|---|---|---|
| Almeno 1 fallo | 2,4 punti | **65,7% / 65,2%** (4.939) | −0,008 … +0,059 | **passa** |
| Almeno 2 falli | 1,2 punti | 57,9% / 54,5% (121) | −0,009 … +0,053 | non passa: poche linee ≥ 50% |
| Almeno 3 falli | 0,8 punti | nessuna linea ≥ 50% | = A | non passa |

L'arbitro conta (delta 1 scelto su 0 e 0,5), ma il guadagno sul riferimento senza squadra né arbitro tocca lo zero.

## P1 — parate del portiere titolare

Scelta sulla prima metà, per tutte le linee: **S2 = tiri in porta attesi dell'avversaria (V5) × quota di parate del
campionato**, binomiale negativa r = 8 (2+, 3+) e r = 4 (4+, 5+). 812 portieri nella seconda metà.

| Mercato | Taratura | Linee ≥ 50%: vinte / stimate | Contro la media del campionato (IC 95%) | Esito |
|---|---|---|---|---|
| Almeno 2 parate | 2,9 punti | **77,1% / 74,5%** (811) | **+0,008 … +0,056** | **passa** |
| Almeno 3 parate | 2,2 punti | **62,4% / 61,6%** (516) | −0,004 … +0,054 | **passa** |
| Almeno 4 parate | 1,6 punti | 55,1% / 56,3% (78) | +0,001 … +0,051 | non passa: poche linee ≥ 50% |
| Almeno 5 parate | 3,0 punti | 42,9% / 54,5% (7) | +0,005 … +0,057 | non passa |

## Dal vivo (come preregistrato, dal 05/12 notte)

- **Scala tiri (M1b, in prova)**: per i titolari, i gradini 2+…5+ tiri e 2+ tiri in porta con p' ≥ 35%, quota minima
  e quota Bet365 accanto; sigillata per ogni giocatore la linea più alta con p' ≥ 50% (al massimo 6), `prob_m1b_*`.
- **Almeno 1 fallo (F1)**: titolari con p ≥ 60%, al massimo 4, quota Bet365 "Player Fouls Committed", `prob_f1falli_*`.
- **Parate (P1)**: i due portieri, la linea più alta tra 3+ e 2+ con p ≥ 60%, quota Bet365 "Goalkeeper Saves",
  `prob_p1parate_*`. Esito dalle parate della squadra.
- Tutto in osservazione, sigillato con la quota Bet365 quando c'è; verifica in avanti a 300 linee (vinte ≥ p − 3 punti)
  e profitto alla quota Bet365.
