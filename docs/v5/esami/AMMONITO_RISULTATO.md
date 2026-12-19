# Giocatore ammonito (v1): risultato dell'esame (19/12/2026)

Lanciato una volta sola il 19/12/2026 alle 16:34, secondo `AMMONITO_PREREGISTRAZIONE.md`. Versione
`v5_ammonito_exam_20261219`, 21 secondi sul server. Nessuna modifica alle regole prima del lancio.

## Esito: **passa**

| Condizione | Soglia | Esame 2025/26 | Conferma 2026/27 |
|---|---|---|---|
| B meno M, limite basso al 90% | sopra 0 | **+0,00085** | **+0,00064** |
| Taratura generale | entro 1 punto | −0,13 punti | (+0,39 punti, solo descrittivo) |
| Fasce con almeno 1.000 titolari | entro 3 punti | tutte (la peggiore −1,5) | — |

## Dati

- Titolari valutati: 135.188 nell'esame (6.145 partite) e 56.779 nella conferma (2.581 partite).
- Sviluppo: 413.461 titolari.
- Pesi scelti sullo sviluppo: **k = 20** e **c = 100**, cioè i più prudenti della griglia.

## Cosa dice

- **Conta soprattutto il giocatore.** Il suo tasso batte la sola media del campionato di 0,008 di log-loss
  nell'esame e di 0,008 nella conferma.
- **Arbitro, avversaria e campo aggiungono un po'**, sempre nello stesso verso, ma molto meno: circa 0,001.
- **La probabilità è giusta in media.** Il modello stima il 15,7% dei titolari ammoniti, quelli veri sono il 15,6%.
- **Sopra il 35% il modello esagera**: nell'esame i titolari stimati al 37% sono stati ammoniti al 32%, su 243
  titolari. Sono fasce piccole, sotto i 1.000 titolari, quindi fuori dal giudizio; vanno però ricordate.
- **Le probabilità alte sono rare.** Solo l'1,1% dei titolari supera il 30%. Le quote di bet365 per «giocatore
  ammonito» stanno di solito fra 2,50 e 4,50, cioè fra il 22% e il 40%. Le giocate possibili sarebbero quindi poche
  a partita, e quasi sempre fra il 25% e il 33%.

## Cosa non dice

- **Niente sul profitto**: nel database non c'è nessuna quota di questo mercato.
- **Niente sulla scheda**: prima va verificato che bet365.it offra il mercato sulle partite dei 16 campionati, e
  poi l'utente decide se e come mostrarlo (regola della preregistrazione).

Il risultato completo, con tutte le fasce, è in `AMMONITO_RISULTATO.json`.
