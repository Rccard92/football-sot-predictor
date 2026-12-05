# Esame C3 — giocatori al mattino, senza formazione ufficiale (preregistrazione)

Scritto il 05/12/2026 prima di eseguire l'esame (`v5_c3_mattino_20261205`, `GET /api/cecchino/v5/c3-morning-exam?start=true`,
codice `backend/app/services/cecchino_v5/morning_exam.py`). Nessuna quota entra nel calcolo.

## Perché

L'esame C2 ha promosso "almeno 1 tiro" per giocatore, ma solo con la formazione ufficiale (circa un'ora prima). Le
giocate si fanno al mattino: serve sapere se la stessa probabilità regge quando la formazione non c'è ancora.

## Formazione del mattino

Per ogni squadra e partita del 2026/27 (16 campionati), **solo con le partite precedenti al giorno della partita**:

- formazione del mattino = gli 11 titolari dell'**ultima partita di campionato della squadra presente nei dati**
  (le coppe non ci sono: se in mezzo c'è stata una coppa con turnover, si guarda comunque l'ultima di campionato);
- candidati = quei titolari, esclusi i portieri, con almeno 450 minuti in stagione prima della partita;
- gruppo del giocatore: **fisso** se è stato titolare in tutte le ultime 3 partite della squadra, **altro** se no.

## Probabilità

- lambda da titolare = la stessa dell'esame C2 dal vivo (ritmo tiri per 90 ristretto verso il ruolo × minuti attesi da
  titolare / 90 × difesa dell'avversaria della V5);
- per ogni gruppo si misurano **sulla sola prima metà (01/10–08/11/2026)**: quota che parte titolare (s), quota che
  entra dalla panchina (b), quota che non gioca (n), minuti medi di chi entra dalla panchina (m). Restano fissi dopo;
- se non gioca la giocata è rimborsata, quindi la probabilità conta solo chi gioca:
  **p = [s × P(almeno 1 tiro | lambda) + b × P(almeno 1 tiro | lambda × m / minuti attesi)] / (s + b)**, Poisson.

Linee del mattino = candidati con p ≥ 60%, al massimo 8 per partita (le più probabili), come dal vivo.

## Esito di ogni linea

Vinta se il giocatore fa almeno 1 tiro (da titolare o dalla panchina), persa con zero tiri, **nulla se non gioca**
(esclusa dai conti di vinte e taratura, ma contata a parte).

## Regola di giudizio (fissata ora)

Si giudica una sola volta sulla **seconda metà, 09/11–04/12/2026**. Passa se tutte e tre:

1. almeno **300 linee del mattino** non nulle;
2. linee vinte ≥ probabilità media stimata **meno 3 punti**;
3. errore medio di taratura (a fasce di 10 punti, su tutti i candidati non nulli) ≤ **3 punti**.

Riportati senza decidere: quota di linee nulle, quota di linee il cui giocatore parte davvero titolare, risultato per
gruppo (fisso / altro), quante linee per partita, e quante delle linee del mattino coincidono con quelle che C2 avrebbe
dato con la formazione ufficiale.

## Cosa succede dopo

- **Passa**: dal mattino, nella scheda partita, un blocco "Giocatori al mattino: almeno 1 tiro" con probabilità e quota
  minima (1,05 / probabilità), sigillato in osservazione come specialista a parte (`matt_gioc_1` … `matt_gioc_8`) al
  primo giro V5 del giorno; nulla se il giocatore non gioca. Verifica in avanti: a 300 linee chiuse (o al 31/01/2027) le
  vinte devono essere almeno la probabilità media meno 3 punti, altrimenti il blocco esce. Le linee con la formazione
  ufficiale (C2) restano come sono.
- **Non passa**: nulla cambia; i numeri vanno nel risultato (per esempio se il problema sono le linee nulle o i
  giocatori che partono dalla panchina) e si decide il passo successivo.
