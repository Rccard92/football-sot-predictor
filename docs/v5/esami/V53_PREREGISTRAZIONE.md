# Preregistrazione — V5.3: arbitro storico, scalino di serie, attese incrociate

Scritta il 07/12/2026, prima di costruire ed eseguire l'esame (`v5_53_exam_20261207`,
`GET /api/cecchino/v5/v53-exam?start=true`). L'esame si esegue **una volta sola**. Dopo aver visto il risultato non si
cambiano griglie, soglie o stagioni.

## Perché

Diagnosi del 07/12/2026 (sola lettura, medie semplici sulle ultime 20 partite, 16 campionati dal 2021):

- **Arbitro**: lo storico del Lab ha l'arbitro solo nei 4 campionati inglesi. Le partite V4 (`cecchino_v4_fixtures`)
  lo hanno per circa 31.000 partite dal 2021 in tutti i campionati. Fuori dall'Inghilterra, fra il quinto di arbitri
  più larghi e il quinto più severi passano 4,0 contro 5,0 punti cartellino a partita. Oggi il modello li vede uguali.
- **Cambio di serie**: nelle prime 10 partite una neopromossa è stimata 1,08 in attacco (tiri) e fa 0,91; concede 1,11
  contro 0,91 stimato. Per le retrocesse vale l'inverso (0,92 → 1,08). La forza passa da una serie all'altra senza scalino.
- **Statistiche incrociate**: per i tiri in porta lo storico dei tiri pesa 0,54 contro 0,28 dello storico dei tiri in
  porta; per gli angoli i tiri pesano 0,37 contro 0,27; per i cartellini i falli pesano 0,43 contro 0,19.
- **Casa e trasferta separate per squadra**: nessun segnale (−0,01 / 0,02 / −0,04). Non entra.

Non si ripropone quello che ha già fallito un esame: formazione nei totali di squadra (C1) e gol attesi (gamma 0).

## Dati

- Storico Lab dal 2021/22 più le partite V4 finite del 2026/27 (come dal vivo).
- Arbitro: dal Lab dove c'è, altrimenti dalla partita V4 con stesso campionato, giorno e squadre.
- Falli di squadra: dal Lab (`home_fouls`, `away_fouls`) e dalle statistiche V4.
- **Sviluppo** 2023/24 e 2024/25. **Esame** 2025/26. **Conferma** 2026/27 fino al giorno dell'esecuzione.
- Partite valutate come nella fase 2: entrambe le squadre con almeno 5 partite precedenti nella stagione e nel campionato.

Avvertenza: il 2025/26 è già stato l'esame della fase 2 (non è servito a scegliere nulla, ma è stato guardato una
volta). Per questo c'è la conferma sul 2026/27 e il giudizio finale resta la prova della scheda sulle giocate sigillate.

## Riferimento

Il modello dal vivo: forza dinamica della fase 2 (tiri e tiri in porta H12 k5, angoli e cartellini H24 k20, corretta
per l'avversaria), arbitro solo sui cartellini con peso 0,5 e restringimento 10, con il solo arbitro del Lab.

## Le tre componenti e le loro griglie

**A — Arbitro (solo cartellini).** Chiave dell'arbitro = paese + iniziale del nome + cognome senza accenti. Fattore =
((somma dei rapporti precedenti + S) / (partite precedenti + S)) ^ delta. Griglia: delta 0,5 / 0,75 / 1 × S 10 / 20,
più «come oggi».

**B — Scalino di serie (tutte le statistiche).** All'inizio di una stagione la squadra che cambia serie o che entra
nello storico prende uno scalino:

- *promossa* e *retrocessa* (giocava l'anno prima in un'altra serie dello stesso paese): la forza di attacco e di difesa
  si moltiplica per lo scalino della statistica;
- *nuova* (non ha partite nella stagione precedente, e la serie non è alla sua prima stagione nello storico): parte
  dallo scalino invece che da 1.

Gli scalini (attacco e difesa, per statistica e per tipo) si stimano sulle entrate delle stagioni 2022/23–2024/25:
media dei rapporti reali nelle prime 10 partite divisa per la media della forza stimata prima della prima partita;
servono almeno 100 partite-squadra, altrimenti lo scalino è 1; valori ammessi fra 0,6 e 1,6. Il valore di partenza resta
anche come punto verso cui si restringe la forza, e a ogni stagione successiva nella stessa serie torna a metà strada
verso 1. Griglia: nessuno scalino / scalino con tutto il peso del passato / scalino con il passato a metà peso.

**C — Attese incrociate.** La forza usata per una statistica è la media geometrica pesata fra la sua e quella di una
statistica d'appoggio: tiri in porta ← tiri, angoli ← tiri, cartellini ← falli. I tiri non hanno appoggio. La forza dei
falli usa gli stessi parametri dei cartellini (H24 k20, corretta). Griglia del peso dell'appoggio: 0 / 0,25 / 0,5 / 0,75.

## Scelta sullo sviluppo

Per ogni statistica, in ordine A → B → C: si prova la griglia della componente tenendo ferme le scelte già fatte e si
tiene il valore con la log-loss più bassa sullo sviluppo (stesse linee della fase 2); a parità, il più semplice. La
dispersione della binomiale negativa si ristima sullo sviluppo per ogni variante. Se per una statistica tutte le scelte
sono «come oggi», quella statistica non cambia e non si esamina.

## Giudizio

Una statistica **passa** se, tutte e tre vere:

1. **Esame 2025/26**: la differenza media per partita (log-loss di oggi − log-loss V5.3) è positiva e il suo limite
   inferiore al 90% (media − 1,645 errori standard) è sopra zero.
2. **Conferma 2026/27**: la stessa differenza media non è negativa.
3. **Taratura**: fasce di taratura costruite sullo sviluppo; nel 2025/26 le linee scelte con probabilità tarata ≥ 70%
   sono almeno 200, lo scarto medio fra stimato e reale è entro 3 punti e nessuna fascia con almeno 100 linee supera 5 punti.

Solo misura, non criterio: quanto contribuisce ogni componente, lo scarto medio fra reale e atteso per stagione, le
partite di inizio stagione (squadre con meno di 5 partite), i cartellini sulle partite V4.

## Cosa succede dopo

- Statistica che passa: la sua attesa V5.3 (con dispersione e taratura dell'esame) può andare dal vivo per i **mercati di
  squadra** (tiri, tiri in porta, angoli, cartellini), solo dopo il sì dell'utente. Da quel giorno la prova della
  scheda di quei mercati riparte da zero.
- I motori dei giocatori (tiri, falli, parate) restano sulle attese di oggi finché non hanno una loro verifica.
- Statistica che non passa: resta com'è. Nessun secondo tentativo sugli stessi dati.
