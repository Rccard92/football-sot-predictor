# Esame M1 — motore giocatori v1: tiri e tiri in porta di ogni titolare (preregistrazione)

Scritto il 05/12/2026 prima di eseguire l'esame (`v5_m1_motore_giocatori_20261205`,
`GET /api/cecchino/v5/m1-player-engine-exam?start=true`, codice `backend/app/services/cecchino_v5/player_engine.py`).
Nessuna quota entra nel calcolo. Primo passo del piano "motore giocatori" (punto 2).

## Perché

C2 stima ogni giocatore da solo (ritmo per 90 × difesa avversaria) e regge solo per "almeno 1 tiro". Bet365 paga
quasi nulla su quella linea (AZ–PSV 05/12: 1,01–1,22): il profitto possibile sta in 2+ e 3+ tiri, dove C2 non era
tarato. M1 lega il giocatore alla sua squadra e alla formazione:

- **quota del giocatore** sui tiri della squadra mentre è in campo;
- **tiri attesi della squadra** dalla V5 (forza dinamica di attacco e difesa, casa/trasferta, arbitro dove conta);
- **formazione**: se oggi mancano titolari che di solito tirano molto, la loro parte si ridistribuisce sugli altri in
  misura beta da stimare (beta = 1: la squadra tira come sempre; beta = 0: la squadra perde tutti i tiri di chi manca).

## Dati

Stagione 2026/27, 16 campionati, solo il passato rispetto al giorno della partita. Titolari non portieri con almeno
450 minuti prima della partita (come C2). Esito: tiri e tiri in porta del giocatore nella partita (vuoto = 0).

## Varianti

- **A (C2, riferimento)**: lambda = ritmo per 90 ristretto verso il ruolo × minuti attesi / 90 × difesa avversaria.
- **S (quota di squadra)**: quota_i = (tiri_i + K × quota del ruolo) / (esposizione_i + K), con esposizione = somma
  su ogni partita di tiri della squadra × minuti del giocatore / 90; K = 3 partite della squadra media del campionato.
  lambda = quota_i × tiri attesi della squadra (V5) × minuti attesi / 90.
- **SL (quota di squadra + formazione)**: come S, moltiplicata per (S_solito / S_oggi)^beta, dove S_oggi = somma di
  quota × minuti attesi / 90 dei titolari di oggi, S_solito = media della stessa somma sulle ultime 6 formazioni della
  squadra (almeno 4), con le quote di oggi; rapporto limitato tra 0,7 e 1,4. beta in {0; 0,5; 1}.
- **Distribuzione**: Poisson o binomiale negativa con dispersione r in {8; 4; 2}.

Stesse regole per i tiri in porta (quota sui tiri in porta della squadra, attesa V5 dei tiri in porta).

## Mercati

Tiri almeno 1, 2, 3; tiri in porta almeno 1, 2.

## Regola di giudizio (fissata ora)

Per ogni mercato, variante (A, S, SL con beta) e distribuzione si scelgono sulla **prima metà, 01/10–08/11/2026**, con
la log-verosimiglianza media. Si giudica una sola volta sulla **seconda metà, 09/11–04/12/2026**. Un mercato passa se:

1. errore medio di taratura (fasce di 10 punti) ≤ **3 punti**;
2. le linee con probabilità ≥ 50% (almeno **300**) vincono almeno la probabilità media **meno 3 punti**.

Riportati senza decidere: guadagno di log-verosimiglianza della scelta contro A (intervallo bootstrap al 95% per
partita, 1.000 ricampionamenti, seme 20261205); beta scelto e cosa implica per i tiri della squadra quando mancano
titolari importanti (partite con S_oggi / S_solito sotto 0,9: tiri attesi contro tiri veri della squadra).

## Cosa succede dopo

- **Passa**: il mercato entra nella scheda partita con la formazione ufficiale, al posto o accanto a C2, con
  probabilità, quota minima e **quota Bet365 di confronto** (tabella `cecchino_v4_player_odds`, dal 05/12/2026).
  Sigillato in osservazione; la verifica in avanti usa le quote vere: a 300 linee chiuse le vinte devono essere almeno
  la probabilità media meno 3 punti, e si riporta il rendimento alla quota Bet365 (probabilità × quota).
- **Non passa**: nulla cambia dal vivo; si scrive dove sbaglia e si decide il passo successivo.
- beta < 1 scelto sulla prima metà è il primo dato a favore dell'idea che le assenze pesanti tolgono tiri alla
  squadra: si userà nel punto 3 (totali di squadra dai giocatori), con un esame suo.
