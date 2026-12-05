# Esami M1b, F1, P1 — tiri alti, falli del giocatore, parate del portiere (preregistrazione)

Scritto il 05/12/2026 sera prima di eseguire qualunque calcolo (codice
`backend/app/services/cecchino_v5/player_markets.py`). Nessuna quota entra nel calcolo delle probabilità: le quote
Bet365 servono solo a dire quando e quanto, e a misurare il profitto (probabilità × quota).

## Perché

- "Almeno 1 tiro" vince come stimato (M1 passato) ma Bet365 lo paga 1,01–1,22: probabilità × quota sotto 1. Bet365
  quota per ogni giocatore **da 1 a 9 tiri** ("Home/Away Player Shots"): il profitto possibile sta su 3+, 4+, 5+.
  M1 su quelle linee è **troppo prudente** con chi tira tanto (3+: stimato 34,6%, vinto 48,9%). → **M1b**.
- Bet365 quota anche i **falli commessi** del giocatore (1+…5+) e le **parate del portiere** (2+…6+). Abbiamo per ogni
  giocatore i falli commessi e per ogni squadra le parate, più l'arbitro di quasi ogni partita. → **F1** e **P1**.

## M1b — taratura di M1 sulle linee alte (giudizio solo in avanti)

Il risultato di M1 sulle linee 2+ e 3+ è già stato visto: la correzione si stima su quei dati e si giudica **solo su
partite future**.

- Modello: M1 come dal vivo (quota di squadra, formazione con beta 0,5, minuti attesi). Distribuzione: binomiale
  negativa r = 8 per 2+ tiri, r = 2 per 3+, 4+, 5+ tiri e per 2+ tiri in porta (scelte di M1; 4+ e 5+ come 3+).
- Correzione per mercato: p' = σ(a + b · logit(p)), a e b stimati per massima verosimiglianza su **tutti** i titolari
  01/10–04/12/2026. I valori si scrivono nel codice e non si toccano più (commit nel documento del risultato).
- Mercati: tiri 2+, 3+, 4+, 5+; tiri in porta 2+.
- Giudizio in avanti, partite **dal 06/12/2026** con formazione ufficiale, ricalcolate con i soli dati precedenti a
  ciascuna partita e i parametri congelati. Si giudica un mercato quando ha **300 linee con p' ≥ 40%**. Passa se:
  1. errore medio di taratura (fasce di 10 punti) su tutte le sue linee ≤ **3 punti**;
  2. le linee con p' ≥ 40% vincono almeno la p' media **meno 3 punti**.
  Riportato senza decidere: profitto alla quota Bet365 di chiusura delle linee con p' ≥ 40% che la hanno (intervallo
  bootstrap al 95% per partita).
- Nel frattempo, in osservazione nella scheda partita: "scala tiri" dei titolari con p' ≥ 35% per 2+…5+, quota minima
  1,05 / p' e quota Bet365 accanto. Si sigilla per ogni giocatore la linea più alta con p' ≥ 50% (al massimo 6 per
  partita), con la quota Bet365 quando c'è.

## F1 — falli commessi del giocatore

- **Falli attesi della squadra**: media del campionato (casa/trasferta, solo partite precedenti) × falli fatti dalla
  squadra × falli subiti dall'avversaria (ultime 30 partite, ristrette verso 1 con k partite) × fattore arbitro^delta
  (falli totali nelle sue partite precedenti / media, ristretto con 10 partite). Dati: 2026/27, partite V4 finite;
  si valuta solo con almeno 30 partite precedenti nel campionato (vale anche per P1).
- **Quota del giocatore** sui falli della squadra mentre è in campo, ristretta verso il suo ruolo con 3 partite della
  squadra media (come M1). lambda = quota × falli attesi della squadra × minuti attesi / 90.
- **Riferimento A**: falli per 90 del giocatore ristretti verso il ruolo (5 partite da 90') × minuti attesi / 90,
  senza squadra, avversaria e arbitro.
- Varianti: k ∈ {5; 10; 20}, delta ∈ {0; 0,5; 1}, distribuzione Poisson o binomiale negativa r ∈ {8; 4; 2}.
- Mercati: almeno 1, 2, 3 falli. Titolari non portieri con almeno 450 minuti prima della partita.

## P1 — parate del portiere titolare

- Esito: parate della sua squadra nella partita (statistica di squadra; il portiere titolare gioca quasi sempre 90').
- **S1**: parate attese dall'indice delle parate (media del campionato × parate della squadra × parate che
  l'avversaria costringe a fare, ristrette con k).
- **S2**: tiri in porta attesi dell'avversaria dalla V5 (forza dinamica) × quota di parate sui tiri in porta subiti
  nel campionato (solo partite precedenti).
- Varianti: S1 con k ∈ {5; 10; 20} oppure S2; distribuzione Poisson o binomiale negativa r ∈ {8; 4; 2}.
- Mercati: almeno 2, 3, 4, 5 parate.

## Regola di giudizio di F1 e P1 (fissata ora, come M1)

Per ogni mercato la variante si sceglie sulla **prima metà, 01/10–08/11/2026**, con la log-verosimiglianza media; si
giudica una sola volta sulla **seconda metà, 09/11–04/12/2026** (mai guardata per falli e parate). Passa se:

1. errore medio di taratura (fasce di 10 punti) ≤ **3 punti**;
2. le linee con probabilità ≥ 50% (almeno **300**) vincono almeno la probabilità media **meno 3 punti**.

Riportati senza decidere: guadagno contro il riferimento (F1: A; P1: media del campionato), intervallo bootstrap al 95%
per partita (1.000 ricampionamenti, seme 20261205); delta scelto (quanto conta l'arbitro).

## Cosa succede dopo

- **F1 / P1 passano**: nuovo blocco nella scheda partita con la formazione ufficiale (falli: titolari con p ≥ 60%, al
  massimo 4 per partita; parate: i due portieri, la linea più alta con p ≥ 60%), quota minima 1,05 / p e **quota Bet365
  di confronto**; sigillati in osservazione con la quota Bet365 quando c'è. Verifica in avanti a 300 linee come M1.
  F1 è anche il primo mattone del punto 4 (cartellini: falli → cartellini, arbitro).
- **Non passano**: nulla dal vivo; si scrive dove sbagliano.
