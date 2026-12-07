# V5 dalla rosa (v1) — risultato dell'esame

Lanciato una volta sola il 08/12/2026 sul server (`GET /api/cecchino/v5/rosa-exam?start=true`, sola lettura, 5,5 secondi)
con le regole di `ROSA_V1_PREREGISTRAZIONE.md`. Esame `v5_rosa_exam_20261208`.

**Esito: non passa né sui tiri in porta né sui tiri. Il modello dalla rosa non entra dal vivo.**

## Dati

2.380 partite della stagione 2026/27 nei 16 campionati, tutte con le statistiche dei giocatori. Valutabili: 629 nello
sviluppo (01/08–31/10) e 627 nell'esame (01/11–07/12). Le altre sono di rodaggio (meno di 5 partite per squadra) o con
una squadra non collegata allo storico.

Combinazione scelta sullo sviluppo: tiri in porta H 4 partite, K 5, peso della rosa 0,5 (scala 0,905); tiri H 8, K 5,
peso 0,75 (scala 0,925).

## Errore sul periodo d'esame (log-loss per partita, più basso è meglio)

| | Dal vivo | Numeri di stagione | Dalla rosa |
|---|---|---|---|
| Tiri in porta | **0,6116** | 0,6201 | 0,6177 |
| Tiri | **0,5685** | 0,5723 | 0,5742 |

| Confronto (positivo = il secondo sbaglia meno) | Tiri in porta | Tiri |
|---|---|---|
| Dal vivo − dalla rosa | −0,0061 (da −0,0137 a +0,0015) | −0,0057 (da −0,0144 a +0,0030) |
| Numeri di stagione − dalla rosa | +0,0024 (da −0,0022 a +0,0070) | −0,0018 (da −0,0080 a +0,0043) |
| Dal vivo − numeri di stagione (informazione) | −0,0085 (da −0,0167 a −0,0003) | −0,0039 (da −0,0117 a +0,0040) |

- **Regola 1 (meglio del modello dal vivo): no**, per tutte e due. La rosa sbaglia più del modello di oggi.
- **Regola 2 (meglio delle medie di stagione): no.** Sui tiri in porta la rosa è un filo meglio delle medie, ma la
  forbice comprende lo zero; sui tiri è peggio.
- Il modello dal vivo batte le medie semplici di stagione, sui tiri in porta in modo netto (tutta la forbice è sotto
  zero). La sua prudenza, quindi, in media è giusta.

## Giocate scelte (linee al 55–65% con almeno 8 punti di distanza dalle medie di stagione)

| | Giocate | Al giorno | Vinte | Stima dalla rosa | Medie di stagione | Stima dal vivo | Esito |
|---|---|---|---|---|---|---|---|
| Tiri in porta | 191 | 5,2 | 59,2% | 59,9% | 49,4% | 57,2% | reggono |
| Tiri | 566 | 15,3 | 51,2% | 59,3% | 47,0% | 50,4% | non reggono |

- Tiri in porta: vincono quanto stimato e molto più di quanto dicevano le medie (limite basso 54,5% contro 49,4%).
  Ma su quelle stesse giocate il modello dal vivo stimava già 57,2%: la tesi è contro le medie semplici, non contro il
  modello di oggi.
- Tiri: la rosa stimava 59%, sono uscite al 51%, cioè quello che diceva il modello dal vivo. Qui la rosa sbaglia.

Per informazione, tiri in porta ad altre soglie: 5 punti 448 giocate, vinte 60,3% (stima 60,0%); 12 punti 42 giocate,
vinte 57,1% (stima 59,7%).

## Gambe da combo (linee al 68–78% con almeno 5 punti di distanza), giudicate a parte

| | Gambe | Vinte | Stima dalla rosa | Medie di stagione | Stima dal vivo | Partite con almeno due | Esito |
|---|---|---|---|---|---|---|---|
| Tiri in porta | 423 | 71,2% | 73,0% | 65,2% | 70,4% | 138 su 273 | reggono |
| Tiri | 830 | 65,2% | 71,3% | 61,7% | 63,6% | 307 su 454 | non reggono |

## Cosa dice

1. **Sommare i giocatori, fatto così, non migliora la stima.** Anche con gli undici partiti davvero, la rosa non batte
   il modello di squadra di oggi. È la terza volta (dopo i due esami di novembre sui gol) che lo strato dei giocatori
   non supera la forza di squadra: la storia della squadra contiene già chi gioca di solito.
2. **Il modello dal vivo non è «troppo timido» in media.** Batte le medie di stagione. I casi come Sampdoria–Modena,
   dove le medie dell'anno sembravano più giuste, erano esempi singoli: sulle 627 partite vince il modello prudente.
   Quella lettura, data all'utente il 07/12, era sbagliata come regola generale.
3. **Il difetto delle giocate «tutte uguali» non sta nella stima ma nella regola che sceglie.** Lo stesso esame mostra
   che una regola selettiva funziona sui tiri in porta: 5 giocate al giorno invece di una per partita, vinte al 59% su
   linee da quota 1,60–1,90, tarate. Su quelle giocate il modello dal vivo e la rosa dicono quasi la stessa cosa.
4. **Sui tiri la rosa sbaglia di più.** Probabile causa: i tiri per giocatore delle partite più vecchie arrivano senza i
   respinti e vanno ricostruiti; il dato è più sporco di quello dei tiri in porta.

## Limiti

- 627 partite d'esame: forbici larghe. La rosa non è dimostrata peggiore del modello dal vivo, è dimostrato che non
  è migliore.
- La resa dei giocatori non è corretta per le avversarie incontrate, la difesa è a livello di squadra, la panchina è
  una media. Una costruzione diversa potrebbe fare meglio, ma per regola non si riprova sugli stessi dati.
- Nessun profitto misurato: i book quotano di rado queste linee.

## Come da regole

Il modello dalla rosa v1 si ferma qui. Niente secondo tentativo con altre soglie su queste partite. Strade aperte, da
decidere con l'utente e con regole scritte prima:

- usare la formazione non per ricostruire la squadra da zero ma come **correzione** del modello dal vivo quando
  l'undici di oggi è diverso da quello abituale (assenze pesanti): si può provare sulle stagioni passate, in scarico
  dal 08/12/2026, che queste partite non hanno visto;
- una **regola selettiva sul modello dal vivo** («colpi scelti»), da misurare in avanti.
