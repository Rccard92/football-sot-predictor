# Preregistrazione — V5 fase 2: forza dinamica delle squadre e linee giocabili

Scritta il 05/12/2026, **prima** di calcolare qualsiasi risultato di questo esame.

## Principio del committente (05/12/2026)

La V5 statistica non cerca prima di tutto il vantaggio sulla quota. Deve **segnalare le linee che vincono**: per
esempio un over 8,5 angoli a 1,30 con probabilità stimata pari alla quota del book va segnalato se è una linea
che vince. Il margine sulla quota (probabilità × quota ≥ 1,03) è un **bonus** da mostrare, non un filtro. Prima la
probabilità, poi la quota.

## Parte A — Forza dinamica delle squadre

**Oggi.** Forza in attacco e in difesa per statistica = media semplice dei rapporti sulle ultime 30 partite,
ristretta verso 1 con k = 20. Il rapporto è statistica fatta / media del campionato, senza tener conto
dell'avversario. Questo modello si chiama "Base".

**Dinamica.** Per ogni statistica (tiri, tiri in porta, angoli, cartellini) e squadra, dopo ogni partita:

- **Rapporto corretto per l'avversario** (variante `adj`):
  - attacco = fatto / (media del lato × difesa dell'avversaria prima della partita);
  - difesa = concesso / (media del lato avversario × attacco dell'avversaria prima della partita).
  Senza `adj` si usa il rapporto semplice.
- **Peso delle partite recenti**: ogni partita più vecchia di H partite pesa la metà. H ∈ {6, 12, 24}.
- **Restringimento verso 1** con peso k ∈ {5, 10, 20}.
- Tutte le partite del Lab, di qualsiasi stagione. La stagione precedente pesa per come è distante in partite,
  quindi una squadra in stagione di grazia sale in poche giornate.

Griglia: 3 × 3 × 2 = 18 varianti dinamiche contro la Base.

**Dati.**
- `cecchino_lab_matches` dal 2021/22.
- Sviluppo: 2023/24 e 2024/25. Esame: 2025/26, una sola volta.
- Partite valutate: entrambe le squadre con almeno 5 partite precedenti nella stagione e nel campionato.
- I gol attesi V3 (γ) non entrano, né nella Base né nelle dinamiche: si confrontano solo i modi di misurare la
  forza. Il fattore arbitro dei cartellini resta uguale per tutte.
- Per ogni variante, la dispersione r (squadra e totale) è stimata sullo sviluppo con lo stimatore dei momenti.

**Linee valutate (log-loss).**

| Statistica | Totale | Casa | Ospite |
|---|---|---|---|
| Tiri | 22,5 / 24,5 / 26,5 | 11,5 / 13,5 | 9,5 / 11,5 |
| Tiri in porta | 7,5 / 8,5 / 9,5 | 3,5 / 4,5 | 2,5 / 3,5 |
| Angoli | 8,5 / 9,5 / 10,5 / 11,5 | 4,5 / 5,5 | 3,5 / 4,5 |
| Cartellini (punti) | 3,5 / 4,5 / 5,5 | 1,5 / 2,5 | 1,5 / 2,5 |

**Scelta e esame.**
1. Sullo sviluppo, per ogni statistica, si sceglie la variante dinamica con la log-loss media più bassa.
2. Nell'esame la dinamica **passa** per quella statistica se la differenza di log-loss per partita
   (Base − dinamica) ha media > 0 e il limite inferiore al 90% è > 0.
3. Chi passa va dal vivo con quei parametri; chi non passa resta con la Base.

## Parte B — Linee giocabili (prima la probabilità)

**Taratura.** Con il modello vincitore della parte A per ogni statistica, sullo sviluppo si contano esiti e
probabilità di tutte le linee ammesse (`VALID_LINES`), over e under, in fasce di 5 punti. Probabilità tarata della
fascia = (vinte + 20 × centro della fascia) / (giocate + 20).

**Regola giocabile.** Per ogni mercato (statistica × totale/casa/ospite) si prende la linea **più alta in quota**
fra quelle con probabilità tarata ≥ 70%, cioè la più remunerativa che resta probabile.
- Dal vivo serve una quota Bet365/Betfair ≥ 1,20 per quella linea.
- Si mostrano la probabilità tarata e la quota, con il bollino **"valore"** se probabilità × quota ≥ 1,03.
- Nell'esame storico non ci sono quote: la linea si sceglie fra quelle quotate abitualmente.
  - totali: angoli 6,5–13,5, tiri in porta 4,5–14,5, tiri 18,5–36,5, cartellini 1,5–8,5;
  - per squadra: i limiti di `VALID_LINES`.
  La "più alta in quota" è quella con la probabilità tarata più bassa sopra il 70%.

**Esame (2025/26), per statistica: le giocabili sono affidabili se**
1. almeno 200 linee scelte;
2. |probabilità tarata media − frequenza reale| ≤ 3 punti;
3. nessuna fascia di 5 punti con almeno 100 linee scarta più di 5 punti.

Le statistiche che passano mostrano dal vivo le giocabili come **"giocabile"**. Le altre le mostrano come
**"giocabile (in prova)"**.

**Profitto (misura, non soglia).** Sulle quote del mattino V4 registrate (20/09–04/12/2026) si riportano, per le
giocabili, percentuale di vinte, quota media e ROI, con e senza il bollino "valore". Una giocabile tarata ma senza
valore rende in media circa quanto il margine del book in negativo: lo si dice in chiaro.

## Parte C — Giocatori, formazioni, arbitro (dopo, con esame a parte)

Dal 05/12/2026 si salvano per ogni giocatore e partita tiri, tiri in porta, falli fatti e subiti, gialli, rossi,
passaggi chiave e dribbling riusciti. Dalle 2026/27, 2025/26 e 2024/25 si recuperano con lo stesso budget API dello
storico giocatori.

Con i dati completi si preregistrerà un esame a parte. Le attese di squadra si correggono con la formazione
ufficiale:

| Statistica | Correzione dalla formazione |
|---|---|
| Tiri e tiri in porta | quota di tiri per 90' dei titolari rispetto ai titolari abituali |
| Cartellini | falli e cartellini per 90' |
| Angoli | tiri, passaggi chiave e dribbling degli esterni |

Si aggiungono l'arbitro (gialli e rossi per partita, ristretti) e i precedenti diretti, questi ultimi solo come
diagnosi.

Lo strato giocatori sui **gol** è già stato provato due volte senza successo (squadre v1/v2). Sui tiri si prova
perché i tiri di ogni giocatore si contano direttamente.
