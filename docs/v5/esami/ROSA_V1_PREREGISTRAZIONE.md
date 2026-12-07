# V5 dalla rosa (v1) — preregistrazione dell'esame (08/12/2026)

Scritta prima di calcolare qualunque numero. Le regole non cambiano dopo: una modifica va scritta nel registro in
fondo, con data e motivo, prima di lanciare l'esame. L'esame si lancia una volta sola.

## Perché

Richiesta dell'utente (07 e 08/12/2026): la V5 deve partire dalla rosa di ogni squadra, dalle formazioni e dalle
statistiche dei singoli giocatori, e confrontarle con l'avversaria. Le giocate devono essere poche, ragionate e con il
motivo scritto: non una linea al 70–75% per ogni partita.

Tre difetti trovati sui mercati di squadra di oggi:

1. la regola della scheda («la linea più probabile che paga ancora 1,41») dà una giocata per ogni partita, sempre fra
   70% e 74%: non esprime un'opinione sulla partita;
2. il modello di squadra non usa i giocatori e tira le squadre verso la media (esempio: la difesa del Modena, che
   quest'anno concede il 35% in meno della media, vale solo l'11% in meno);
3. dove il book quota quelle linee, paga spesso meno del pari.

## Cosa si esamina

Tiri in porta e tiri di squadra (casa, ospite, totale), stagione 2026/27, i 16 campionati. Angoli e cartellini restano
fuori da questa prima versione: per gli angoli non esiste un dato per giocatore.

Tre modi di stimare quanti tiri (o tiri in porta) farà ogni squadra, tutti calcolati solo con le partite giocate prima
di quel giorno:

- **Dal vivo**: il modello di oggi (fase 2 per i tiri, V5.3 per i tiri in porta), così com'è.
- **Numeri di stagione**: media del campionato di quest'anno × quanto ha fatto la squadra quest'anno × quanto ha
  concesso l'avversaria quest'anno, medie semplici con un piccolo freno (3 partite). È la stima «banale»: quella che
  farebbe chiunque guardando la classifica e le medie.
- **Dalla rosa**: la somma di quello che producono gli undici titolari, più la panchina, contro quanto concede
  l'avversaria.

### Dalla rosa, in dettaglio

- Per ogni giocatore: tiri (o tiri in porta) ogni 90 minuti **di questa stagione**, con le partite recenti che pesano
  di più (il peso si dimezza ogni H partite del giocatore) e un freno verso la media del suo ruolo nel suo campionato
  (pesa come K partite intere). Chi ha giocato poco vale quindi quasi come la media del ruolo.
- Titolari: gli undici partiti dall'inizio. Ognuno conta per i minuti medi di un titolare.
- Panchina: i minuti che restano, al ritmo dei subentrati di quella squadra quest'anno (con freno verso la media).
- Avversaria: quanto concede quest'anno (lo stesso numero dei «numeri di stagione»). Non esiste un dato di quanto
  concede il singolo difensore: questa parte resta a livello di squadra.
- Casa o fuori: il rapporto del campionato fra chi gioca in casa e chi fuori.
- Una sola costante di scala per statistica, calcolata sullo sviluppo, porta la somma dei giocatori al livello dei
  totali di squadra.
- I tiri per giocatore delle partite più vecchie arrivano dal fornitore senza i tiri respinti: si riportano al totale
  della squadra di quella partita, che è noto.
- Stima finale = numeri di stagione e stima dalla rosa mescolati con peso w.

**Stagioni passate**: in questa versione non entrano affatto. Regola dell'utente (08/12/2026): non possono mai pesare
come la stagione in corso. Se in futuro entreranno, sarà solo come punto di partenza che sparisce nelle prime partite.

### Cosa si sceglie sullo sviluppo

H fra 4 e 8 partite, K fra 2 e 5 partite, w fra 0,25 / 0,5 / 0,75 / 1: sedici combinazioni per statistica. Vince quella
con l'errore più basso sullo sviluppo.

## Periodi

- **Sviluppo**: partite dal 01/08/2026 al 31/10/2026.
- **Esame**: partite dal 01/11/2026 al giorno prima del lancio.
- Una partita conta solo se le due squadre hanno già almeno 5 partite di quest'anno e tutti e tre i modi danno una
  stima (squadre collegate allo storico, undici titolari noti).

## Metro

Lo stesso degli esami precedenti: errore medio per partita (log-loss) sulle linee dichiarate nella fase 2 (tiri in
porta: totale 7,5 / 8,5 / 9,5, casa 3,5 / 4,5, ospite 2,5 / 3,5; tiri: totale 22,5 / 24,5 / 26,5, casa 11,5 / 13,5,
ospite 9,5 / 11,5). Stessa dispersione del modello dal vivo per tutti e tre: il confronto riguarda solo la stima.
Differenze appaiate partita per partita, forbice al 90%.

## Giudizio (per statistica, sul periodo d'esame)

1. **Meglio del modello dal vivo**: differenza «dal vivo − dalla rosa» positiva con il limite basso sopra zero.
2. **Meglio dei numeri di stagione**: differenza «numeri di stagione − dalla rosa» positiva con il limite basso sopra
   zero. Se la rosa non batte le medie semplici, i giocatori non aggiungono niente.
3. **Le giocate scelte reggono** (vedi sotto).

La statistica **passa** se valgono la 1 e la 2 e le giocate scelte non sono bocciate (vedi sotto: se sono troppo poche
per giudicarle non è una bocciatura). Si riportano comunque, per informazione, «dal vivo − numeri di
stagione»: se le medie semplici battono il modello dal vivo e la rosa no, il difetto è il freno del modello di oggi e
si propone di correggere quello, con un suo esame.

## Le giocate scelte

Regola dichiarata, uguale per tutte le partite d'esame:

- per ogni partita e per ogni lato (totale, casa, ospite) si guardano le linee dove la stima dalla rosa dà una
  probabilità fra 55% e 65% (quote intorno a 1,60–1,90);
- la **tesi** è la distanza, sulla stessa linea e nello stesso verso, fra la probabilità dalla rosa e quella dei
  numeri di stagione;
- è una giocata scelta solo se la tesi è di almeno **8 punti**. Si prende, per lato, quella con la tesi più grande.

Reggono se, sul periodo d'esame:

- sono almeno 150;
- vincono almeno quanto stima la rosa, meno 3 punti;
- vincono più di quanto dicono i numeri di stagione anche nel caso peggiore (limite basso a una coda al 90% sopra la
  probabilità media dei numeri di stagione).

Sotto 150 giocate la regola **non è giudicabile**: non è una bocciatura, perché nessun numero di giocate è
obbligatorio. In quel caso la statistica si giudica sulla 1 e sulla 2 e le giocate scelte si misurano in avanti, finché
non sono abbastanza. Sono bocciate solo se, essendo almeno 150, non vincono quanto stimato o non più delle medie.
Per informazione si riportano anche le soglie a 5 e a 12 punti.

## Gambe da combo (giudicate a parte)

Richiesta dell'utente (08/12/2026): una linea a quota bassa, 1,30–1,35, da sola vale poco, ma due o tre sulla stessa
partita fanno una combo intorno a quota 2. Quindi si guarda anche questa regola:

- linee dove la stima dalla rosa dà una probabilità fra 68% e 78%;
- tesi di almeno **5 punti** rispetto ai numeri di stagione; per lato, quella con la tesi più grande.

Si giudica con gli stessi tre controlli delle giocate scelte (almeno 150, vincono quanto stima la rosa meno 3 punti,
vincono più dei numeri di stagione anche nel caso peggiore). **Non cambia il giudizio sulla statistica**: dice solo se
queste linee si possono usare come gambe. Si riporta anche in quante partite ce ne sono almeno due.

In questa versione le gambe sono solo tiri e tiri in porta. Cartellini e angoli, che l'utente vuole nelle combo,
restano sul modello di oggi finché non hanno un loro esame.

## Quante giocate

Nessun numero da raggiungere. Regola dell'utente (08/12/2026): «l'obiettivo è avere le partite giuste, non un numero
di partite giuste»; dieci al giorno sono già tante. Ribadita prima del lancio: niente è obbligatorio, né un numero di
partite né le combo; si agisce in base a quello che c'è davanti, e «oggi niente» è una risposta valida. La soglia della
tesi non si abbassa per averne di più. Il minimo di 150 giocate serve solo a poter giudicare l'esame, non è un
obiettivo: se sono meno, la regola resta non giudicata.
L'esame riporta quante giocate scelte escono in media al giorno.

## Cosa succede dopo

- Se una statistica passa: si propone all'utente una sezione «colpi scelti» con quella regola e il motivo scritto di
  ogni giocata (chi produce i tiri, cosa concede l'avversaria, chi manca). Non entra dal vivo da sola e la scheda di
  oggi non si tocca senza una decisione (la regola di Giovanni sulla giocabile da 1,41 resta sua).
- Se non passa: non entra. Niente secondo tentativo con altre soglie sugli stessi dati.

## Limiti noti

- L'esame usa gli undici partiti davvero (come avere la formazione ufficiale). Al mattino si lavora sulla probabile,
  che sbaglia in media uno o due titolari: dal vivo il risultato sarà un po' peggiore.
- Sviluppo ed esame sono nella stessa stagione e l'esame ha circa 700 partite: le forbici saranno larghe.
- Il profitto non si può misurare sul passato: i book quotano di rado queste linee. Si misurerà in avanti, con le
  quote trovate.
- La resa dei giocatori non è corretta per la forza delle avversarie incontrate.

## Dove sta

`backend/app/services/cecchino_v5/rosa_exam.py`, sola lettura, `GET /api/cecchino/v5/rosa-exam?start=true`.

## Registro delle modifiche

- 08/12/2026, prima del lancio e prima di qualunque numero: aggiunte le gambe da combo (giudicate a parte) e la regola
  «nessun numero di giocate da raggiungere», su indicazione dell'utente arrivata mentre si scriveva il codice.
- 08/12/2026, prima del lancio e prima di qualunque numero: con meno di 150 giocate scelte la regola è «non
  giudicabile» e non più «non passa». Motivo: l'utente ha ribadito che nessun numero è obbligatorio; bocciare il modello
  perché trova poche giocate sarebbe stato il contrario.
