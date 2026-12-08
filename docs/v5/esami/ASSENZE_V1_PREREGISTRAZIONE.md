# Assenze dei titolari e tiri in porta (v1) — preregistrazione dell'esame (08/12/2026)

Scritta prima di calcolare qualunque numero sui risultati. Le regole non cambiano dopo: una modifica va scritta nel
registro in fondo, con data e motivo, prima di lanciare l'esame. L'esame si lancia **una volta sola**
(`v5_assenze_exam_20261208`, codice in `backend/app/services/cecchino_v5/assenze_exam.py`,
`GET /api/cecchino/v5/assenze-exam?start=true`). Nessuna quota entra nel calcolo.

## Perché

L'obiettivo dell'utente (07 e 08/12/2026): partire dalla rosa e dalla formazione di ogni squadra, con giocate poche e
ragionate. L'esame «V5 dalla rosa» dell'08/12 ha detto che sommare i giocatori **non** batte il modello di oggi. Resta
una domanda più stretta, quella che l'analista si fa a mano su ogni partita:

- **quando non partono i titolari che fanno i tiri in porta della squadra, il modello la sopravvaluta?**
- **quando all'avversaria mancano i difensori titolari, la squadra tira in porta più di quanto dice il modello?**

## Cosa è già stato provato (da non ripetere)

| Esame | Dati | Cosa provava | Esito |
|---|---|---|---|
| C1 formazioni (05/12/2026) | 2026/27, circa 1.000 partite per scegliere | forza degli undici titolari sui tiri e tiri in porta | non passa: peso scelto 0 |
| Squadre v1 (04/11/2026) | 2023/24–2025/26, gol | assenze e formazione ufficiale sui gol | non passa; effetto nel verso giusto (chi ha assenze segna meno, e segna di più chi le ha di fronte) ma troppo piccolo |
| Squadre v2 (06/11/2026) | 2022/23–2025/26, gol | valore del giocatore dalla differenza reti | non passa |
| V5 dalla rosa (08/12/2026) | 2026/27 | somma dei giocatori al posto del modello | non passa |

Questo è quindi il **quinto** esame sulla stessa idea. È lecito solo perché cambia tutto ciò che conta:

- **dati nuovi**: i tiri in porta di ogni giocatore delle stagioni 2021/22–2025/26 esistono dalla mattina dell'08/12/2026
  (31.373 partite; la somma dei giocatori coincide con il totale di squadra in ogni stagione). Nessun esame li ha mai visti;
- **domanda diversa**: non «la formazione migliora tutte le partite?» (C1), ma «le assenze pesanti, proprie e
  dell'avversaria, spostano i tiri in porta?», misurata dove le assenze ci sono;
- **molte più partite**: circa 6.000 per stagione contro le 1.000 di C1.

Se non passa nemmeno questo, la strada «formazione dentro i totali di squadra» **si chiude**: nessuna versione 2 sugli
stessi dati.

## Dati

- 16 campionati, partite finite in `cecchino_v4_fixtures` con le righe dei giocatori (`cecchino_v4_player_minutes`:
  titolare sì/no, ruolo, minuti, tiri in porta).
- **Solo tiri in porta**, lato squadra (casa e ospite). I tiri totali restano fuori: nelle partite vecchie il fornitore
  non assegna ai giocatori i tiri respinti. Angoli e cartellini restano fuori.
- Stagioni: **2021/22** solo per avviare il modello; **sviluppo** 2022/23, 2023/24 e 2024/25; **esame** 2025/26;
  **conferma** 2026/27 fino al giorno prima del lancio.
- Avvertenza: il 2025/26 è già stato guardato dagli esami della fase 2 e della V5.3 (per il modello, non per le
  formazioni). Per questo c'è la conferma sul 2026/27.

## Il riferimento

Il modello dal vivo di oggi per i tiri in porta (V5.3, `playable.team_breakdown`), calcolato per ogni partita solo con
quello che si sapeva prima di quel giorno, con la sua dispersione (36,4 per il lato squadra). Non si ritocca.

## I due indici

Per ogni squadra e partita, **solo con le partite precedenti della stessa stagione** (mai la stagione prima: un
giocatore vale per quello che fa quest'anno):

- **finestra**: le ultime 10 partite di campionato della squadra (servono almeno 6);
- **titolare abituale**: chi è partito titolare in almeno il 60% delle partite della finestra.

**Indice d'attacco M** (assenze proprie) = tiri in porta fatti nella finestra dai titolari abituali che oggi **non**
partono titolari, divisi per i tiri in porta della squadra nella finestra (servono almeno 10 tiri in porta di squadra).
M = 0,30 vuol dire che oggi non parte chi ha fatto il 30% dei tiri in porta recenti.

**Indice di difesa D** (assenze dell'avversaria) = minuti giocati nella finestra dai **difensori** titolari abituali
dell'avversaria che oggi non partono, divisi per i minuti di tutti i suoi difensori titolari abituali (servono almeno
2 difensori abituali). Difensore = ruolo prevalente «D» nella finestra. D = 0,50 vuol dire che non parte metà della
difesa solita. Il portiere non entra: il tiro in porta si conta prima della parata. I centrocampisti non entrano: il
dato non distingue quelli difensivi.

Quanto sono frequenti (contato il 08/12 sul solo 2024/25, **senza guardare i risultati**, su circa 10.400 squadre-partita):

| Indice | Zero | Basso | Medio | **Pesante** |
|---|---|---|---|---|
| M (attacco) | 11% | sotto 0,10: 25% | 0,10–0,30: 46% | **da 0,30: 17%** |
| D (difesa avversaria) | 33% | sotto 0,25: 21% | 0,25–0,50: 34% | **da 0,50: 11%** |

Un po' di rotazione c'è quasi sempre: per questo le soglie delle **assenze pesanti** sono **M ≥ 0,30** e **D ≥ 0,50**.

Si usa la formazione **ufficiale** della partita: nelle stagioni passate è l'unica che esiste (le formazioni probabili
si salvano solo dal 06/12/2026). È il caso migliore possibile.

## La correzione

Attesa corretta della squadra = attesa del modello × exp(−γ × (M − m0)) × exp(δ × (D − d0)), con il fattore totale
limitato fra 0,75 e 1,25. M è della squadra, D dell'avversaria.

- **m0, d0** = M e D medi sullo sviluppo: il modello contiene già la rotazione normale, quindi si corregge solo lo
  scarto dal solito.
- **γ e δ** scelti insieme sullo sviluppo, ciascuno fra 0 / 0,15 / 0,30 / 0,45 / 0,60 (25 coppie), con la log-loss più
  bassa sulle linee del lato squadra (le stesse linee della fase 2); a parità, la coppia con la somma più piccola.
  Peso 0 vuol dire che quella parte non corregge niente.

## Giudizio (una volta sola, sull'esame 2025/26)

Si valutano le squadre-partita con i due indici calcolabili e con l'attesa del modello. La differenza è sempre
log-loss del modello − log-loss corretta (positiva = la correzione sbaglia meno), con forbice al 95% (media ± 1,96
errori standard): più severa del solito 90% perché ci sono due modi di passare.

**Passa per tutte le partite** se, tutte vere:

1. almeno uno fra γ e δ è maggiore di 0;
2. su tutte le squadre-partita dell'esame la differenza media ha il limite inferiore sopra zero;
3. conferma 2026/27: la stessa differenza media non è negativa.

**Passa solo per le assenze pesanti** se la prima non riesce e, tutte vere:

1. almeno uno fra γ e δ è maggiore di 0;
2. sulle squadre-partita dell'esame con assenza pesante (M ≥ 0,30 **oppure** D dell'avversaria ≥ 0,50) la differenza
   media ha il limite inferiore sopra zero, e sono almeno 500;
3. lo scarto medio fra tiri in porta reali e attesi è più vicino a zero con la correzione che senza, misurato
   separatamente dove pesa l'attacco (M ≥ 0,30) e dove pesa la difesa (D ≥ 0,50), per ogni parte con peso maggiore di 0;
4. conferma 2026/27 sulle squadre-partita con assenza pesante: la differenza media non è negativa.

Altrimenti **non passa**. Se le squadre-partita con assenza pesante sono meno di 500, quella parte è **non
giudicabile**, non bocciata. Dal vivo entra solo la parte (attacco, difesa o tutte e due) che ha avuto peso maggiore di 0.

Solo misura, non criterio: rapporto reale / atteso per fasce di M e di D (sviluppo ed esame), le due parti da sole
(solo γ, solo δ), effetto sul totale della partita, e quanto spesso una linea oggi fra 55% e 78% cambierebbe fascia
con la correzione.

## Cosa succede dopo: il doppio controllo (richiesta dell'utente, 08/12/2026)

L'utente gioca al mattino e vuole due passaggi: una prima giocata sulla formazione **probabile**, poi un controllo
quando esce la formazione **ufficiale**.

**Se l'esame passa** (in uno dei due modi) si costruisce così, dentro i colpi scelti e sempre in prova:

1. **Prima giocata, al sigillo del mattino (verso le 10:00)**: i due indici si calcolano sulla formazione probabile
   (SportAPI) e l'attesa corretta entra nella regola dei colpi scelti. La giocata dice su quale formazione è
   calcolata; se la probabile non c'è, lo dice e usa il modello senza correzione.
2. **Controllo alla formazione ufficiale (circa un'ora prima, il giro che già la scarica ogni 15 minuti)**: si
   ricalcola tutto e ogni giocata del mattino prende uno di tre esiti, con il motivo scritto (chi non parte e quanto
   pesava):
   - **confermata**: la stessa linea supera ancora la regola;
   - **non confermata**: non la supera più;
   - **nuova giocata**: un'altra linea della partita supera la regola solo adesso; si sigilla in quel momento.
3. **Niente si cancella**: la giocata del mattino resta sigillata con il suo risultato. La prova conta a parte le
   confermate, le non confermate e le nuove, così si vede se il secondo controllo fa bene a togliere e ad aggiungere.
4. La prova dei colpi scelti riparte da zero per le giocate fatte con la correzione (versione nuova): quelle di oggi
   restano contate per conto loro.

Cosa l'esame **non** può dire: quanto è affidabile la formazione probabile del mattino. Le probabili si salvano dal
06/12/2026 (45 partite finite al giorno 08/12), quindi quella parte si misura solo in avanti: quanti degli undici
probabili partono davvero e quante giocate del mattino vengono poi confermate.

**Se l'esame non passa**: la formazione non entra nei numeri, quindi un «confermata / non confermata» calcolato sarebbe
finto e non si costruisce. Resta possibile un **avviso** alla formazione ufficiale («non partono due titolari abituali
che facevano il 35% dei tiri in porta»), che non cambia la giocata ma si misura in avanti; e resta il controllo
dell'analista. Si decide con l'utente dopo aver visto il risultato.

## Cosa non entra

- L'elenco degli infortunati delle stagioni passate: non è verificato che contenga solo ciò che si sapeva prima della partita.
- Nessun obbligo di numero: l'esame non chiede quante giocate escono, misura solo se la stima migliora.

## Registro delle modifiche

- 08/12/2026 — prima stesura. Prima di scriverla si è contata la sola frequenza dell'indice M nel 2024/25 (nessun
  risultato guardato) per fissare la soglia delle assenze pesanti.
- 08/12/2026, prima di scrivere il codice e senza aver visto nessun risultato, su richiesta dell'utente:
  1. **entrano le assenze dell'avversaria** (indice di difesa D, peso δ, soglia pesante 0,50 fissata contando la sola
     frequenza di D nel 2024/25); il giudizio sulle assenze pesanti vale per M ≥ 0,30 oppure D ≥ 0,50; il limite del
     fattore passa da 0,75–1,15 a 0,75–1,25;
  2. **doppio controllo** scritto in «Cosa succede dopo»: prima giocata sulla formazione probabile, controllo alla
     formazione ufficiale con tre esiti. Prima era solo «si propone una prova in avanti».
- 08/12/2026, scrivendo i test e senza aver visto nessun risultato: la regola 3 delle assenze pesanti guardava lo scarto
  medio su tutte le assenze pesanti insieme. Ma assenze proprie (meno tiri in porta) e assenze dell'avversaria (più tiri
  in porta) spingono in versi opposti e nella media si annullano: lo scarto si guarda separato per attacco e per difesa.
