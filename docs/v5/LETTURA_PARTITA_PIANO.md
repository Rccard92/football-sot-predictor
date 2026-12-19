# Lettura della partita — piano per l'analista AI della V5 (19/12/2026)

Solo V5. Diario analisi, Progressioni e il resto non vengono toccati.

## Perché

Le parole dell'utente, 19/12, dopo un video TikTok su Roma-Juve: «quello che vedi nel video è tutto quello che
dovrebbe fare il Cecchino, senza che io lo debba scoprire mentre scrollo su TikTok». Vuole che la V5 gli dica da sola:
oggi c'è questa partita, arbitra lui, questi giocatori sono già stati ammoniti, questo giocatore ha tirato in porta in
tutte le ultime partite, una squadra va forte e l'altra no, ti consiglio questo.

Oggi l'analista AI della V5 non lo fa. Giudica soltanto le giocate già sigillate (confermo, dubbio, scarto) con sei
controlli: tra questi non c'è l'arbitro. E non racconta la partita.

## Cosa conta davvero: misurato prima di scrivere il piano

Un video come quello mette tutto sullo stesso piano. La lettura del Cecchino deve invece separare i fatti che hanno
peso da quelli che sono solo racconto. Il criterio è semplice: se si divide la storia di un arbitro o di un giocatore
in due metà (partite pari e partite dispari), un tratto vero si ripete nelle due metà. Il caso no.

Misurato il 19/12 sui dati del Cecchino, sola lettura:

| Tratto | Campione | Ripetibilità tra le due metà | Cosa vuol dire |
|---|---|---|---|
| Quanto un giocatore viene ammonito | 7.224 giocatori con almeno 40 partite | 0,57 | **pesa**: è un tratto vero |
| Quanto è severo un arbitro, in totale | 299 arbitri con almeno 40 partite | 0,54 | **pesa** (la V5 lo usa già) |
| Arbitro più duro con gli ospiti che con la casa | stessi 299 arbitri | 0,08 | **racconto**: quasi tutto caso |
| Un arbitro «ce l'ha» con un giocatore | 11.864 coppie con almeno 6 partite | 0,00 | **racconto**: caso puro |

Quindi «Colombo ha ammonito Cristante 5 volte» è vero, ma non dice niente sulla partita di stasera più di quanto già
dicano la severità di Colombo e la frequenza con cui Cristante viene ammonito. La lettura lo può citare come
curiosità, ma non può usarlo come motivo di una giocata.

## Cosa vedrai

Sotto ogni partita della V5 che l'analista ha letto, un riquadro «Lettura del Cecchino». Esempio con Roma-Juve:

> **Arbitro Colombo**: tra i più severi della Serie A (5,0 punti cartellino a partita contro 4,45 della lega, in 63
> partite). La V5 ne tiene conto (+8%).
> **Juventus**: molto corretta in questa stagione (19 gialli in 15 partite, 3 o più cartellini solo 2 volte). Con
> Colombo, a Firenze, ne ha presi 3.
> **Giocatori sotto la lente**: Cristante ammonito nel 22% delle partite, Malen tiro in porta in 5 delle ultime 5.
> **Precedenti**: negli ultimi 6 Roma-Juve la Juve non ha mai preso più di 2 cartellini.
> **Curiosità, non pesa**: Colombo ha ammonito Cristante 5 volte in 12 partite.
> **Cosa giocherei**: Juventus under 2,5 cartellini (V5 75%), confermo. Oppure: oggi niente, perché...

Ogni riga dice se il fatto **pesa** o è solo **racconto**.

## Fasi

Ogni fase si chiude da sola e si vede nel sito. Si passa alla successiva solo con il tuo sì.

### Fase 1 — I fatti della lettura nel dossier (backend, nessuna chiamata API nuova)

Il dossier che l'analista legge oggi ha le giocate, il modello, le ultime 5 partite e la formazione. Si aggiungono, con
dati che sono già nel database:

1. **Arbitro**: partite, punti cartellino a partita contro la lega, il fattore che la V5 usa, le partite già arbitrate
   alle due squadre in questa stagione.
2. **Giocatori sotto la lente** (titolari probabili): gialli e falli in stagione, percentuale di partite con
   ammonizione; strisce degli ultimi 5-10 match (tiri in porta, gol); minuti.
3. **Forma**: risultati, gol fatti e subiti, posizione in classifica.
4. **Precedenti**: ultimi 6 scontri diretti con tiri, tiri in porta, angoli e cartellini.
5. **Curiosità**: giocatore contro questo arbitro, arbitro in casa e in trasferta. Sempre con l'etichetta «non pesa».

I giocatori si contano per identificativo, non per nome: nel 2026/27 lo stesso giocatore compare con due grafie (per
esempio «B. Cristante» e «Bryan Cristante», stesso id 778).

### Fase 2 — L'analista scrive la lettura e la vedi nella scheda

- Lo strumento MCP che salva i giudizi accetta anche la lettura: 4-8 punti, ognuno segnato «pesa» o «racconto», e
  «cosa giocherei» (linee della V5 con la loro probabilità) oppure «oggi niente» con il motivo. Niente è obbligatorio.
- Una colonna nuova nella tabella dei resoconti dell'analista (migrazione, id alembic di massimo 32 caratteri).
- Nella pagina V5, sotto la partita, il riquadro «Lettura del Cecchino», aperto o chiuso. Controllo a 375, 768 e 1280
  pixel prima di pubblicare.
- La lettura non cambia mai probabilità, giocate sigillate o prova della scheda.

### Fase 3 — L'arbitro entra nei controlli dell'analista

- Settimo controllo «arbitro» nel protocollo: la severità dell'arbitro va d'accordo con la giocata dei cartellini?
- Nuovo canone di esposizione «arbitro»: la partita ha un consiglio di cartellini mostrato e l'arbitro è tra i più
  severi o i più permissivi (fattore della V5 oltre ±8%). Roma-Juve sarebbe entrata così.
- La prova dell'analista è in corso (94 giudizi): la modifica va scritta nel registro della preregistrazione e vale
  solo per i giudizi successivi. La misura della prova resta la stessa.

### Fase 4 — «Cosa giocherei» si misura

Se l'analista consiglia una linea che non è tra le giocate sigillate, quel consiglio si salva con la probabilità della
V5 e si chiude con il risultato. Ha una prova sua, scritta prima di cominciare: vince più di quanto stima il modello,
anche nel caso peggiore? Senza questa prova i consigli dell'analista restano opinioni.

### Fase 5 (facoltativa) — Mercato «giocatore ammonito»

Oggi la scheda V5 non ha questo mercato. Ingredienti con peso vero: frequenza con cui il giocatore viene ammonito,
severità dell'arbitro, falli subiti dall'avversario, minuti attesi. Esame una sola volta, scritto prima (sviluppo fino
al 2024/25, esame 2025/26, conferma 2026/27). Entra nella scheda solo se passa. Prima va verificato che bet365.it lo
offra nei 16 campionati.

### Fase 6 (facoltativa) — L'avviso al mattino

Un'attività pianificata alle 8:30 lancia «analizza le partite di oggi»: le letture sono pronte quando giochi la mattina,
con una notifica della V5. Limite: l'attività gira nell'app Claude sul tuo PC, quindi l'app deve essere aperta.

## Cosa non si fa

- Nessun fattore arbitro diviso tra casa e trasferta, nessun numero «giocatore contro arbitro» nel modello: misurati,
  sono caso.
- Nessun cambio alla misura della prova dell'analista o della scheda.
- Niente in Diario, Progressioni o altre schede.

## Decisioni per l'utente

1. Partire con le fasi 1 e 2 (quello che vedi), poi la 3.
2. Fase 4: misurare i consigli dell'analista con una prova sua (consigliato).
3. Fase 5: lanciare l'esame del mercato «giocatore ammonito».
4. Fase 6: avviso al mattino con attività pianificata.
