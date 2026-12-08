# Taratura continua delle linee di squadra — risultato del controllo (08/12/2026)

Eseguito il 08/12/2026 sul server con le regole di `TARATURA_CONTINUA_PREREGISTRAZIONE.md`. Numeri completi in
`TARATURA_CONTINUA_RISULTATO.json`.

## Esito: passano tutte e quattro le statistiche

| Statistica | Sbaglia meno? (esame 2025/26) | Conferma 2026/27 | Giocate: vinte contro dichiarato | Peggior fascia di dettaglio | Esito |
|---|---|---|---|---|---|
| Tiri in porta | sì: +0,00105 (0,00085 / 0,00125) | +0,00082 | 72,1% contro 72,5% su 5.284 | 1,5 punti | **passa** |
| Tiri | sì: +0,00093 (0,00079 / 0,00106) | +0,00082 | 74,0% contro 73,5% su 5.290 | 0,6 punti | **passa** |
| Angoli | sì: +0,00068 (0,00051 / 0,00086) | +0,00084 | 73,1% contro 72,8% su 5.290 | 0,8 punti | **passa** |
| Cartellini | sì: +0,00072 (0,00052 / 0,00093) | +0,00109 | 71,2% contro 72,1% su 5.105 | 1,0 punti | **passa** |

Le soglie erano: differenza con il limite inferiore sopra zero, conferma non negativa, giocate entro 3 punti dal
dichiarato, nessuna fascia di dettaglio oltre 4 punti. Partite valutate: 5.290 nell'esame e 1.581 nella conferma.

## Cosa cambia nelle giocate (solo misura)

Scegliendo la linea come fa la scheda, sulle 5.290 partite dell'esame:

| Statistica | Valori diversi fra le giocate | Quota del valore più frequente | La linea scelta cambia |
|---|---|---|---|
| Tiri in porta | da 6 a 92 | dal 58% al 5% | nel 52% delle partite |
| Tiri | da 3 a 46 | dal 98% all'8% | nel 75% |
| Angoli | da 5 a 73 | dal 65% al 5% | nel 52% |
| Cartellini | da 6 a 96 | dal 47% al 3% | nel 43% |

Con i gradini il 98% delle giocate sui tiri mostrava lo stesso identico numero; con la taratura continua il valore più
frequente copre l'8%.

**Si corregge anche lo sbilanciamento sul lato**, che veniva solo dai gradini:

| Statistica | A gradini (casa / ospite / totale) | Continua (casa / ospite / totale) |
|---|---|---|
| Tiri in porta | 61% / 6% / 32% | 29% / 27% / 44% |
| Tiri | 0% / 2% / 98% | 30% / 30% / 40% |
| Angoli | 65% / 26% / 9% | 34% / 29% / 36% |
| Cartellini | 7% / 41% / 52% | 19% / 33% / 48% |

## Cosa dice

- La probabilità dichiarata diventa più precisa e diversa da partita a partita, senza perdere fedeltà: in tutte le fasce
  di 2,5 punti fra 60% e 80% lo scarto fra vinte e dichiarato resta sotto 1,6 punti.
- Il guadagno è piccolo (un millesimo di log-loss): la taratura continua **non fa vincere di più**, rende onesto e
  leggibile il numero e toglie le scelte fatte per differenze minuscole fra le fasce.
- Le giocate di squadra restano fra il 65% e il 74,5%, come previsto: è la regola della scheda (la linea più probabile
  che paga ancora 1,41), non la taratura.
- Sui cartellini le giocate con la taratura continua vincono il 71,2% contro il 73,0% di quelle a gradini: sono linee
  diverse, e restano entro la soglia rispetto al dichiarato (−0,9 punti).

## Trasparenza

Il primo lancio ha prodotto numeri solo per i tiri. Per tiri in porta, angoli e cartellini ha trovato zero partite per
un errore di programma nel caricamento (il modello V5.3 dal vivo non tiene l'elenco delle partite). Corretto solo il
caricamento e rilanciato solo per quelle tre; nessuna regola, soglia o stagione è cambiata, e i tiri non sono stati
rifatti. È scritto nel registro della preregistrazione, prima del rilancio.

## Cosa succede, come da regole

- La taratura continua è **attiva** per tiri in porta, tiri, angoli e cartellini di squadra, dalla versione
  `v5_live_v5_20261208`. Vale dal primo sigillo successivo; le giocate già sigillate restano com'erano.
- La prova della scheda non riparte. Colpi scelti e mercati dei giocatori non cambiano.
