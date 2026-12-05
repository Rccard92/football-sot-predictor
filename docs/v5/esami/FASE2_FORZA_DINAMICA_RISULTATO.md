# Esito — V5 fase 2: forza dinamica delle squadre e linee giocabili

Esame del 05/12/2026 (`v5_fase2_exam_20261205`, `GET /api/cecchino/v5/fase2-exam`), regole in
`FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md`. Storico Lab dal 2021/22: 32.408 partite, 16.042 valutate.
Sviluppo 2023/24-2024/25, esame 2025/26 (5.290 partite per statistica). Rieseguito una seconda volta, con lo stesso
risultato, solo per esportare la tabella di taratura.

## Parte A — Forza dinamica: passa su tutte e quattro le statistiche

| Statistica | Variante scelta sullo sviluppo | Log-loss esame Base → dinamica | Base − dinamica (media, limite 90%) | Esito |
|---|---|---|---|---|
| Tiri | H12, k5, corretta per l'avversaria | 0,6325 → 0,6247 | +0,0079 (0,0065) | passa |
| Tiri in porta | H12, k5, corretta | 0,6465 → 0,6442 | +0,0024 (0,0010) | passa |
| Angoli | H24, k20, corretta | 0,6604 → 0,6576 | +0,0028 (0,0017) | passa |
| Cartellini | H24, k20, corretta | 0,6367 → 0,6335 | +0,0032 (0,0021) | passa |

Le partite recenti pesano di più (il peso si dimezza ogni 12 o 24 partite) e la correzione per l'avversaria vince
sempre sulla versione senza correzione. Il guadagno più grande è sui tiri totali.

## Parte B — Linee giocabili: probabilità affidabili su tutte e quattro

Probabilità tarata contro frequenza reale nel 2025/26, tutte le linee con probabilità tarata ≥ 70%:

| Statistica | Linee | Prob. media | Vinte | Scarto | Controlli |
|---|---|---|---|---|---|
| Tiri | 15.870 | 73,0% | 73,5% | −0,5 | tutti superati |
| Tiri in porta | 15.870 | 75,0% | 73,7% | +1,3 | tutti superati |
| Angoli | 15.870 | 74,3% | 74,4% | −0,1 | tutti superati |
| Cartellini | 15.870 | 77,6% | 77,3% | +0,3 | tutti superati |

Quando il Cecchino dice "70-75%" su una linea qualsiasi, nel 2025/26 quella linea è uscita circa 7 volte su 10.

## Misura con le quote V4 del mattino (solo misura, non criterio)

Partite V4 dal 20/09 al 04/12/2026 (stagione 2026/27): le quote del mattino esistono solo da lì, non per il 2025/26.

Una giocabile per mercato: la linea più alta in quota con probabilità tarata ≥ 70% e quota ≥ 1,20.

| Statistica | Giocate | Vinte | Quota media | Profitto (u) | ROI |
|---|---|---|---|---|---|
| Tiri | 59 | 66,1% | 1,83 | +11,7 | +19,8% |
| Tiri in porta | 31 | 74,2% | 1,76 | +9,4 | +30,4% |
| Angoli, tutte | 382 | 67,8% | 1,38 | −27,0 | −7,1% |
| Angoli con bollino valore | 100 | 66,0% | 1,62 | +5,9 | +5,9% |
| Angoli senza valore | 282 | 68,4% | 1,29 | −33,0 | −11,7% |
| Cartellini | 191 | 59,2% | 1,62 | −9,7 | −5,1% |

Da leggere con onestà:

- **Le giocabili scelte vincono meno della probabilità media delle linee.** Su tutte le linee la taratura tiene
  (tabella della parte B), ma prendere la linea con la quota più alta sceglie proprio dove il book è meno d'accordo
  con il Cecchino, e lì si vince meno: angoli 68%, tiri 66%, cartellini 59% (contro circa 74-77% stimato).
  Per questo nella scheda, accanto a ogni statistica, si mostra la percentuale vinta nell'esame.
- **Le linee a quota bassa senza margine perdono soldi**: gli angoli a 1,29 vincono il 68%, ma servirebbe il 78%
  per andare in pari (−11,7%). Una linea "che vince spesso" non basta, se la quota la paga meno di quanto vince.
- **Tiri e tiri in porta** hanno pochi casi quotati (59 e 31): il profitto positivo è un'indicazione, non una prova.
- **Cartellini**: 59% è lontano dalla probabilità stimata. Va capito prima di fidarsi (definizione del mercato del
  book contro punti cartellino, linee scelte).

## Cosa va dal vivo (versione `v5_live_v3_20261205`)

- **Forza dinamica** nelle attese di tutti gli specialisti statistici (V5 e scheda partita).
- **Giocabili** in lista sigillata, stato `giocabile`, osservazione: 12 specialisti `gioc_<statistica>_<tot|casa|osp>`,
  una per mercato e partita, nessun massimo giornaliero; nel confronto motori si sommano per statistica.
- **Scheda partita V5**: blocco "Statistiche dinamiche e linee giocabili" con media del campionato, forza delle due
  squadre (produce/concede rispetto alla media e su quante partite), fattore arbitro per i cartellini, la giocabile
  di ogni mercato con probabilità, quota, stima del Cecchino (1 / probabilità) e bollino "anche valore", la tabella
  di tutte le linee e la percentuale vinta nell'esame.

## Prossimo passo (parte C)

Formazioni, giocatori, arbitro e scontri diretti: le statistiche per giocatore (tiri, tiri in porta, falli,
cartellini, passaggi chiave, dribbling) si salvano dal 05/12 e si stanno recuperando all'indietro, la stagione più
recente per prima. Quando il recupero è completo si preregistra e si esamina lo strato giocatori/formazioni.
