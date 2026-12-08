# Prova della scheda V5 per mercato — preregistrazione (07/12/2026)

Scritta prima di vedere gli esiti dei consigli sigillati da qui in avanti. Le regole non cambiano a prova in corso:
una modifica va scritta nel registro in fondo, con data e motivo, e vale solo per i consigli sigillati dopo.

## Perché

Dal 07/12/2026 la card «Cosa ti propone la V5» di Cecchino Today dà una giocata per mercato (scheda, docs/v5/LIVE_REGOLE.md).
La prima versione chiamava «in prova» ogni mercato con meno di 50 consigli chiusi e lo giudicava solo sulla taratura
(vinte ≥ stima − 5 punti). Con 50 esiti il margine è di circa ±13 punti: si scoprono solo i disastri e il profitto non
si misura. Questa prova la sostituisce.

## Cosa si misura

Per ognuno degli 8 mercati della scheda (tiri, tiri in porta, angoli, cartellini di squadra; tiri, tiri in porta,
falli del giocatore; parate del portiere), una giocata per partita:

- il consiglio sigillato `cons_<mercato>`, mostrato o nascosto (angoli e cartellini si sigillano anche se esclusi);
- per le partite senza consiglio sigillato, dal 05/12/2026, la linea sigillata della stessa famiglia (stessa statistica,
  squadra o giocatore) con la probabilità più alta fra quelle che passano la stessa regola della scheda (probabilità ≥
  65%, quota ≥ 1,41, probabilità × quota ≥ 1,05). Sono giocate sigillate prima della partita come i consigli: è dato in
  avanti, non storico rigiocato.

Contano gli esiti vinta/persa (i rimborsi no). Ogni giocata ha:

- **stima**: la probabilità sigillata;
- **quota usata**: la quota trovata davvero e registrata nella scheda prima del calcio d'inizio (vedi sotto) se c'è,
  altrimenti la quota sigillata (Bet365/Betfair, oppure la quota minima 1,05 / probabilità quando il book non la quota).
  Il profitto con la quota minima è un'ipotesi («se trovi almeno la minima»): la card mostra quante giocate hanno una
  quota vera;
- **profitto**: quota usata − 1 se vinta, −1 se persa.

## Regole del giudizio (per mercato, su tutti i suoi esiti, ricalcolate a ogni nuovo esito)

Intervalli a una coda al 90% (z = 1,2816): Wilson per la percentuale vinta, approssimazione normale per il profitto medio.

1. **Sotto 100 esiti**: in prova. Si mostra, tranne angoli e cartellini (esclusi finché non reggono).
2. **Da 100 esiti, bocciatura anticipata**: il mercato è bocciato se anche il caso migliore è sotto la stima (limite alto
   della percentuale vinta < stima media) oppure se anche il caso migliore perde (limite alto del profitto medio < 0).
3. **A 300 esiti, giudizio**: promosso se
   - **taratura**: percentuale vinta ≥ stima media − 3 punti, e
   - **profitto**: limite basso del profitto medio > 0 (guadagna anche nel caso peggiore al 90%).

   Altrimenti bocciato.
4. Il giudizio si ricalcola sempre su tutti gli esiti: un mercato promosso torna bocciato se smette di reggere, uno
   bocciato a 100 può tornare in prova se gli esiti successivi lo riportano sopra le soglie (si legge comunque l'ultima
   situazione, non la prima).
5. Un mercato bocciato non dà consigli (la giocata si sigilla lo stesso come «nascosta», per continuare a misurarlo).

## Quota trovata

Sulle giocate della scheda già sigillate e mostrate, chi usa Cecchino Today può scrivere la quota che ha trovato sul
proprio bookmaker, solo prima del calcio d'inizio. Vale l'ultima registrata. Senza quota trovata vale la quota sigillata.

## Qualità della singola giocata

Ogni consiglio sigillato porta un bollino se i dati sono scarsi:

- **storico corto** (mercati di squadra): una delle due squadre ha meno di 10 partite nella forza dinamica della statistica;
- **arbitro non noto** (cartellini);
- **formazione probabile** (mercati del giocatore e parate): sigillato prima della formazione ufficiale.

Si misurano a parte le giocate con bollino e senza. Regola: in un mercato con almeno 50 esiti con bollino e 50 senza, se
quelle con bollino vincono più di 5 punti meno di quelle senza, da lì in avanti le giocate con bollino non si mostrano
(si sigillano nascoste). Le giocate della famiglia usate per riempire la prova non hanno bollino e non entrano in questo confronto.

## Dove si legge

Ogni riga della scheda mostra lo stato: in prova (n su 300, vinte, stima, profitto, quota vera), promosso o bocciato
con i numeri. Le stesse cifre arrivano dall'indirizzo della scheda (`/api/cecchino/v5/today-fixture/{id}`, campo `scheda`).

## Stato alla registrazione (07/12/2026 pomeriggio, regola vecchia sugli stessi dati)

Tiri di squadra 28 su 36, tiri in porta di squadra 28 su 37, angoli 6 su 12, cartellini 7 su 17, tiri del giocatore 7 su 19,
tiri in porta del giocatore 13 su 19, falli 11 su 17, parate 15 su 22. Nessun mercato a 100.

## Registro delle modifiche

- 08/12/2026 — **taratura continua delle linee di squadra** (versione `v5_live_v5_20261208`, controllo in
  `TARATURA_CONTINUA_RISULTATO.md`: passano tiri in porta, tiri, angoli e cartellini). La probabilità dichiarata dei
  consigli di squadra non è più il valore della fascia di 5 punti ma passa in linea retta fra i centri delle fasce.
  Modello, regola del consiglio (la linea più probabile che paga ancora 1,41, con almeno il 65%) e soglie della prova
  non cambiano. **La prova non riparte**: i consigli sigillati prima restano com'erano e si contano insieme ai nuovi; la
  versione permette di separarli. Vale solo per i consigli sigillati dopo.
- 08/12/2026 — **solo mercati che si giocano su Bet365** (richiesta dell'utente; `bet365_markets.py`). In un
  campionato dove Bet365 non ha un mercato, il consiglio di quel mercato non si mostra più: si sigilla come «nascosta»
  con il motivo, e continua a contare nella misura del mercato come le altre nascoste. Escluso da subito solo ciò che è
  certo: in **Serie B** tiri di squadra, tiri in porta di squadra, falli del giocatore e parate (sito letto il
  08/12/2026 e nessuna quota Bet365 in 110 partite dal 01/10). Per gli altri campionati si procede come se ci fosse
  tutto: l'utente segnala con il pulsante «Non c'è su Bet365» quando un mercato manca, e la lista si aggiorna dopo
  verifica. Soglie e regole della prova non cambiano; vale per i consigli sigillati dopo.
