# Taratura continua delle linee di squadra — preregistrazione del controllo (08/12/2026)

Scritta prima di calcolare qualunque numero. Il controllo si esegue **una volta sola**
(`v5_taratura_exam_20261208`, codice `backend/app/services/cecchino_v5/taratura_exam.py`,
`GET /api/cecchino/v5/taratura-exam?start=true`). Nessuna quota entra nel calcolo.

## Perché

Il 07/12/2026 l'utente ha notato che quasi tutte le giocate di squadra escono al 73% con quota minima 1,44. La causa:
la probabilità del modello si corregge con quanto è successo in passato a **fasce di 5 punti**, e ogni probabilità
dentro la stessa fascia riceve lo stesso valore (per i tiri in porta della squadra di casa, fra 70% e 75% → 73,12%).
Giocate diverse mostrano lo stesso numero, e a parità decide una differenza minuscola fra le fasce.

Richiesta dell'utente dell'08/12/2026 («sì, allora procedi»): passare a una taratura senza gradini, dopo aver
controllato sui dati passati che le probabilità restino fedeli ai risultati.

## Cosa cambia

- **Oggi (a gradini)**: probabilità tarata = valore della fascia in cui cade la probabilità del modello.
- **Continua**: il valore di ogni fascia vale al **centro** della fascia; fra due centri si passa in linea retta da un
  valore all'altro; sotto il primo centro e sopra l'ultimo vale il valore della fascia estrema.

Le tabelle restano le stesse (V5.3 per tiri in porta, angoli e cartellini; fase 2 per i tiri, tutte costruite sulle
stagioni 2023/24 e 2024/25). Non si stima nessun parametro nuovo. Modello, dispersioni e regola della scheda («la linea
più probabile che paga ancora 1,41, con almeno il 65%») non cambiano.

## Dati del controllo

- Statistiche di squadra: tiri in porta, tiri, angoli, cartellini; linee del totale, della casa e dell'ospite.
- Il modello dal vivo di oggi (`playable.team_breakdown`), ricalcolato per ogni partita con quello che si sapeva prima.
- **Esame**: stagione 2025/26. **Conferma**: 2026/27 fino al giorno prima del lancio. Tutte e due fuori dalle stagioni
  con cui sono state costruite le tabelle.
- Partite con entrambe le squadre ad almeno 5 partite precedenti nella stagione (come negli esami fase 2 e V5.3).

## Giudizio, statistica per statistica

Una statistica **passa** se, tutte vere:

1. **Non sbaglia di più**: sull'esame la differenza media per partita fra la log-loss a gradini e quella continua,
   su tutte le linee, è positiva con il limite inferiore al 90% sopra zero.
2. **Conferma**: sul 2026/27 la stessa differenza media non è negativa.
3. **Le giocate restano fedeli**: scegliendo per ogni partita la linea come fa la scheda (la più probabile fra 65% e
   74,5% con la taratura continua), le giocate dell'esame sono almeno 200 e le vinte distano dalla probabilità
   dichiarata al più 3 punti.
4. **Fedele anche nel dettaglio**: dividendo le linee dell'esame con probabilità continua fra 60% e 80% in fasce di
   2,5 punti, nessuna fascia con almeno 300 linee ha vinte e dichiarato distanti più di 4 punti.

Solo misura, non criterio: quanti valori diversi escono fra le giocate (a gradini e continua), quanto spesso cambia la
linea scelta, come si dividono le giocate fra casa, ospite e totale, se le tabelle crescono sempre.

## Cosa succede dopo

- **Passa**: per quella statistica la taratura continua si attiva dal vivo. La versione della lista cambia
  (`v5_live_v5_20261208`) per poter distinguere le giocate di prima e di dopo.
- **Non passa**: quella statistica resta a gradini.
- **La prova della scheda non riparte**: modello e regola sono gli stessi; cambia solo il numero dichiarato, che diventa
  più preciso. Le giocate già sigillate restano com'erano.
- **I colpi scelti non cambiano**: usano già la probabilità del modello senza fasce.
- **I mercati dei giocatori non cambiano**: hanno una taratura loro, già continua.

## Limite dichiarato

Non allarga molto il ventaglio: la scheda continua a scegliere la linea più probabile che paghi 1,41, quindi le
giocate di squadra restano fra il 65% e il 74,5%. Si distribuiscono dentro quella fascia invece di cadere tutte sullo
stesso valore.

## Registro delle modifiche

- 08/12/2026, prima di scrivere il codice del controllo e senza nessun risultato: precisato che la taratura continua,
  dove passa, vale per tutto ciò che usa quella probabilità (scheda, giocabili in osservazione, verdetto della
  partita), non solo per la scheda. Ai bordi delle soglie qualche linea in osservazione può entrare o uscire.
- 08/12/2026, dopo il primo lancio. Il controllo ha prodotto numeri **solo per i tiri** (passa, risultato salvato in
  `TARATURA_CONTINUA_RISULTATO.json`). Per tiri in porta, angoli e cartellini ha trovato **0 partite**: non è un esito,
  è un errore di programma. Dal vivo il modello V5.3 prepara le forze e poi lascia andare l'elenco delle partite per
  non occupare memoria; il controllo leggeva quell'elenco vuoto. Corretto **solo il caricamento** (le partite si
  rileggono dallo stesso storico del modello). Regole, soglie, stagioni e tabelle non cambiano. Si rilancia **solo per
  quelle tre statistiche**; i tiri non si rifanno. Nessun numero su tiri in porta, angoli e cartellini è stato visto
  prima del rilancio.
