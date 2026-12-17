# Regole del 16/12/2026 · riferimento unico

Fonti: «Prompt unico tool 16 dic» di Giovanni (CF), le risposte di Giovanni del 17/12 e le verifiche sul codice e sui dati.
Questo file è l'unico riferimento per i controlli di consegna. Se un messaggio successivo lo contraddice, la differenza
va chiarita prima di toccare il codice.

## 0 · Cose da non perdere (valgono per tutto)

- La pagina Progressioni attuale resta com'è. Fanno eccezione solo i punti del Capitolo 2 (etichetta), del Capitolo 3
  (cassa dopo) e il tetto giornaliero per analista, deciso il 17/12.
- Il Diario analisi resta com'è: tabella, schede, checklist, CLV, chiusure, avvisi, foto. Fa eccezione solo la Parte B.
- Le casse attuali degli analisti non si toccano. Le API in lettura esistenti restano com'erano: si aggiungono campi,
  non se ne tolgono.
- Dati vecchi: non si cancellano e non si modificano. Questo vale anche per le risposte già salvate su allenatore,
  assenze e motivazione.

## A · Progressioni Segni X e Segni X PT

| Voce | X finale (`DRAW`) | X PT (`DRAW_PT`) |
|---|---|---|
| Quota minima | ≥ 3,00 | > 2,00 (da 2,01) |
| Quota massima | nessuna | nessuna |
| Modalità alla partenza | soldi veri | carta (passa ai soldi veri dopo 300 gare, lo decide l'amministratore) |
| Cassa del ciclo | 20% della cassa all'inizio del ciclo | uguale |
| Base | 2% della cassa del ciclo (0,4% della cassa), fissa per tutto il ciclo | uguale |
| Dopo una persa / una vinta | + metà base / − un quarto di base, mai sotto la base | uguale |
| Nulla o rinviata | puntata restituita, la prossima resta uguale, la gara non conta nel ciclo | uguale |
| Ciclo | 10 gare chiuse (nulle escluse); stop +20% / −30% della cassa del ciclo | uguale |
| Stop generale | cassa ≤ 70% della cassa iniziale → pausa fino alla conferma dell'amministratore | uguale |
| Tetto della singola puntata | 10% della cassa | uguale |
| Esposizione | 10%; l'amministratore la può alzare a 12, 15, 18 o 20%, mai oltre | uguale |

- **Casse:** due progressioni per analista, ognuna con la sua cassa, che non si toccano mai tra loro né con le altre
  progressioni. Una giocata del Diario sta in una sola progressione.
- **Inserimento:** dal Diario, come oggi. Valgono queste regole:
  - solo prima del calcio d'inizio; niente giocate live;
  - una sola giocata per gara e per progressione;
  - la quota presa e il book sono quelli del Diario (campo obbligatorio dal 09/11);
  - la puntata la calcola il tool e l'analista non la può cambiare;
  - un'eccezione del Diario, salvata con il suo motivo, entra nella progressione (risposta 3 del 17/12).
- **Puntata a catena** (risposta 1 del 17/12):
  - Gli esiti muovono la «prossima puntata» nell'ordine in cui le gare chiudono.
  - A parità di minuto di chiusura conta l'orario d'inizio, poi l'ordine di inserimento.
  - Una gara nuova prende la prossima puntata calcolata sugli esiti chiusi; le gare in gioco non la cambiano.
- **Cicli** (risposta 2 del 17/12):
  - I cicli si contano in ordine di chiusura.
  - Una gara ancora in gioco quando il ciclo si chiude conta nel ciclo in cui chiude: il suo utile e il suo esito
    vanno al ciclo nuovo.
- **Stop:** si controllano alla chiusura di ogni gara, in questo ordine: stop win, stop loss, 10 gare.
- **Decisioni tecniche** (approvate da Giovanni il 17/12):
  - Arrotondamenti al centesimo, metà in su. Cassa del ciclo e base sono arrotondate; metà base e un quarto di base si
    calcolano dalla base arrotondata (base 4,01 € → +2,01 € e −1,00 €).
  - La «prossima puntata» della catena non è limitata dal tetto. Il tetto del 10% limita solo la somma giocata.
  - Il momento di chiusura è quello in cui il tool vede la gara finita: controllo ogni 2 minuti a pagina aperta,
    altrimenti ogni 10 minuti.
  - In pausa per stop generale, le gare in gioco si chiudono normalmente e quelle nuove sono bloccate.
- **Pagina:** due riquadri per analista e una riga per giocata (N, data, gara, quota, book, puntata, esito, profitto,
  cassa, CLV), più il registro dei cicli. CLV = quota presa × probabilità di chiusura senza margine − 1.
- **API in lettura:** `/api/analyst-journal/progressioni-segni-x` e `/api/analyst-journal/progressioni-segni-xpt`.

### Tetto giornaliero per analista (risposta 5 del 17/12)

- Conta le giocate con soldi veri messe in progressione: quella attuale più la Segni X. La X PT sulla carta non conta.
- Si conta per giorno della partita (Europe/Rome). Una schedina da 2 gare vale 1 giocata e conta nel giorno della
  sua prima gara.
- Il tetto è 5 per Cristian e nessuno per gli altri. Lo imposta l'amministratore.
- La sesta giocata entra solo come eccezione, con il motivo. Il Diario resta libero.

## A · Capitolo 2 · Etichetta rossa «SOTTO 1,45»

- Nessun blocco. L'etichetta rossa va su ogni giocata con quota presa < 1,45 e si vede in tre posti: tabella del
  Diario, scheda della gara, riga della progressione.
- Report mensile, per analista: la riga «Giocate sotto 1,45» e la riga «Giocate da 1,45 in su», con numero, vinte,
  resa in unità e in euro. Lo stesso conto compare nella pagina Progressioni, nel riquadro di ogni analista.

## A · Capitolo 3 · Pagina Progressioni attuale

- La colonna «Cassa del mattino» si chiama già «Cassa al salvataggio» dal 07/12. Nell'API il campo resta
  `bank_morning` e se ne aggiunge uno con il nome giusto.
- «Cassa dopo» va calcolata in ordine di chiusura delle gare. La cassa finale non cambia.

## A · Book e quota migliore (risposta 4 del 17/12)

- Nessun campo nuovo: quota presa e book del Diario esistono già e sono obbligatori dal 09/11. Le 18 giocate senza book
  sono 17 del 5–9/11, salvate prima della regola, più la Kayserispor - Bodrum inserita a mano il 07/12.
- Nel report mensile si aggiunge il confronto tra la quota presa e la quota Bet365 letta dal tool, divisa per book.

## B · Notizia dell'ultima ora

- Una sola domanda obbligatoria, «Notizia dell'ultima ora?», per tutte le giocate (carta, soldi veri e live), con
  quattro risposte: No · Assenza già nota · Formazione a sorpresa · Altra notizia. Con una risposta diversa da No serve
  un testo obbligatorio.
- Le domande Allenatore, Assenze e Motivazione escono dal modulo. Le risposte vecchie restano nel database e
  nell'export.
- **Titolare abituale:** titolare in almeno 6 delle ultime 10 gare di campionato giocate prima della gara.
- **Portiere abituale:** almeno 7 su 10. Se nessuno ci arriva, «portieri in alternanza».
- **Pulsante «Cerca notizie»:** tre riquadri, A assenze, B formazioni, C Google News (5 titoli per squadra, ultime 48
  ore). Ogni riquadro mostra il suo stato: dati presenti, nessun dato, campionato non coperto, errore della fonte.
  - La quota al clic è quella di Bet365 letta in automatico, con il book indicato (risposta 4 del 17/12).
  - Le letture che consumano API a pagamento non sono raggiungibili con la chiave personale in sola lettura.
- **Proposta automatica:** se manca il portiere abituale o mancano 2 o più titolari abituali, il tool propone
  «Formazione a sorpresa» (formazioni uscite) o «Assenza già nota» (assenza dal riquadro A); altrimenti propone «No».
  Il tool salva sia la proposta sia la scelta.
- **Conto mensile** per risposta, per analista e per tutti insieme: numero, quota media, vinte e vinte attese, resa
  in euro e in percentuale, CLV, quota al clic contro chiusura, avviso «campione piccolo» sotto le 50 giocate.
- Nessuna fonte esterna blocca il salvataggio. Le notizie non si riassumono con un'intelligenza artificiale.

### Come è fatto (17/12)

- **Dove si salva:** `analyst_entries.news_json` (colonna nuova): risposta, testo, proposta, «cambiata sì/no», riassunto
  del clic, versione «notizia v1». Ogni clic su «Cerca notizie» è una riga di `analyst_news_searches`: ora e quota del
  clic le scrive il server, non la pagina. La ricerca vale solo per lo stesso analista e la stessa partita; se il segno
  è un altro, la quota al clic non vale per quella giocata.
- **Le tre domande di prima** escono dal modulo, ma `answers_json` resta (vuoto per le giocate nuove) e le sue tre colonne
  restano nell'export, accanto alle colonne nuove della notizia.
- **Chiamate:** al massimo 3 per clic (formazioni della gara più lo storico che manca in una sola chiamata, assenze,
  quote), con una cache di 5 minuti per partita, quindi due analisti sulla stessa gara spendono una volta sola. Il
  tetto è di 300 chiamate al giorno (job `analyst_news`); oltre il tetto i riquadri scrivono il motivo e la quota è
  quella del mattino.
- **Copertura del fornitore:** se il campionato non ha formazioni o assenze presso API-Football, il riquadro scrive
  «campionato non coperto» e non si spende la chiamata. Nelle giocate degli ultimi 30 giorni (fino al 17/12), 93 su 143
  sono in campionati senza assenze presso il fornitore: lì il riquadro A sarà quasi sempre «campionato non coperto».
- **Storico corto:** con meno di 6 gare di campionato nessuno può essere titolare abituale. Il tool lo scrive («storico
  corto») e non dà allarmi.
- **Quota al clic:** Bet365 letta in quel momento. Se non arriva, si usa la quota del mattino, scritta come tale.
- **Da decidere:** il feed di Google News riporta la dicitura «uso personale, non commerciale». Prima di usarlo con
  più analisti va deciso se va bene. Il riquadro C si può spegnere senza toccare gli altri due.

## Registro delle decisioni

| Data | Decisione | Fonte |
|---|---|---|
| 16/12 | Prompt unico, parti A e B | Giovanni |
| 17/12 | Catena; gare in gioco al ciclo nuovo; nessuna quota massima; quota Bet365 al clic; tetto di Cristian | Giovanni, risposte 1-5 |
| 17/12 | Nessun campo doppio quota/book: esiste già, obbligatorio dal 09/11 | verifica sul codice, confermata da Giovanni |
