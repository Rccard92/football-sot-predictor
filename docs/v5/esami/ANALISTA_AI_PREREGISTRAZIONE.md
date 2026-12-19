# Analista AI della V5 — protocollo e prova, preregistrazione (08/12/2026)

Scritta prima del primo giudizio. Le regole non cambiano a prova in corso: una modifica va scritta nel registro in
fondo, con data e motivo, e vale solo per i giudizi dati dopo.

## Perché

La V5 stima le giocate dai numeri (medie del campionato, forza delle squadre, arbitro). Non vede quello che nei numeri
non c'è: assenze dell'ultima ora, turnover prima di una coppa, motivazioni, meteo, cambio di allenatore. E non si
accorge dei propri errori di dati (squadra collegata male, storico fermo). Nel Diario questo ultimo pezzo lo fanno
Giovanni e Cristian. Qui lo fa un analista AI: Claude, dalla chat, collegato al Cecchino con l'MCP. Nessun costo di
token dentro il Cecchino.

L'analista non cambia mai la probabilità del modello, la giocata sigillata, la prova della scheda o i suoi numeri. Dà
solo un giudizio scritto su ogni giocata della scheda, prima del calcio d'inizio. Diario e Progressioni non c'entrano:
tabelle, indirizzi e strumenti sono solo della V5.

## Quali partite vede: i canoni di esposizione

Di sabato le partite sono 80: l'analista non può leggerle tutte. Il Cecchino sceglie a monte, solo dai suoi dati di
prima della partita, quelle dove il modello è più fragile. Le altre non vengono esposte all'MCP.

Una partita si espone se ha **almeno un consiglio mostrato** della scheda e **almeno uno** di questi cinque canoni:

1. **assenze**: gli assenti in formazione facevano almeno il 20% dei tiri della squadra nelle ultime 10 partite, oppure
   due titolari abituali (titolari in almeno 3 delle ultime 5) sono fuori. Un infortunato da mesi non conta: la squadra
   gioca già senza di lui e i numeri lo sanno.
2. **calendario**: una delle due squadre ha un'altra partita nei tre giorni prima o dopo (campionato, coppa, Europa:
   tutte le competizioni che il Cecchino scansiona). È il segnale di turnover e stanchezza.
3. **dati**: un consiglio mostrato ha il bollino «storico corto» o «arbitro non noto», oppure l'ultima partita di una
   squadra nello storico è più vecchia di 21 giorni.
4. **forma**: la linea di un consiglio mostrato di squadra sarebbe uscita al massimo 4 volte su 10 nelle ultime partite
   vere (le ultime 5 di ogni squadra; servono almeno 5 partite), mentre il modello la stima sopra il 65%. Modello e
   campo dicono cose diverse: serve capire perché.
5. **rotazione**: il giocatore di un consiglio mostrato è partito titolare al massimo 2 volte nelle ultime 5 della sua
   squadra.

**Tetto**: al massimo 15 partite esposte al giorno. Se sono di più passano quelle con più canoni diversi; a pari,
quelle che iniziano prima. Il tetto si può alzare a richiesta («analizzane 30»).

L'utente può sempre chiedere una partita precisa anche se non è esposta. I canoni che la partita soddisfaceva si
salvano insieme al giudizio: a fine prova si vede quali canoni portano a scarti giusti e quali no.

Limite da sapere: i canoni trovano le partite dove il modello è fragile, non quelle dove c'è una notizia. Un
infortunio dell'ultima ora in una partita «tranquilla» resta fuori.

## Cosa giudica

Le giocate della scheda V5 già sigillate (`cons_<mercato>`), mostrate o nascoste, delle partite che prende in esame.
Di una partita presa in esame giudica tutte le giocate sigillate in quel momento: non può sceglierne alcune e saltarne
altre. Se dopo arrivano giocate nuove (i giocatori, con la formazione), le giudica con un secondo invio.

Può saltare partite intere (di sabato sono troppe), ma solo prima del calcio d'inizio: il server rifiuta ogni giudizio
a partita iniziata. Vale l'ultimo giudizio salvato prima del calcio d'inizio.

## Protocollo: i sei controlli, uguali per ogni partita

Per ogni partita l'analista legge il dossier del Cecchino e cerca notizie recenti sul web. Poi segna ogni controllo
con uno di tre valori: `niente` (cercato, nulla da segnalare), `segnalo` (trovato qualcosa che tocca una giocata),
`non_trovato` (non ci sono notizie affidabili: capita spesso nei campionati minori).

1. **assenze**: infortunati, squalificati, giocatori chiave fuori o in dubbio che la formazione del Cecchino non ha.
2. **turnover**: coppa o partita importante nei tre giorni prima o dopo, riposo annunciato dei titolari.
3. **motivazione**: partita senza obiettivi, squadra già salva o già retrocessa, derby, scontro diretto.
4. **meteo**: pioggia forte, vento, neve, campo pesante (conta per tiri, tiri in porta e angoli).
5. **allenatore**: cambio di allenatore o di modulo nelle ultime tre partite.
6. **dati**: i numeri del dossier sono credibili? Squadra giusta, storico aggiornato (ultima partita vicina), arbitro
   giusto, attesa coerente con le ultime partite vere.

Non si guardano le quote per decidere: il giudizio riguarda la partita, non il prezzo.

## Il giudizio di ogni giocata

- **confermo**: nessun controllo tocca questa giocata.
- **dubbio**: c'è qualcosa contro la giocata, ma non abbastanza chiaro o non abbastanza forte.
- **scarto**: c'è un motivo preciso, fuori dai numeri o un errore nei numeri, per cui la giocata vale meno di quanto
  stima il modello. Serve il motivo e una nota con il fatto.

Motivo, uno solo: `assenze`, `turnover`, `motivazione`, `meteo`, `allenatore`, `dati`, `formazione` (il giocatore
della giocata non parte titolare o cambia ruolo), `altro`. Con `confermo` il motivo è `nessuno`.

Un fatto che va a favore della giocata non cambia il giudizio: resta `confermo` e si scrive nella nota.

## Cosa si misura

Sulle giocate giudicate con esito vinta o persa. Per ogni giocata lo scarto è: 1 se vinta, 0 se persa, meno la
probabilità sigillata. Così giocate con stime diverse si confrontano sullo stesso metro.

**Misura principale**: scarto medio delle giocate `confermo` meno scarto medio delle giocate `scarto`. Se l'analista
vede davvero qualcosa, le giocate che scarta vincono meno della loro stima e meno di quelle che conferma: la differenza
è positiva. L'incertezza si calcola per partita (le giocate della stessa partita si muovono insieme), intervallo a una
coda al 90% (z = 1,2816), come nella prova della scheda.

Le giocate `dubbio` si contano e si mostrano, ma non entrano nella misura principale.

## Regole del giudizio sulla prova

1. **Giudizio**: quando ci sono almeno 300 giocate giudicate con esito e almeno 40 di queste sono `scarto`.
   - **Promosso** se il limite basso della differenza è sopra zero: anche nel caso peggiore le scartate vanno peggio
     delle confermate.
   - **Bocciato** altrimenti: le scartate vincono circa quanto le confermate, l'analista non aggiunge nulla.
2. **Troppo pochi scarti**: se a 600 giocate giudicate con esito gli `scarto` sono ancora meno di 40, bocciato come
   filtro: scarta troppo di rado per servire e per essere misurato.
3. Nessun giudizio anticipato, né in bene né in male: prima delle soglie lo stato è «in prova».
4. Finché è in prova il giudizio si mostra nella scheda come informazione («Analista AI, in prova»). La giocata resta
   mostrata e conta nella prova della scheda come tutte le altre.
5. Se promosso, cosa fare delle giocate scartate (nasconderle, segnarle) lo decide l'utente: non scatta da solo.
   Se bocciato, i giudizi non si mostrano più nella scheda.

## Cosa si guarda in più, senza soglia

- confermate e scartate per canone di esposizione: se un canone non porta mai a scarti giusti, si toglie (con una
  riga nel registro);
- vinte e stima per motivo dello scarto (assenze, turnover, ...), per capire dove l'analista vede giusto;
- mostrate e nascoste a parte;
- quanti `segnalo` sul controllo dei dati corrispondono a un errore vero del Cecchino: questo vale anche se il filtro
  viene bocciato, perché sono difetti da correggere.

## Limiti noti

- Non è dimostrato che un'AI aggiunga qualcosa a statistiche tarate: è quello che la prova deve dire.
- Nei campionati minori le notizie sono poche: molti `non_trovato`, pochi scarti.
- Chi giudica sa quali giocate sono mostrate. Non conosce l'esito: il server accetta giudizi solo prima del calcio
  d'inizio.
- I giudizi li dà Claude dalla chat quando l'utente lo chiede (o un'attività pianificata): i giorni senza analisi
  non hanno giudizi e non contano.

## Dove sta

- regole e conti: `backend/app/services/cecchino_v5/analyst.py`; canoni di esposizione: `analyst_exposure.py`;
- tabelle: `cecchino_v5_analyst_reports` (una riga per partita) e `cecchino_v5_analyst_verdicts` (una per giocata);
- strumenti MCP: `cecchino_v5_dossier`, `cecchino_v5_giudica`, `cecchino_v5_analista_prova`.

## Registro delle modifiche

- 08/12/2026, prima del primo giudizio: aggiunti i canoni di esposizione e il tetto di 15 partite al giorno, su
  richiesta dell'utente (troppe partite da analizzare). Nessun giudizio era stato salvato.
- 08/12/2026, prima del primo giudizio: sesto canone «colpo» (la partita ha un colpo scelto,
  `COLPI_SCELTI_PREREGISTRAZIONE.md`); l'analista giudica anche i colpi scelti e le gambe da combo della partita, come
  le giocate della scheda. Il tetto di 15 è un massimo, non un numero da raggiungere: se le partite esposte sono due,
  se ne guardano due. Nessun giudizio era stato salvato.
- 19/12/2026, dopo 94 giudizi, su richiesta dell'utente (lettura della partita, `docs/v5/LETTURA_PARTITA_PIANO.md`):
  1. **settimo controllo «arbitro»** e motivo `arbitro`: la severità totale dell'arbitro va d'accordo con le giocate
     sui cartellini e sui falli? Vale solo per i giudizi salvati da oggi; i 94 di prima restano con sei controlli.
     Casa/trasferta dell'arbitro e giocatore-contro-arbitro non bastano per uno scarto: misurati, sono caso (si
     ripetono 0,08 e 0,00 fra le due metà della storia; la severità totale 0,54).
  2. **canone di esposizione «arbitro»**: la partita ha un consiglio mostrato sui cartellini e il fattore arbitro della
     V5 sui cartellini è oltre ±8%.
  3. **lettura della partita**: con il giudizio l'analista può scrivere 1-10 punti, ognuno «pesa» o «racconto», e
     «giocherei» (0-5 giocate) oppure «niente» con il motivo. Si mostra nella scheda della partita. Non cambia
     probabilità, giocate sigillate, prova della scheda né la misura principale di questa prova (confermate contro
     scartate), che resta identica.
  Nessuna regola della misura principale cambia.

## Consigli dell'analista: prova a parte (scritta il 19/12/2026, prima del primo consiglio)

Un consiglio «giocherei» è una giocata della partita (`play_id`) oppure una linea di squadra scelta dall'analista
(`STAT:<tiri|tiri in porta|angoli|cartellini>:<totale|casa|ospite>:<over|under>:<linea>`). La probabilità non la
mette l'analista: è quella della V5 al momento del consiglio (la giocata sigillata, oppure la linea tarata della V5
come nella scheda). Vale l'ultimo invio prima del calcio d'inizio; quelli sostituiti restano, non attivi.

- **Esito**: quello della giocata, oppure quello della linea sulle statistiche della partita (stesse regole delle
  giocate di squadra). Nulli e senza dati non contano.
- **Misura**: scarto medio = vinta (1/0) meno probabilità della V5, sui consigli chiusi, errore calcolato per partita,
  intervallo a una coda al 90% (z = 1,2816).
- **Giudizio a 150 consigli chiusi**: promosso se il limite basso dello scarto è sopra zero (i consigli vincono più di
  quanto stima la V5 anche nel caso peggiore: la lettura aggiunge qualcosa ai numeri); bocciato altrimenti. Prima dei
  150: in prova, nessun giudizio anticipato.
- **Nessun minimo**: nessun numero di consigli al giorno o a partita; «oggi niente» è una risposta valida e non pesa.
- Si mostrano a parte i consigli che sono giocate della V5 e le linee scelte dall'analista.
- Se promosso, cosa farne (evidenziarli, usarli nelle combo) lo decide l'utente. Se bocciato, la lettura resta come
  racconto ma «Cosa giocherei» non si mostra più.
- Dove sta: `analyst.py` (`proposals_trial`, `judge_proposals`), tabella `cecchino_v5_analyst_proposals`; lo stato è in
  `GET /api/cecchino/v5/analista/prova` (campo `proposte`) e nello strumento MCP `cecchino_v5_analista_prova`.
