# Assenze dei titolari e tiri in porta (v1) — preregistrazione dell'esame (08/12/2026)

Scritta prima di calcolare qualunque numero sui risultati. Le regole non cambiano dopo: una modifica va scritta nel
registro in fondo, con data e motivo, prima di lanciare l'esame. L'esame si lancia **una volta sola**
(`v5_assenze_exam_20261208`, codice da scrivere in `backend/app/services/cecchino_v5/assenze_exam.py`,
`GET /api/cecchino/v5/assenze-exam?start=true`). Nessuna quota entra nel calcolo.

## Perché

L'obiettivo dell'utente (07 e 08/12/2026): partire dalla rosa e dalla formazione di ogni squadra, con giocate poche e
ragionate. L'esame «V5 dalla rosa» dell'08/12 ha detto che sommare i giocatori **non** batte il modello di oggi. Resta
una domanda più stretta, quella che l'analista si fa a mano su ogni partita: **quando mancano i titolari che fanno i
tiri in porta della squadra, il modello di oggi la sopravvaluta?**

## Cosa è già stato provato (da non ripetere)

| Esame | Dati | Cosa provava | Esito |
|---|---|---|---|
| C1 formazioni (05/12/2026) | 2026/27, circa 1.000 partite per scegliere | forza degli undici titolari sui tiri e tiri in porta | non passa: peso scelto 0 |
| Squadre v1 (04/11/2026) | 2023/24–2025/26, gol | assenze e formazione ufficiale sui gol | non passa; effetto nel verso giusto (chi ha assenze segna meno) ma troppo piccolo |
| Squadre v2 (06/11/2026) | 2022/23–2025/26, gol | valore del giocatore dalla differenza reti | non passa |
| V5 dalla rosa (08/12/2026) | 2026/27 | somma dei giocatori al posto del modello | non passa |

Questo è quindi il **quinto** esame sulla stessa idea. È lecito solo perché cambia tutto ciò che conta:

- **dati nuovi**: i tiri in porta di ogni giocatore delle stagioni 2021/22–2025/26 esistono dalla mattina dell'08/12/2026
  (31.373 partite; la somma dei giocatori coincide con il totale di squadra in ogni stagione). Nessun esame li ha mai visti;
- **domanda diversa**: non «la formazione migliora tutte le partite?» (C1), ma «le assenze pesanti spostano i tiri in
  porta?», misurata dove le assenze ci sono;
- **molte più partite**: circa 6.000 per stagione contro le 1.000 di C1.

Se non passa nemmeno questo, la strada «formazione dentro i totali di squadra» **si chiude**: nessuna versione 2 sugli
stessi dati. Le assenze restano materia dell'analista, che ha già la sua prova.

## Dati

- 16 campionati, partite finite in `cecchino_v4_fixtures` con le righe dei giocatori (`cecchino_v4_player_minutes`:
  titolare sì/no, tiri in porta).
- **Solo tiri in porta**, lato squadra (casa e ospite). I tiri totali restano fuori: nelle partite vecchie il fornitore
  non assegna ai giocatori i tiri respinti. Angoli e cartellini restano fuori.
- Stagioni: **2021/22** solo per avviare il modello; **sviluppo** 2022/23, 2023/24 e 2024/25; **esame** 2025/26;
  **conferma** 2026/27 fino al giorno prima del lancio.
- Avvertenza: il 2025/26 è già stato guardato dagli esami della fase 2 e della V5.3 (per il modello, non per le
  formazioni). Per questo c'è la conferma sul 2026/27.

## Il riferimento

Il modello dal vivo di oggi per i tiri in porta (V5.3, `playable.team_breakdown`), calcolato per ogni partita solo con
quello che si sapeva prima di quel giorno, con la sua dispersione (36,4 per il lato squadra). Non si ritocca.

## L'indice delle assenze

Per ogni squadra e partita, **solo con le partite precedenti della stessa stagione** (mai la stagione prima: un
giocatore vale per quello che fa quest'anno):

1. **finestra**: le ultime 10 partite di campionato della squadra (servono almeno 6);
2. **titolare abituale**: chi è partito titolare in almeno il 60% delle partite della finestra;
3. **indice M** = tiri in porta fatti nella finestra dai titolari abituali che oggi **non** partono titolari, divisi per
   i tiri in porta della squadra nella finestra (servono almeno 10 tiri in porta di squadra).

M = 0 vuol dire formazione solita; M = 0,30 vuol dire che oggi non parte chi ha fatto il 30% dei tiri in porta recenti.

Quanto è frequente (contato il 08/12 sul solo 2024/25, **senza guardare i risultati**): su 10.445 squadre-partita,
M = 0 nell'11% dei casi, sotto 0,10 nel 25%, 0,10–0,20 nel 26%, 0,20–0,30 nel 20%, 0,30–0,40 nel 10%, oltre 0,40 nel 7%.
Un po' di rotazione c'è quasi sempre: per questo la soglia delle **assenze pesanti** è **M ≥ 0,30** (circa una
squadra-partita su sei).

Si usa la formazione **ufficiale** della partita. È il caso migliore possibile: al mattino l'utente ha solo la
formazione probabile.

## La correzione

Attesa corretta = attesa del modello × exp(−γ × (M − m0)), con il fattore limitato fra 0,75 e 1,15.

- **m0** = M medio sullo sviluppo: il modello contiene già la rotazione normale, quindi si corregge solo lo scarto dal
  solito (una squadra al completo sale un poco, una con assenze pesanti scende).
- **γ** scelto sullo sviluppo fra 0 / 0,15 / 0,30 / 0,45 / 0,60, con la log-loss più bassa sulle linee del lato squadra
  (le stesse linee della fase 2); a parità, il più piccolo. γ = 0 vuol dire nessuna correzione.

## Giudizio (una volta sola, sull'esame 2025/26)

Si valutano le squadre-partita con l'indice calcolabile e con l'attesa del modello. La differenza è sempre
log-loss del modello − log-loss corretta (positiva = la correzione sbaglia meno), con forbice al 95% (media ± 1,96
errori standard): più severa del solito 90% perché ci sono due modi di passare.

**Passa per tutte le partite** se, tutte vere:

1. γ scelto > 0;
2. su tutte le squadre-partita dell'esame la differenza media ha il limite inferiore sopra zero;
3. conferma 2026/27: la stessa differenza media non è negativa.

**Passa solo per le assenze pesanti** se la prima non riesce e, tutte vere:

1. γ scelto > 0;
2. sulle squadre-partita dell'esame con M ≥ 0,30 la differenza media ha il limite inferiore sopra zero, e sono almeno 500;
3. su quelle stesse, lo scarto medio fra tiri in porta reali e attesi è più vicino a zero con la correzione che senza;
4. conferma 2026/27 sulle squadre-partita con M ≥ 0,30: la differenza media non è negativa.

Altrimenti **non passa**. Se le squadre-partita con M ≥ 0,30 sono meno di 500, quella parte è **non giudicabile**, non
bocciata.

Solo misura, non criterio: rapporto reale / atteso per fasce di M (sviluppo ed esame), γ per stagione, effetto sul totale
della partita, e quanto spesso una linea oggi fra 55% e 78% cambierebbe fascia con la correzione.

## Cosa succede dopo

- **Passa** (in uno dei due modi): dal vivo **non cambia niente da solo**. Si propone all'utente una correzione calcolata
  sulla formazione probabile del mattino, sigillata come osservata con una sua prova in avanti, perché l'esame usa la
  formazione ufficiale e al mattino si sa meno. All'analista si dà il numero misurato («con assenze pesanti la squadra
  fa X tiri in porta in meno del previsto»).
- **Non passa**: la strada si chiude come scritto sopra. Scheda, colpi scelti e analista restano come sono.

## Cosa non entra

- Le assenze dell'avversaria (difensori o portiere fuori → più tiri in porta concessi): sarebbe un secondo esame.
- L'elenco degli infortunati delle stagioni passate: non è verificato che contenga solo ciò che si sapeva prima della partita.
- Nessun obbligo di numero: l'esame non chiede quante giocate escono, misura solo se la stima migliora.

## Registro delle modifiche

- 08/12/2026 — prima stesura. Prima di scriverla si è contata la sola frequenza dell'indice M nel 2024/25 (nessun
  risultato guardato) per fissare la soglia delle assenze pesanti.
