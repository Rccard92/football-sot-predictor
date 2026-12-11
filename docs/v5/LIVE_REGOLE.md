# V5 dal vivo — regole v1

Fissate il 22/10/2026, prima della prima lista. Cambiarle vuol dire una nuova versione e la misura riparte.

## Dove gira

- I 16 campionati della V4, partite non ancora iniziate.
- Dati delle squadre: storico football-data del Lab (`cecchino_lab_matches`, stagione in corso aggiornata a mano 1-2 volte a settimana). Gol attesi: motore gol della V4 (V3 Fase 4).
- Quote: istantanee Bet365 e Betfair registrate dalla V4 (mattina, pomeriggio). Per ogni linea si usa la quota migliore tra i due book, e si tiene il book scelto.
- Le liste si costruiscono nei job della V4 (08:00, 12:00, 16:00 ora di Roma e ogni 15 minuti prima delle partite), solo con le partite del giorno: la prima lista esce alle 08:00 con le quote del mattino. Una giocata pubblicata non cambia più (lista sigillata), si aggiungono solo partite nuove prima del calcio d'inizio, finché c'è posto nel massimo giornaliero.
- Confronto con tutti gli altri motori ogni giorno nella pagina "Confronto motori" (`/confronto-motori`).

## Specialisti

| Specialista | Stato | Modello (dall'esame) | Mercati |
|---|---|---|---|
| Tiri in porta v1 | **consigliato** (esame passato) | k = 20, γ = 0,25, dispersione squadra 32,31 / totale 87,64 | tiri in porta totale e per squadra, over e under |
| Angoli v1 | osservazione | k = 20, γ = 0,15, dispersione 12,51 / 67,27 | angoli totale e per squadra |
| Cartellini v1 | osservazione | k = 20, δ = 0,5 (arbitro), dispersione 22,76 / 16,13; cartellini = gialli + 2 × rossi | cartellini totale e per squadra |
| Valore v1 | osservazione (esame fallito) | taratura per fasce della V3 (sviluppo 2021/22-2024/25), probabilità prudente = tarata − 1 errore standard | 1X2, doppia chance, over/under 1,5-3,5, primo tempo, quota 1,80-2,20 |

## Piste dei campionati (dal 25/10/2026, osservazione)

Pareggio Serie B a quota 2,50-3,49; Under 3,5 in Serie A, Championship, Liga, Turchia, Belgio, Bundesliga 2; Over 1,5 in Bundesliga, Premier, Serie B. Solo quota Bet365, sopra la quota minima della pista, nessun massimo giornaliero. Regole complete: `docs/campionati/PISTE_V1_PREREGISTRAZIONE.md`.

## Combo (dal 25/10/2026, osservazione)

Una combo coerente per partita dei 16 campionati (scenari partita aperta, chiusa, dominio casa, dominio ospite), probabilità congiunta con i legami misurati nell'esame (`docs/combo/COMBO_V1_RISULTATO.md`), quota equa tra 1,90 e 2,60. Quota registrata: prodotto delle quote singole Bet365/Betfair se tutte le giocate sono quotate (riferimento), altrimenti nessuna quota e niente profitto calcolato. Quota minima per giocarla = 1,05 / probabilità.

## Regola di decisione

- Specialisti statistici: probabilità prudente = 0,5 + 0,8 × (probabilità − 0,5); quota tra 1,50 e 3,00; si gioca se probabilità prudente × quota ≥ 1,03. Una giocata per partita (la più alta per probabilità prudente × quota), massimo 5 al giorno per specialista.
- Valore: regola della preregistrazione (fascia 1,80-2,20, ≥ 1,03, una per partita, massimo 15 al giorno).
- Puntata 1 unità.

## Misura

- Esito con il regolamento della V4 sulle statistiche post-partita di API-Football.
- CLV = quota presa / quota di chiusura dello stesso book − 1, quando la chiusura esiste.
- **Chiusura, regola fissa dal 18/11/2026 (decisione di Giovanni, non si cambia a metà prova):** è l'istantanea
  "chiusura" che il job della V4 legge ogni 15 minuti prima delle partite, in pratica **circa 30 minuti prima del
  via** (mediana 28'), stesso book e stessa linea della giocata. Si salva anche la quota dell'esito opposto
  (`closing_opposite`) e il **CLV senza margine** = quota presa × probabilità di chiusura senza margine − 1
  (`clv_novig`); il CLV "quota ÷ chiusura − 1" resta per confronto. Se la chiusura non è stata letta, la giocata
  è segnata **"chiusura mancante"**: mai la quota presa al posto della chiusura.
- Le giocate in osservazione si misurano come quelle consigliate, ma nella pagina sono marcate "non consigliata".

## Registro delle deviazioni

- 23/10 e 24/10/2026: le liste sono uscite alle 00:01 (job delle 22:00 UTC, già "oggi" in ora italiana) con le quote lette la sera prima, invece che alle 08:00 con le quote del mattino. Le giocate restano nella misura (nulla si cancella). Corretto il 24/10: nessuna giocata prima delle 08:00 e solo quote lette nel giorno della partita.

## Aggiornamento del 05/12/2026 (versione v5_live_v2_20261205)

Da `docs/v5/esami/STATISTICI_V2_RISULTATO.md`:

- Lo storico della V5 comprende anche le partite V4 finite, cioè ogni partita della mattina prima. Prima si
  fermava all'ultimo caricamento del Lab, il 21/10.
- Nuovo specialista **Tiri totali** (`tiri`, statistica `shots`), in osservazione.
- **Tutti gli specialisti statistici sono in osservazione**: nessuno ha passato l'esame v2, Tiri in porta compreso.
- I Cartellini giocano solo la linea principale di ogni mercato.

## Aggiornamento del 05/12/2026, pomeriggio (versione v5_live_v3_20261205)

Da `docs/v5/esami/FASE2_FORZA_DINAMICA_RISULTATO.md`:

- **Forza dinamica** delle squadre al posto della media delle ultime 30 partite, in tutti gli specialisti
  statistici: le partite recenti pesano di più (dimezzamento ogni 12 partite per tiri e tiri in porta, ogni 24
  per angoli e cartellini) e ogni partita è corretta per la forza dell'avversaria.
- **Linee giocabili** (stato `giocabile`, osservazione): per ogni partita e mercato (tiri, tiri in porta, angoli,
  cartellini × totale/casa/ospite) la linea più alta in quota con probabilità tarata ≥ 70% e quota ≥ 1,20, migliore
  tra Bet365 e Betfair. Il margine sulla quota (probabilità × quota ≥ 1,03) è solo il bollino "anche valore", non
  un filtro. Nessun massimo giornaliero. Specialisti `gioc_<statistica>_<tot|casa|osp>`.

## Aggiornamento del 05/12/2026, sera (stessa versione v5_live_v3_20261205)

- **Cecchino Today mostra solo la V5** nella scheda partita. V2, V2.5, V3 e V3.2 non si calcolano più a ogni clic
  (la scheda chiede solo l'intestazione, `?light=true`). Il Diario analisi continua a usare il dettaglio completo,
  il pannello KPI, la forma, le quote, le classifiche e il registro V3: nulla di questo è cambiato.
- **Verdetto in cima alla scheda** ("Cosa ti propone la V5"): fino a 3 giocabili consigliate, ordinate per
  probabilità. Tiri e tiri in porta sempre, angoli solo con bollino valore, cartellini mai
  (`docs/v5/esami/FASE2_DIAGNOSI.md`). Se non ce n'è nessuna, la scheda lo dice e spiega perché.
- **Combo della partita** (specialista `combo_gioc`, osservazione): 2-4 giocabili di tiri, tiri in porta e angoli
  con la quota più alta fra quelle con probabilità congiunta ≥ 40%. Probabilità congiunta con i legami misurati
  fra tiri in porta e angoli di casa e ospite; tiri e tiri in porta mai insieme. Quota = prodotto delle singole
  (il book può pagare meno). Sigillata una per partita.
- Le statistiche e le tabelle della V5 restano sotto "Mostra statistiche e dettagli della V5".

## Aggiornamento del 07/12/2026: scheda per mercato (stessa versione v5_live_v3_20261205)

Richiesta dell'utente: nella card «Cosa ti propone la V5» di Cecchino Today c'erano circa 25 linee a partita (6/12:
1+ tiro 7,2, falli 4,0, scala tiri 3,9, linee probabili 3,0, parate 1,9, 1+ in porta 1,7, giocabili, combo) e non si
capiva cosa giocare. Ora la card è una scheda fissa con una riga per mercato (`app/services/cecchino_v5/scheda.py`):
tiri, tiri in porta, angoli e cartellini di squadra; tiri, tiri in porta e falli del giocatore; parate del portiere.

- **Giocata della riga** (regola «In evidenza» di Giovanni, 13/10/2026): fra tutte le linee che la V5 sa stimare
  (squadra: ogni linea di totale, casa, ospite; giocatori: le linee sigillate dal motore giocatori e i gradini della
  scala) la probabilità più alta con probabilità ≥ 65%, quota ≥ 1,41 e quota ≥ quota minima (1,05 / probabilità).
  Senza quota Bet365/Betfair conta la quota minima, da trovare sul proprio bookmaker. Nessuna linea: «Nessun consiglio».
- **Affidabilità del mercato**: esiti dei consigli chiusi dal 05/12/2026; finché non bastano, le linee sigillate della
  stessa famiglia che passano la stessa regola, una per partita. Con almeno 50 esiti il mercato è affidabile se vince
  almeno la stima meno 5 punti, altrimenti «non affidabile» e nessun consiglio. Sotto i 50 è «in prova» e si mostra,
  tranne angoli e cartellini, esclusi finché non reggono (dove il book li quota hanno perso, diagnosi fase 2).
- **Misura**: ogni giocata della scheda si sigilla una volta sola come `cons_<mercato>` (stato `consiglio` se mostrata,
  `nascosta` se il mercato è escluso o non affidabile: si sigilla lo stesso, così il mercato si misura sempre). La
  card mostra il consiglio sigillato, non un ricalcolo. Nei Risultati il riepilogo `Scheda V5` e il confronto motori
  contano solo i consigli mostrati.
- Tutte le altre linee (consigliate, probabili, giocatori, combo) restano sotto «Mostra tutte le linee della V5».

## Aggiornamento del 07/12/2026, sera: la prova di ogni mercato della scheda

«In prova» non è più «meno di 50 esiti». Ogni mercato della scheda segue la prova preregistrata in
docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md:

- sotto 100 esiti in prova;
- da 100, bocciato se anche nel caso migliore vince meno della stima o perde;
- a 300, promosso se vince almeno la stima meno 3 punti e guadagna anche nel caso peggiore (intervalli a una coda al 90%).

Angoli e cartellini si mostrano solo da promossi.

- **Quota trovata**: sulla riga del consiglio sigillato si scrive la quota trovata sul proprio bookmaker, solo prima
  del calcio d'inizio (`POST /api/cecchino/v5/scheda/quota`, tabella `cecchino_v5_found_quotes`). Il profitto della
  prova usa quella quota; senza, la quota sigillata, e la card dice quante quote sono vere.
- **Bollino dati scarsi** (storico corto < 10 partite, arbitro non noto, formazione probabile): sigillato nel consiglio.
  Con 50 esiti con bollino e 50 senza, se quelli con bollino vincono più di 5 punti meno, non si mostrano più.
- La card mostra per ogni mercato lo stato (in prova n/300, promosso, bocciato), gli esiti, la percentuale vinta
  contro la stima, il profitto e la quota media.

## Aggiornamento del 08/12/2026 (sera): taratura continua delle linee di squadra (versione v5_live_v5_20261208)

Controllo `docs/v5/esami/TARATURA_CONTINUA_RISULTATO.md`: passano tiri in porta, tiri, angoli e cartellini.

- **Prima**: la probabilità del modello si correggeva a fasce di 5 punti; tutte le linee nella stessa fascia mostravano
  lo stesso numero (quasi sempre 73% e quota minima 1,44) e a parità decidevano differenze minuscole fra le fasce.
- **Adesso**: il valore della fascia vale al suo centro e fra due centri si passa in linea retta
  (`playable.calibrate_continuous`). Stesse tabelle, nessun parametro nuovo. Vale per scheda, giocabili in
  osservazione e verdetto.
- **Non cambia**: modello, dispersioni, regola della scheda (la linea più probabile che paga ancora 1,41, con almeno
  il 65%), colpi scelti, mercati dei giocatori. La prova della scheda non riparte; le giocate già sigillate restano.

## Aggiornamento del 08/12/2026: V5.3 dal vivo su tre mercati di squadra (versione v5_live_v4_20261208)

L'esame V5.3 (docs/v5/esami/V53_RISULTATO.md, eseguito una volta sola il 07/12/2026) lo passano tiri in porta, angoli e
cartellini. I tiri no. Dopo il sì dell'utente:

- **Cosa cambia**: l'attesa dei **mercati di squadra** di tiri in porta, angoli e cartellini (linee giocabili, linee
  probabili, scheda per mercato, verdetto e combo delle giocabili) viene dal modello V5.3
  (`app/services/cecchino_v5/v53_live.py`, `playable.team_breakdown`):
  - tiri in porta: scalino di serie a peso pieno + forza mescolata a metà con quella dei tiri;
  - angoli: scalino di serie a metà peso + forza mescolata a metà con quella dei tiri;
  - cartellini: arbitro storico per paese (anche dalle partite V4, peso 0,75, restringimento 10) + forza mescolata per
    un quarto con quella dei falli; nessuno scalino.
  Scalini, dispersioni e fasce di taratura sono quelli dell'esame (`V53_STEPS`, `V53_R`, `V53_CALIBRATION`).
- **Cosa non cambia**: i tiri di squadra (fase 2), i motori dei giocatori (tiri, tiri in porta, falli, parate: leggono
  ancora `playable.breakdown`), gli specialisti statistici in osservazione, la combo V1, Valore e le piste dei
  campionati. Niente fuori dalla V5: Diario analisi e Progressioni non usano questo codice.
- **Due storici**: quello di oggi (dal 2023) resta com'è; il modello V5.3 gira su un secondo storico, lo stesso
  dell'esame (dal 2021/22, con arbitri V4 e falli). Se il modello V5.3 non si carica, i tre mercati tornano al modello
  della fase 2 (attesa e taratura coerenti) e l'errore compare nel rapporto della lista.
- **Prova della scheda**: per tiri in porta di squadra, angoli e cartellini riparte da zero; contano solo le giocate
  dal 08/12/2026 (`CONS_RESTART`). Angoli e cartellini restano esclusi finché non sono promossi.
- Ogni giocabile, linea probabile e consiglio della scheda porta nel sigillo il modello che l'ha prodotta
  (`model`: `v5.3` oppure `fase2`). La percentuale «vinta nell'esame» della fase 2 non si mostra più per i tre mercati.

## Aggiornamento del 08/12/2026: analista AI via MCP (in prova)

Regole complete in `docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md`, scritte prima del primo giudizio.

- **Cos'è**: Claude dalla chat, collegato al Cecchino con l'MCP, giudica le giocate sigillate della scheda prima del
  calcio d'inizio: `confermo`, `dubbio` o `scarto`, con sei controlli fissi per partita (assenze, turnover,
  motivazione, meteo, allenatore, dati), un motivo e una nota. Nessun token speso dentro il Cecchino.
- **Cosa non fa**: non cambia giocate, probabilità, quote o prova della scheda. Scrive solo in
  `cecchino_v5_analyst_reports` (una riga per partita) e `cecchino_v5_analyst_verdicts` (una per giocata). Diario
  analisi e Progressioni non usano questo codice.
- **Strumenti MCP**: `cecchino_v5_dossier` (elenco del giorno e protocollo; con le partite, il dossier compatto:
  giocate, da dove viene ogni attesa, ultime 5 partite vere, formazione, segnali sui dati), `cecchino_v5_giudica`
  (unica scrittura dell'MCP, solo con l'accesso del proprietario, rifiutata a partita iniziata, servono i giudizi di
  tutte le giocate sigillate della partita), `cecchino_v5_analista_prova` (stato della prova e giudizi con gli esiti).
- **Indirizzi**: `GET /api/cecchino/v5/analista/dossier`, `/prova`, `/giudizi`; `POST /api/audit/v5-analista/giudizi`
  con la chiave di audit.
- **Filtro a monte**: all'MCP arrivano solo le partite con un consiglio mostrato e almeno un canone di esposizione
  (assenze pesanti, calendario fitto, dati scarsi, linea contro le ultime partite, giocatore a rischio rotazione), al
  massimo 15 al giorno (`analyst_exposure.py`).
- **Nella scheda**: sotto la giocata compare «Analista AI (in prova)» con il giudizio. La giocata resta mostrata.
- **Prova**: giocate confermate contro scartate sullo scarto fra esito e stima; giudizio a 300 giocate giudicate con
  esito e almeno 40 scarti; a 600 con meno di 40 scarti è bocciato come filtro. Se bocciato i giudizi spariscono
  dalla scheda; se promosso decide l'utente cosa fare delle scartate.

## Aggiornamento del 08/12/2026 (pomeriggio): solo mercati che si giocano su Bet365

Richiesta dell'utente: il Cecchino deve proporre solo ciò che si può giocare su Bet365. Codice in
`backend/app/services/cecchino_v5/bet365_markets.py`.

- **Lista dei mercati assenti** (`MISSING`, campionato → mercati della scheda): un mercato in lista non si mostra più
  in quel campionato. Il consiglio della scheda si sigilla «nascosta» con il motivo; singole e multiple restano
  «osservate». Così il mercato continua a misurarsi e niente si cancella.
- **Cosa c'è in lista oggi**: solo la Serie B, con tiri di squadra, tiri in porta di squadra, falli del giocatore e
  parate. Verificato sul sito il 08/12/2026 e nell'archivio delle quote Bet365 (110 partite dal 01/10).
- **Tutto il resto resta aperto**: dove c'è un dubbio si procede come se il mercato ci fosse.
- **Pulsante «Non c'è su Bet365»**: accanto a «Ho trovato la quota», su ogni giocata mostrata e non ancora chiusa.
  Salva la segnalazione (`cecchino_v5_market_reports`: giocata, campionato, mercato, chi, quando); si può annullare, e
  l'annullamento non cancella la riga. La segnalazione non cambia la giocata.
- **Aggiornamento della lista**: quando l'utente lo chiede dalla chat si legge
  `GET /api/cecchino/v5/mercati-assenti` (segnalazioni per campionato e mercato, e cosa è già escluso), si verifica
  con l'archivio delle quote e, se serve, sul sito, poi si aggiunge la voce a `MISSING` e si pubblica.
- **Limite**: l'archivio contiene ciò che il fornitore passa di Bet365 (una linea per mercato, niente mercati presenti
  solo nel Bet Builder); il sito apre alcuni mercati solo vicino alla partita. Per questo una voce entra in lista solo
  dopo una verifica, non per un singolo «non risulta».

### Prima lettura delle segnalazioni (08/12/2026, sera)

Undici segnalazioni dell'utente: 3 in Serie B (mercati già esclusi; le giocate erano state sigillate prima della regola)
e 8 nel Championship. Sito letto lo stesso giorno, senza accesso, su Millwall-Sheffield Utd, Wrexham-Charlton e
Swansea-Bolton.

- **Championship, falli del giocatore (3 segnalazioni) e parate**: assenti da «Bet Builder Max», «Rapide giocatori»
  (solo goal, tiri in porta, tiri) e «Cartellini/falli» (solo cartellini). Entrano in `MISSING`. Sulle parate il
  fornitore passa una quota Bet365 (Swansea-Bolton), ma sul sito italiano la sezione non c'è: conta il sito.
- **Championship, tiri in porta di squadra (5 segnalazioni)**: ci sono, ma solo in «Bet Builder Max» › «Totale tiri in
  porta», con il menu per scegliere la squadra (linee 1,5-6,5 di squadra e 4,5-9,5 totali, più di e meno di). Le schede
  «Tiri» e «Altro» sono vuote. Non si escludono: entrano in `PRESENT` con il punto del sito dove si trovano, e
  l'elenco delle segnalazioni le mostra come verificate. L'utente ha confermato lo stesso giorno che in «Bet Builder
  Max» Bet365 accetta anche una sola selezione: il mercato vale quindi anche come singola.
- **Linee**: in «Bet Builder Max» i tiri totali della partita hanno linee a passo 2 (Wrexham-Charlton: 19,5, 21,5 …
  33,5), mentre la scheda sceglie la linea senza conoscere la griglia del sito (nella stessa partita proponeva 28,5).
  Una linea che manca non è un mercato che manca: non entra in `MISSING`.
- **Riga «Su Bet365: …»** (chiesta dall'utente il 08/12/2026): per i mercati in `PRESENT` la card della pagina
  «Cecchino V5» e la scheda della partita mostrano, sotto i pulsanti, il punto del sito dove si trova la giocata
  (campo `bet365_where`; per le linee di una sola squadra si aggiunge «scegli la squadra dal menu»). Solo
  informazione: non cambia la giocata e sparisce a giocata chiusa.

## Aggiornamento del 11/12/2026: tiri solo nei cinque maggiori e solo «più di»; angoli e cartellini in prova

Il giorno 11/12 l'utente ha fatto 13 segnalazioni «Non c'è su Bet365», nella mattina, su: Ligue 2 (5),
2. Bundesliga (2), Belgio, Championship, Portogallo, Segunda, Turchia e un «meno di» in Liga. Ha anche trovato
3 quote nei campionati maggiori: Serie A, Bundesliga e Ligue 1, tutte su linee «più di». Sua decisione, lo
stesso giorno:

- **Tiri e tiri in porta di squadra** (`tiri_squadra`, `porta_squadra`) solo in Premier League, Liga, Serie A,
  Bundesliga e Ligue 1 (`SHOT_LEAGUES`). Fuori da questi cinque il mercato si sigilla nascosto: si continua a
  misurare, ma non si mostra. Vale anche per singole e multiple (tiri in porta di squadra), che restano osservate.
  La regola supera la voce `PRESENT` del Championship, che resta solo per le giocate sigillate prima.
- **Nei cinque maggiori solo il «più di»** (`OVER_ONLY`). La scheda sceglie la sua giocata fra le sole linee «più di».
  Prima poteva proporre un «meno di», che su Bet365 non c'è. Una singola o una multipla «meno di» si sigilla
  osservata, con il motivo «Su Bet365 per questo mercato c'è solo il «più di»».
- **Angoli e cartellini** tornano in prova come gli altri mercati (`CONS_PRIOR_OFF` vuoto). Erano esclusi a priori dal
  05/12: nella diagnosi della fase 2 avevano perso dove il book li quotava. Restano la bocciatura anticipata da 100
  esiti e il giudizio a 300. Da nascosti, dal 05/12 all'11/12, avevano vinto 27 su 34 gli angoli e 26 su 34 i
  cartellini, con una stima media del 73%. Sono troppo pochi esiti per dire che reggono: serve la prova.
- Le giocate già sigillate non cambiano: la regola vale dal sigillo successivo, quello delle 10:00 del 12/12.

## Aggiornamento del 11/12/2026: verdetto sulla quota trovata

Richiesta dell'utente: quando scrive la quota trovata su Bet365, la pagina deve dire subito se conviene giocarla.
Codice: `frontend/src/lib/v5QuotaVerdict.ts` per il verdetto e `backend/app/services/cecchino_v5/quota_check.py` per
la linea più sicura.

- **Non conviene**: la quota è sotto la quota minima della giocata, cioè 1,05 / stima.
- **Conviene**: la quota è uguale o sopra la quota minima.
- **Quota molto più alta del previsto**: la probabilità che la quota fa pensare (1 / quota) è sotto la stima del
  Cecchino di almeno 15 punti (`ALARM_GAP`). Bet365 vede la partita in modo molto diverso, quindi si controllano
  notizie e formazioni. Esempio: Udinese over 5,5 tiri in porta, stima 64%, quota 2,25 (44%).
- **Linea più sicura**: con la spia la pagina mostra la stessa giocata una linea più prudente: per un «più di» la linea
  sotto, per un «meno di» quella sopra. Accanto ci sono la stima dello stesso modello e la quota minima. Per le singole
  e le multiple si usa la stima grezza del modello dal vivo, per la scheda quella tarata del suo modello. Non c'è per
  i mercati dei giocatori.
- Il verdetto compare mentre si scrive la quota e resta sotto la quota salvata. È solo informazione: non cambia la
  giocata sigillata, la sua prova, né la quota che conta per la prova (la quota trovata, come prima).
