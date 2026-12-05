# Risultato — V5 specialisti statistici v2

Calcolato il 05/12/2026 sul server (`GET /api/cecchino/v5/stat-v2-exam`, sola lettura) con le regole di
`STATISTICI_V2_PREREGISTRAZIONE.md`, senza modifiche.

## Dati

- **Partite**: 956 con quote del mattino del giorno della partita e gol attesi V4.
  - Sviluppo: dal 20/09 al 31/10.
  - Esame: dal 01/11 al 04/12.
- **Storico M1** (solo Lab): 19.830 partite, ultima del 21/10.
- **Storico M2** (Lab + V4): 20.777 partite, ultima del 04/12.
- **Dispersioni stimate sul Lab 2024/25**:

  | | r squadra | r totale |
  |---|---|---|
  | Tiri totali | 17,5 | 76,54 |
  | Controllo tiri in porta (stimato) | 26,8 | 80,6 |
  | Tiri in porta, valori in uso | 32,3 | 87,6 |

## Precisione sulle linee principali (diagnosi)

Log-loss, più basso = meglio. 0,693 equivale a tirare una moneta.

| Specialista | Linee | M1 | M2 | Book mattino | Book chiusura |
|---|---|---|---|---|---|
| Tiri totali | 370 | **0,6851** | 0,6897 | 0,6933 | 0,6901 |
| Tiri in porta | 365 | **0,6863** | 0,6870 | 0,6895 | 0,6885 |
| Angoli | 2.661 | 0,6966 | 0,6941 | **0,6888** | 0,6892 |
| Cartellini | 1.451 | 0,7037 | 0,7012 | 0,6802 | **0,6786** |

Su tiri e tiri in porta il modello prevede le linee principali meglio delle quote Bet365/Betfair, sia del mattino
sia di chiusura. Su angoli e cartellini il book prevede meglio.

Su tutte le linee (4.847) M2 = 0,69534 contro M1 = 0,69705: **lo storico fresco va dal vivo** (punto 4).

## Giocate (combinazione scelta sullo sviluppo, tutte le giocate)

| Specialista | Scelta | Sviluppo: giocate, vinte, ROI | Esame: giocate, vinte, ROI | CLV senza margine (esame) | Prob. prudente − vinte (esame) |
|---|---|---|---|---|---|
| Tiri totali | M2/R0 | 131, 61,8%, **+13,5%** | 108, 63,0%, **+16,0%** | −7,2% | −2,8 punti |
| Tiri in porta | M2/R0 | 89, 62,9%, +16,9% | 79, 46,8%, −12,9% | −6,7% | +11,9 punti |
| Angoli | M2/R0 | 366, 47,8%, +0,8% | 353, 45,9%, −2,7% | −6,4% | +6,5 punti |
| Cartellini | M2/R1 | 203, 44,3%, −10,1% | 180, 49,4%, −0,6% | −5,2% | +7,5 punti |

Con il massimo di 5 al giorno, nell'esame:

| Specialista | Giocate | ROI |
|---|---|---|
| Tiri totali | 58 | +20,5% |
| Tiri in porta | 53 | −10,5% |
| Angoli | 102 | −14,3% |
| Cartellini | 83 | +6,9% |

## Esito secondo le regole

| Specialista | 30 giocate | CLV > 0 | ROI > 0 | Scarto ≤ 5 | Esito |
|---|---|---|---|---|---|
| Tiri totali | sì | **no** | sì | sì | osservazione |
| Tiri in porta | sì | no | no | no | osservazione (era consigliata) |
| Angoli | sì | no | no | no | osservazione |
| Cartellini | sì | no | no | no | osservazione |

**Nessuno specialista passa.** Dal vivo, come previsto dalle regole:

- storico fresco (M2) per tutti;
- nuovo specialista Tiri totali in osservazione;
- Tiri in porta torna in osservazione;
- Cartellini solo sulla linea principale (R1, scelta sullo sviluppo);
- versione `v5_live_v2_20261205`.

## Un errore nella preregistrazione, dichiarato

Il criterio 2 (CLV senza margine > 0) non poteva funzionare su questi mercati. Fra le giocate V5 dal vivo, le
quote che a chiusura sono **identiche** al mattino sono:

| Specialista | Quote invariate |
|---|---|
| Tiri in porta | 81% |
| Angoli | 66% |
| Cartellini | 65% |

Su una quota che non si muove, il CLV senza margine vale per costruzione circa meno il margine del book (−6/−7%),
qualunque sia la bravura del modello. Lo conferma la forbice strettissima (±0,4 punti) su tutte le combinazioni.
Me ne sono accorto solo leggendo i risultati, quindi il criterio resta e l'esito non cambia. Per i mercati
statistici il CLV non è una misura utile: valgono il ROI e la precisione contro le quote.

## Cosa dice

- **Tiri totali è la pista più forte trovata finora nella V5**:
  - la precisione è migliore delle quote del book, anche di chiusura;
  - il ROI è positivo in entrambi i periodi (+13,5% e +16%, 239 giocate, 62% di vinte a quota media 1,84; il
    pareggio è al 54%);
  - la probabilità è tarata (scarto −2,8 punti).

  Il campione resta di 10 settimane.
- Tiri in porta ha la precisione migliore del book ma un esame negativo: con 79 giocate il risultato è ancora
  dominato dal caso.
- Angoli e cartellini: il book prevede meglio del modello. Servono ingredienti nuovi (livelli 3-4 della
  struttura v2), non regole di giocata diverse.

## Prossimo passo

Un esame v3 si preregistra **prima** di guardare i dati nuovi. Ha due parti:

- **in avanti** sulle partite dal 05/12, con criteri adatti a mercati che non si muovono: ROI, precisione
  contro il book, taratura;
- **storico** sulla 2025/26 per l'indice di forza dinamico (peso delle partite recenti, partenza dalla stagione
  precedente).
