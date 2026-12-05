# Diagnosi — perché angoli e cartellini perdono (V5 fase 2)

Eseguita il 05/12/2026 (`v5_fase2_diag_20261205`, `GET /api/cecchino/v5/fase2-diag`), sola lettura.
Partite V4 dal 20/09 al 04/12/2026: 1.031 partite, 956 con le quote del mattino. Modello dal vivo (forza dinamica
e taratura). Tutto quello che segue è misurato **sugli stessi dati** della misura di profitto: è una diagnosi, non
una prova. Le regole nuove sono preregistrate in fondo e si giudicano solo sulle giocate sigillate dal 06/12 in poi.

## Riassunto

| Statistica | Attesa (reale − stimata, a partita) | Linee quotate con prob. ≥ 70%: vinte / stimate | Giocabili: ROI | Causa principale |
|---|---|---|---|---|
| Tiri | −0,67 (la V5 ne stima un po' troppi) | 63% / 75% | +19,8% (59) | quote alte (1,82) |
| Tiri in porta | −0,17 | 76% / 75% | +30,4% (31) | taratura giusta, quote 1,76 |
| Angoli | −0,03 (nessuna distorsione) | 71% / 75% | −7,1% (382) | **quote troppo basse** |
| Cartellini | **+0,18** (ce ne sono di più) | **59% / 76%** | −5,1% (191) | **stima troppo bassa: gli under perdono** |

## Angoli: il problema è il prezzo, non la stima

- L'attesa è corretta (scarto −0,03 angoli a partita) e la taratura sbaglia di poco (71% vinte contro 75% stimate).
- Le giocabili costano troppo: quota media 1,38. A quella quota serve vincere il 72,5% per andare in pari.

| Fascia di quota | Giocate | Vinte | ROI |
|---|---|---|---|
| 1,00-1,30 | 150 | 72,0% | −9,8% |
| 1,30-1,50 | 154 | 66,2% | −10,4% |
| 1,50-1,80 | 64 | 62,5% | +1,5% |
| 1,80-2,20 | 14 | 64,3% | +18,7% |

- Quando il book è più sicuro del Cecchino sulla stessa linea (probabilità implicita più alta della nostra,
  236 giocate, quota media 1,28) il ROI è −11,6%.
- Gli angoli di casa e ospite hanno poche giocate (18 e 46); il totale ne ha 318 a quota 1,32 (−8,7%).
- **Peggiora nel tempo**: fino al 31/10 +0,4%, dal 01/11 −14,3%.
- La regola già dal vivo nel verdetto ("angoli solo con bollino valore") equivale in pratica a scartare le quote
  basse: 100 giocate, quota 1,62, +5,9%. Resta così.

## Cartellini: la stima è troppo bassa sulle partite V4

- Sulle partite V4 escono 0,18 cartellini a partita più di quanto stimato (+0,07 casa, +0,11 ospite).
- 171 giocabili su 191 sono **under** (la V5 vede pochi cartellini, il book di più). Vincono il 59%, stimate 76%.
- Tutte le linee quotate con probabilità ≥ 70% vincono il 58,8% contro il 76,2% stimato: la taratura, che sullo
  storico Lab 2025/26 teneva (77,6% contro 77,3%), **non tiene sulle partite V4**. Le cause possibili: definizione
  diversa dei cartellini tra la fonte del Lab e API-Football (il secondo giallo, i cartellini a fine gara), stagione
  2026/27 con arbitri più severi, o la linea del book scelta proprio dove noi sbagliamo.
- Nessun sottogruppo regge: per lato, verso, fascia di quota e distanza dal book il ROI è negativo quasi ovunque;
  anche la regola "la più probabile" dà lo stesso −5,1%.
- **Decisione**: i cartellini restano fuori dal verdetto e dalle combo. Le giocabili dei cartellini restano
  sigillate in osservazione.

## Tiri e tiri in porta

- Tiri: la V5 stima 0,67 tiri a partita in più del reale e infatti le linee "over" vincono il 66% contro 75%
  stimato; il profitto c'è solo perché le quote sono alte (1,82). Quando la nostra probabilità supera quella del
  book di oltre 20 punti, ROI −0,3% (26 giocate); fra 10 e 20 punti, +35,8% (33).
- Tiri in porta: taratura giusta (76% contro 75%). Troppe poche giocate (31) per dire di più.

## Cosa cambia dal vivo

Nulla nelle probabilità: correggere le attese con lo scarto misurato qui sarebbe adattarsi agli stessi dati.
Il verdetto resta: tiri e tiri in porta sempre, angoli solo con valore, cartellini no.

## Preregistrazione delle verifiche in avanti (dal 06/12/2026)

Si giudicano sulle giocabili sigillate dal vivo (`gioc_*`, quote del mattino, esiti a fine partita), senza
toccarle. Verifica a **150 giocate** per regola (o al 31/01/2027, se prima), una sola volta.

1. **R1 — angoli con quota ≥ 1,50** (in alternativa a "solo valore"): passa se il ROI è > 0. Se passa e "solo valore" no, il verdetto passa a R1.
2. **R2 — tetto alla distanza dal book**: si scartano le giocabili di tiri, tiri in porta e angoli in cui la
   probabilità tarata supera quella implicita del book (1/quota) di più di 20 punti. Passa se il ROI delle scartate
   è inferiore di almeno 10 punti a quello delle tenute.
3. **R3 — cartellini**: si riammettono nel verdetto solo se le vinte delle giocabili sigillate arrivano ad almeno
   la probabilità tarata media meno 5 punti, con ROI > 0. Prima serve uno specialista in ombra con le attese
   ricalibrate sulle partite V4 (da costruire insieme allo strato arbitro/formazioni della parte C).
4. **Tiri e tiri in porta** restano nel verdetto finché il ROI cumulato delle sigillate resta > 0; se scende sotto
   −5% dopo 150 giocate, escono.

## Aggiunta del 05/12 sera — perché quasi nessuna partita ha una giocata

Le quote del mattino arrivano da Bet365 e Betfair via API-Football. Dal 20/11 al 05/12, su 443 partite:

- tiri e tiri in porta **di una squadra**: mai quotati;
- tiri e tiri in porta **totali**: quotati solo in 187 partite, di solito una sola linea vicino alla media
  (probabilità 55-65%), quindi quasi mai sopra il 70%;
- angoli quotati in tutte, cartellini in 240.

La V5 stima comunque tutte le linee. Su ogni partita e mercato si prende la linea più esigente con probabilità
tarata ≥ 70% (over alla linea più alta, under alla più bassa; delle due la meno probabile, cioè la più pagata).
Sulle 1.031 partite V4 dal 20/09 al 04/12/2026 (fuori dai dati della taratura):

| Statistica | Linee | Vinte | Stimate | Quota minima media (1,05 / prob.) |
|---|---|---|---|---|
| Tiri | 3.093 | 71,5% | 72,9% | 1,44 |
| Tiri in porta | 3.093 | 73,5% | 75,0% | 1,40 |
| Angoli | 3.093 | 73,4% | 74,2% | 1,42 |
| Cartellini | 3.081 | 78,4% | 77,8% | 1,35 |

Per squadra: tiri in porta casa over 75,6% contro 76,2%, ospite over 70,8% contro 75,4% (un po' ottimista), tiri casa
over 72,1% contro 73,1%, ospite over 72,0% contro 73,4%.

Lettura: **le probabilità della V5 tengono anche sulle linee che il book non quota**. I cartellini tengono su tutte le
linee, ma perdono proprio su quelle che il book quota: lì il book sa qualcosa che la V5 non sa (arbitro, formazioni).

Da qui, dal vivo (versione invariata `v5_live_v3_20261205`):

- **Linee probabili nel verdetto**: per tiri, tiri in porta e angoli, le linee non quotate da Bet365/Betfair, le 3
  più probabili, con la **quota minima** (1,05 / probabilità). Si giocano solo se il proprio bookmaker paga almeno
  quella quota: se la stima tiene, a quella quota si guadagna il 5%. Cartellini esclusi.
- Sigillate in osservazione (specialisti `prob_<statistica>_<tot|casa|osp>`, bookmaker −1, quota = quota minima),
  fuori dal confronto motori: senza quota vera si misura quanto vincono, non il profitto.

**Verifica in avanti preregistrata (R5)**: a 300 linee probabili chiuse (o al 31/01/2027), passa se le vinte sono
almeno la probabilità media stimata meno 3 punti, per ogni statistica con almeno 80 linee. Il profitto vero si misura
nel Diario analisi con le quote realmente prese.
