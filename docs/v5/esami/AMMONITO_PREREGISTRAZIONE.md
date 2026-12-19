# Giocatore ammonito (v1): preregistrazione dell'esame (19/12/2026)

Scritta prima di calcolare qualunque numero sui risultati. Le regole non cambiano dopo. Una modifica va scritta nel
registro in fondo, con data e motivo, prima di lanciare l'esame.

L'esame si lancia **una volta sola**:

- versione: `v5_ammonito_exam_20261219`;
- codice: `backend/app/services/cecchino_v5/ammonito_exam.py`;
- avvio: `GET /api/cecchino/v5/ammonito-exam?start=true`.

Nessuna quota entra nel calcolo. È la fase 5 di `docs/v5/LETTURA_PARTITA_PIANO.md`.

## Perché

Il video di Roma-Juventus (19/12/2026) ha messo il giocatore al centro: «Cristante ammonito 5 volte da Colombo». Il
19/12 abbiamo misurato quanto si ripetono i tratti fra le due metà della storia:

| Tratto | Campione | Si ripete |
|---|---|---|
| Quanto un giocatore viene ammonito | 7.224 giocatori | 0,57 |
| Severità totale dell'arbitro | 299 arbitri | 0,54 |
| Arbitro più duro con gli ospiti che con i padroni di casa | 299 arbitri | 0,08 |
| Giocatore contro quell'arbitro | 11.864 coppie | 0,00 |

Le prime due cose si ripetono, le ultime due no. Da qui la domanda dell'esame:

> **mettere insieme il tasso del giocatore, la severità dell'arbitro, l'avversaria e il campo stima meglio chi viene
> ammonito del solo tasso del giocatore?**

Se la risposta è sì, si apre la strada al mercato «giocatore ammonito» nella scheda della V5. Prima di metterlo nella
scheda va controllato che bet365.it lo offra sulle partite dei 16 campionati. Nel database oggi non c'è nessuna quota
di questo mercato. Per questo l'esame misura solo quanto è giusta la probabilità, non il profitto.

La coppia «giocatore contro arbitro» resta **fuori dal modello**: misurata, si ripete 0,00.

## Dati

- **Campionati e partite**: i 16 campionati, partite finite di `cecchino_v4_fixtures`. Le righe dei giocatori vengono
  da `cecchino_v4_player_minutes`.
- **Chi conta**: si valutano solo i **titolari**, perché il consiglio si darebbe sulla formazione. Una partita entra
  solo se il fornitore ha dato i cartellini dei suoi giocatori (almeno un valore non vuoto).
- **Ammonito**: almeno un cartellino, giallo o rosso.
- **Stagioni**:
  - 2021/22: solo riscaldamento, cioè storia senza valutazione;
  - sviluppo: 2022/23, 2023/24 e 2024/25;
  - **esame**: 2025/26;
  - **conferma**: 2026/27 fino al giorno prima del lancio.
- **Niente dal futuro**: ogni stima usa solo le partite dei giorni prima. Le partite dello stesso giorno non si vedono
  fra loro.

## Modello

Le stagioni passate pesano molto meno: stagione in corso 1, la precedente 0,5, quella prima 0,25, le più vecchie 0.

- **Base del campionato (L)**: quota dei titolari ammoniti nel campionato, con quei pesi.
- **Giocatore (B)**: `(ammonizioni pesate + k × L) / (partite da titolare pesate + k)`.
- **Fattori moltiplicativi**: tutti nella forma `(osservati pesati + c) / (attesi pesati + c)`, dove gli attesi sono la
  base del campionato L di ogni titolare coinvolto:
  - **arbitro**: le sue partite nello stesso campionato (arbitro con il nome ridotto come nel modello, «A. Colombo» =
    «Andrea Colombo»). Arbitro non noto o senza storia: fattore 1;
  - **avversaria**: quanto vengono ammoniti i giocatori che la affrontano;
  - **campo**: casa o trasferta, per campionato.
- **Modello completo (M)**: `B × arbitro × avversaria × campo`, tenuto fra 0,005 e 0,95.

I pesi da scegliere sono due, sullo **sviluppo** e solo lì:

- `k` fra 5, 10 e 20;
- `c` fra 10, 30 e 100.

Si sceglie la coppia con la log-loss media più bassa di M sullo sviluppo. B usa lo stesso `k`. La scelta è fatta prima
di vedere la prima partita dell'esame e non si cambia.

## Misure e giudizio

Per ogni titolare valutato si calcola la log-loss di L, B e M. Gli errori si raggruppano per partita (i giocatori della
stessa partita non sono indipendenti).

1. **Misura principale**: B meno M sulla log-loss media, con forbice a una coda al 90% (z = 1,2816) per partita. Un
   valore positivo vuol dire che M sbaglia meno.
2. **Taratura di M**: si confronta la media stimata con la quota reale degli ammoniti, su tutta la stagione e per fasce
   di probabilità. Le fasce sono 0-5%, 5-10%, 10-15%, 15-20%, 20-25%, 25-30%, 30-35%, 35-40%, 40-50% e oltre 50%.

**Passa** se valgono tutte e tre le condizioni:

- sull'**esame** il limite basso di B meno M è sopra 0;
- sulla **conferma** il limite basso di B meno M è sopra 0;
- sull'**esame** la taratura regge: la differenza fra media stimata e quota reale non supera 1 punto, e in ogni fascia
  con almeno 1.000 titolari non supera 3 punti.

Altrimenti **non passa**, e il modello resta fuori dalla scheda. Se non passa, il giocatore ammonito resta nella lettura
come fatto «pesa» (il tasso del giocatore, che si ripete 0,57), senza una probabilità della V5.

Solo descrittivo, senza giudizio:

- L contro B, cioè quanto conta il tasso del giocatore rispetto alla sola media;
- quanti titolari hanno M sopra 30%, 35% e 40%, e quanti di loro sono stati ammoniti davvero.

Sono le fasce che contano per le quote del mercato, di solito fra 2,50 e 4,50.

## Cosa non si fa

- Nessun secondo lancio e nessuna versione 2 sugli stessi dati se non passa.
- Nessuna coppia giocatore-arbitro e nessuna differenza casa/trasferta dell'arbitro dentro il modello.
- Niente nella scheda senza il sì dell'utente, anche se passa: la decisione di mostrarlo e come resta sua.

## Registro delle modifiche

(nessuna)
