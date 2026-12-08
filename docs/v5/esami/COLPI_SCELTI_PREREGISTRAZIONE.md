# Colpi scelti della V5 — preregistrazione della prova in avanti (08/12/2026)

Scritta prima del primo colpo sigillato. Le regole non cambiano a prova in corso: una modifica va scritta nel registro
in fondo, con data e motivo, e vale solo per i colpi sigillati dopo.

## Perché

L'esame «dalla rosa» (`ROSA_V1_RISULTATO.md`) ha detto due cose: il modello di squadra di oggi è la stima migliore
delle tre, e il difetto delle giocate «tutte uguali» sta nella regola che sceglie, non nella stima. Nello stesso esame
una regola selettiva ha retto sui tiri in porta: 191 giocate in 37 giorni, vinte al 59,2% contro una stima del 59,9%.
Quella prova era fatta con la stima mista (rosa più medie): con il modello di oggi non è stata esaminata. Per questo
si misura in avanti.

Richiesta dell'utente (08/12/2026): poche giocate, ragionate, con il motivo scritto. **Niente è obbligatorio**: né un
numero di partite, né un numero di giocate, né le combo. Se un giorno non c'è niente, la lista resta vuota.

## Cos'è un colpo scelto

Solo tiri in porta di squadra (totale, casa, ospite). Per ogni partita e per ogni lato:

- **stima del modello**: l'attesa del modello dal vivo (V5.3) e le probabilità delle linee con la sua dispersione,
  senza la taratura a fasce (che darebbe lo stesso numero a tutte le linee fra 70% e 75%);
- **medie di stagione**: media del campionato di quest'anno × quanto ha fatto la squadra quest'anno × quanto ha
  concesso l'avversaria quest'anno, medie semplici con un freno di 3 partite (le stesse dell'esame dalla rosa);
- **tesi**: sulla stessa linea e nello stesso verso, probabilità del modello meno probabilità delle medie;
- è un **colpo** la linea con probabilità del modello fra 55% e 65% e tesi di almeno 8 punti; per lato, quella con la
  tesi più grande.

Le due squadre devono avere almeno 5 partite di quest'anno ed essere collegate allo storico. Altrimenti niente colpo.

## Gamba da combo

Stessa regola su linee più probabili: probabilità del modello fra 68% e 78% e tesi di almeno 5 punti; per lato, quella
con la tesi più grande. Si segna a parte. Due o più gambe sulla stessa partita si possono sommare: non è un obbligo e
la probabilità della combo non è il prodotto delle singole (i tiri in porta di casa, ospite e totale sono legati).

## Mostrati e osservati

La regola qui sopra (8 punti per i colpi, 5 per le gambe) decide cosa si **sigilla**. Si **mostrano** solo le distanze
forti: almeno **12 punti** per i colpi e almeno **8** per le gambe. Gli altri restano «osservati»: sigillati e misurati,
ma non si vedono nella card, non espongono la partita all'analista AI e non si giudicano.

Il giudizio della prova riguarda i mostrati. Sugli osservati si riportano gli stessi numeri, per vedere se la soglia è
messa bene: se col tempo gli osservati vincono quanto i mostrati, la soglia si potrà abbassare (con una riga nel
registro), non il contrario per fare numero.

## Il motivo scritto

Ogni colpo porta, sigillati insieme alla giocata: quanto si aspetta il modello, quanto dicono le medie di stagione e da
dove viene la differenza (attacco della squadra, difesa dell'avversaria, media del campionato), in ordine di peso. Sono
i numeri che il modello pesa in modo diverso dalle medie, non notizie: quelle le controlla l'analista AI.

## Sigillo e quota

Si sigillano insieme alla lista della V5, una volta sola per partita, lato e tipo, prima del calcio d'inizio. La quota
segnata è la quota minima (1,05 / probabilità), perché i book quotano di rado queste linee. Chi usa Cecchino Today può
scrivere la quota trovata, prima del calcio d'inizio.

## Cosa si misura e quando si giudica

Per i colpi e, a parte, per le gambe: giocate chiuse (vinta o persa), percentuale vinta, stima media del modello,
probabilità media delle medie di stagione, limite basso della percentuale vinta (una coda, 90%).

- **Sotto 150 chiuse**: in prova. Nessuna scadenza: se i colpi sono pochi, ci vuole più tempo.
- **Da 150 chiuse, reggono** se vincono almeno quanto stima il modello meno 3 punti **e** vincono più di quanto
  dicevano le medie anche nel caso peggiore (limite basso sopra la probabilità media delle medie).
- Altrimenti **non reggono**.

Il profitto si riporta solo sui colpi con una quota trovata, come informazione: non entra nel giudizio finché le quote
trovate sono poche.

## Dove si vedono

In un riquadro «Colpi scelti · in prova» nella card V5 della partita, solo quando la partita ne ha. Non sostituiscono
la scheda per mercato e non entrano nella sua prova. Elenco del giorno: `GET /api/cecchino/v5/colpi`.

## Analista AI

Una partita con un colpo viene esposta all'analista AI (canone «colpo») e i colpi e le gambe si giudicano come le
giocate della scheda. Il giudizio dell'analista non cambia la prova dei colpi.

## Cosa non cambia

Il modello, la scheda per mercato, la sua prova, il Diario analisi e le Progressioni.

## Dove sta

`backend/app/services/cecchino_v5/colpi.py`; sigillo in `pipeline._place_colpi`.

## Registro delle modifiche

- 08/12/2026, prima del primo colpo sigillato e senza aver visto nessun esito: aggiunta la distinzione fra mostrati
  (12 punti i colpi, 8 le gambe) e osservati. Motivo: l'anteprima del calcolo sulle 13 partite del giorno dava 9 colpi
  con la soglia di 8 punti, cioè un colpo in quasi ogni partita. Nell'esame dalla rosa la stessa soglia ne dava circa
  uno ogni tre partite perché quella stima era per metà ancorata alle medie di stagione; il modello dal vivo non lo è,
  quindi si allontana più spesso. «Pochi» era la richiesta: si mostrano solo le distanze forti (1 colpo e 4 gambe sulle
  stesse 13 partite). Non è un numero da raggiungere: nei giorni senza distanze forti non si mostra niente.
- 08/12/2026, solo nomi (richiesta dell'utente): a schermo il colpo si chiama «singola» e la gamba «multipla». Regole,
  soglie, prova e chiavi interne (`colpo_*`, `gamba_*`) non cambiano.
- 08/12/2026 — **solo dove si gioca su Bet365** (richiesta dell'utente; `bet365_markets.py`). Singole e multiple sono
  linee sui tiri in porta di squadra: nei campionati dove Bet365 non ha quel mercato (per ora la Serie B) restano
  sigillate come osservate, non si mostrano e non entrano nella prova dei mostrati. Soglie e regola non cambiano.
