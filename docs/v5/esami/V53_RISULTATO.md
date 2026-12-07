# Esito — V5.3: arbitro storico, scalino di serie, attese incrociate

Esame del 07/12/2026 (`v5_53_exam_20261207`, `GET /api/cecchino/v5/v53-exam`), eseguito **una volta sola** sul server
dopo la pubblicazione (commit `f0b76b1a`). Regole in `V53_PREREGISTRAZIONE.md`. Numeri completi in `V53_RISULTATO.json`.

Storico: 33.409 partite dal 2021/22, 17.616 valutate. Sviluppo 2023/24–2024/25, esame 2025/26 (5.290 partite per
statistica), conferma 2026/27 (1.574 partite). Arbitro: 11.555 partite lo avevano già, 21.723 lo hanno preso dalle
partite V4; 659 arbitri riconosciuti. Scalini stimati su 62 promosse, 64 retrocesse, 76 squadre nuove.

## Esito: passano tiri in porta, angoli e cartellini. I tiri no.

Differenza di log-loss per partita, modello di oggi − V5.3 (positivo = V5.3 migliore), con il limite inferiore al 90%.

| Statistica | Scelta sullo sviluppo | Esame 2025/26 | Conferma 2026/27 | Taratura | Esito |
|---|---|---|---|---|---|
| Tiri | scalino a metà peso | +0,0006 (−0,0002) | +0,0018 (−0,0003) | superata | **non passa** |
| Tiri in porta | scalino pieno + appoggio ai tiri 0,5 | +0,0055 (+0,0044) | +0,0042 (+0,0018) | superata | **passa** |
| Angoli | scalino a metà peso + appoggio ai tiri 0,5 | +0,0020 (+0,0007) | +0,0027 (+0,0002) | superata | **passa** |
| Cartellini | arbitro peso 0,75 (S 10) + appoggio ai falli 0,25, nessuno scalino | +0,0052 (+0,0038) | +0,0009 (−0,0016) | superata | **passa** |

Per confronto, la fase 2 (forza dinamica) aveva dato +0,0024 sui tiri in porta, +0,0028 sugli angoli e +0,0032 sui
cartellini. Su tiri in porta e cartellini la V5.3 aggiunge più di quanto aveva aggiunto l'intera fase 2.

## Quanto pesa ogni componente (solo misura, esame 2025/26)

| Componente | Tiri | Tiri in porta | Angoli | Cartellini |
|---|---|---|---|---|
| A — Arbitro storico | — | — | — | +0,0045 (+0,0031) |
| B — Scalino di serie | +0,0006 (−0,0002) | +0,0004 (−0,0003) | −0,0002 (−0,0009) | scartato sullo sviluppo |
| C — Attese incrociate | — | +0,0051 (+0,0040) | +0,0022 (+0,0011) | +0,0007 (+0,0003) |

- **L'arbitro** è quasi tutto il guadagno dei cartellini. Il peso scelto (0,75) è più alto di quello di oggi (0,5).
- **Le attese incrociate** sono quasi tutto il guadagno di tiri in porta e angoli: lo storico dei tiri dice di più
  sui tiri in porta futuri dello storico dei tiri in porta stessi.
- **Lo scalino di serie da solo non è distinguibile da zero** sulle partite valutate (dalla sesta giornata in poi).
  Corregge un errore vero, ma su poche partite. Nelle partite di inizio stagione (913, fuori dal giudizio) la V5.3
  migliora di +0,0066 sui tiri in porta (limite +0,0027); su tiri, angoli e cartellini il limite è sotto zero.

Scalini stimati (attacco, difesa concessa) sulle prime 10 partite:

| | Tiri | Tiri in porta | Angoli |
|---|---|---|---|
| Promossa | 0,82 · 1,24 | 0,75 · 1,32 | 0,85 · 1,21 |
| Retrocessa | 1,15 · 0,86 | 1,21 · 0,84 | 1,17 · 0,90 |
| Nuova nello storico | 0,93 · 1,09 | 0,92 · 1,11 | 0,93 · 1,05 |

## Taratura (linee con probabilità tarata ≥ 70% nel 2025/26)

| Statistica | Linee | Prob. media | Uscite | Scarto | Fascia peggiore |
|---|---|---|---|---|---|
| Tiri in porta | 15.870 | 75,0% | 74,5% | +0,5 | 75-80%: +1,4 |
| Angoli | 15.870 | 74,4% | 74,8% | −0,4 | 80-85%: −0,7 |
| Cartellini | 15.870 | 76,1% | 76,0% | +0,1 | 85-90%: +4,5 (202 linee) |

## Da leggere con onestà

- **Il guadagno è piccolo in assoluto.** La log-loss sta intorno a 0,63 e migliora di 0,002–0,005: meno dell'1%.
  È un modello più preciso, non la prova che un mercato diventi in profitto. Quella resta la prova della scheda sulle
  giocate sigillate.
- **Cartellini, conferma debole.** Nel 2026/27 il guadagno è +0,0009 con limite sotto zero: la regola (non negativo)
  è rispettata, ma su questa stagione la V5.3 non è distinguibile dal modello di oggi.
- **Cartellini, livello sbagliato nel 2026/27.** Quest'anno escono 0,26 punti cartellino a partita più dell'atteso
  con il modello di oggi e 0,32 con la V5.3. Nel 2025/26 lo scarto era zero. La V5.3 ordina meglio le partite ma
  non corregge il livello della stagione: è una pista separata, da misurare prima di toccarla.
- **Tiri, livello sbagliato nel 2026/27.** Il modello ne aspetta 0,5 a partita più di quelli che escono (sia oggi
  sia V5.3). Stessa pista del punto sopra.
- Il 2025/26 era già stato guardato una volta nella fase 2. Per questo c'è la conferma sul 2026/27.

## Cosa succede adesso

- **Niente è cambiato dal vivo.** La V5.3 resta in ombra.
- Tiri in porta, angoli e cartellini possono passare alla V5.3 per i **mercati di squadra**, con dispersione e
  taratura dell'esame, solo dopo il sì dell'utente. Da quel giorno la prova della scheda di quei mercati riparte da zero.
- I tiri restano com'è oggi. Nessun secondo tentativo sugli stessi dati.
- I motori dei giocatori restano sulle attese di oggi.
