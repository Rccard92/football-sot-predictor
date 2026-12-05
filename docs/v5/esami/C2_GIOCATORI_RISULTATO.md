# Esame C2 — probabilità per giocatore: risultato (05/12/2026)

Eseguito una volta dopo la preregistrazione (`C2_GIOCATORI_PREREGISTRAZIONE.md`). Variante scelta sulla prima metà:
**B** (ritmo del giocatore × difesa dell'avversaria) per tutti e tre i mercati.

| Mercato | Seconda metà: titolari | Taratura (errore medio) | Linee ≥ 60%: vinte / stimate | Meglio del "solo ruolo" | Esito |
|---|---|---|---|---|---|
| Almeno 1 tiro | 6.330 | 2,7 punti | **79,5% / 77,4%** (2.778) | sì | **passa** |
| Almeno 1 tiro in porta | 6.330 | 3,0 punti | 61,8% / 68,5% (578) | sì | non passa (troppo ottimista in alto) |
| Almeno 2 tiri | 6.330 | 3,9 punti | 70,3% / 69,6% (617) | sì | non passa (taratura oltre 3 punti) |

## Dal vivo (dal 05/12 sera)

- Con la formazione ufficiale (circa un'ora prima), la scheda partita mostra **"Giocatori: almeno 1 tiro"**: i titolari
  con probabilità ≥ 60%, al massimo 8, con la **quota minima** (1,05 / probabilità) da cercare sul proprio bookmaker.
- Sigillati in osservazione (`prob_gioc_1` … `prob_gioc_8`, bookmaker −1, quota = quota minima), esito dalla riga del
  giocatore: vinta con almeno 1 tiro, persa con zero, rimborsata se non ha giocato.
- Tiri in porta e 2+ tiri per giocatore restano fuori.

## Verifica in avanti preregistrata (R6)

A **300 linee giocatore chiuse** (o al 31/01/2027): passa se le vinte sono almeno la probabilità media stimata meno 3
punti. Se non passa, il blocco esce dalla scheda. Il profitto vero si misura nel Diario con le quote realmente prese.
