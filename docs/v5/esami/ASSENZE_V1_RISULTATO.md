# Assenze dei titolari e tiri in porta (v1) — risultato (08/12/2026)

Eseguito **una volta sola** il 08/12/2026 sul server (`v5_assenze_exam_20261208`, 15,6 secondi), con le regole di
`ASSENZE_V1_PREREGISTRAZIONE.md` e le tre modifiche del suo registro, tutte scritte prima. Numeri completi in
`ASSENZE_V1_RISULTATO.json`.

## Esito: non passa

Sapere chi parte titolare, nella propria squadra e nella difesa avversaria, **non migliora in modo dimostrabile** la
stima dei tiri in porta del modello di oggi. Né su tutte le partite, né sulle sole assenze pesanti.

| Regola | Esito |
|---|---|
| Un peso scelto maggiore di zero | sì: attacco 0,15 (il più piccolo della griglia); difesa 0 |
| Tutte le partite dell'esame: forbice sopra zero | **no**: +0,000125 (−0,000376 / +0,000625) |
| Assenze pesanti dell'esame: forbice sopra zero | **no**: −0,000186 (−0,001668 / +0,001297), 2.594 squadre-partita |
| Assenze pesanti: lo scarto si avvicina a zero (attacco) | **no**: da +0,07 a +0,20 tiri in porta, peggiora |
| Conferma 2026/27 non negativa | sì, ma vicina a zero: +0,000046 su tutte, +0,000332 sulle pesanti |

## Dati usati

| Stagione | Ruolo | Partite finite | Valutate | Squadre-partita |
|---|---|---|---|---|
| 2022/23 | sviluppo | 6.346 | 5.259 | 10.518 |
| 2023/24 | sviluppo | 6.299 | 5.218 | 10.436 |
| 2024/25 | sviluppo | 6.188 | 5.145 | 10.290 |
| 2025/26 | esame | 6.145 | 5.080 | 10.160 |
| 2026/27 | conferma | 2.380 | 1.104 | 2.208 |

Le partite non valutate sono quasi tutte le prime sei di ogni squadra (indice non calcolabile). Assenze pesanti: 26%
delle squadre-partita. Valori medi sullo sviluppo: M 0,17 e D 0,24.

## Scelta dei pesi sullo sviluppo

| Attacco (γ) | Difesa (δ) | Log-loss sullo sviluppo |
|---|---|---|
| 0 | 0 | 0,620645 (il modello così com'è) |
| **0,15** | **0** | **0,620344** (scelta) |
| 0,30 | 0 | 0,620867 |
| 0 | 0,15 | 0,620917 |
| 0,15 | 0,15 | 0,620603 |

Ogni peso più alto peggiora. Stagione per stagione: 2022/23 e 2023/24 scelgono 0,15 e 0; il 2024/25 sceglie 0,15 e 0,15.

## Quanto sposta davvero (solo misura)

Rapporto fra tiri in porta reali e attesi dal modello, per fasce dell'indice.

**Assenze proprie in attacco (M)**

| Fascia | Sviluppo | Esame 2025/26 |
|---|---|---|
| 0 | 1,000 | 1,025 |
| sotto 0,10 | 1,005 | 1,016 |
| 0,10–0,20 | 1,010 | 1,017 |
| 0,20–0,30 | 0,990 | 0,989 |
| 0,30–0,40 | 0,969 | **1,048** |
| da 0,40 | 0,937 | 0,964 |

Sullo sviluppo chi ha assenze pesanti fa il 3–6% in meno del previsto. Nell'esame la fascia 0,30–0,40 fa il 5% in
**più**: l'effetto non si ripete.

**Assenze nella difesa avversaria (D)**

| Fascia | Sviluppo | Esame 2025/26 |
|---|---|---|
| 0 | 0,987 | 1,006 |
| sotto 0,25 | 0,980 | 0,997 |
| 0,25–0,50 | 1,003 | 1,015 |
| 0,50–0,67 | 1,016 | 1,046 |
| da 0,67 | 1,039 | 1,041 |

Qui il verso è quello atteso in tutti e due i periodi: contro una difesa a cui manca almeno metà dei titolari la
squadra fa circa il 2–4% di tiri in porta in più, cioè 0,1–0,2 tiri in porta a partita. È piccolo: il peso più basso
della griglia (0,15) correggeva già troppo, e per questo sullo sviluppo è stato scelto 0. La griglia era fissata prima e
non si riprova con pesi più fini sugli stessi dati.

**Effetto sulle giocate**: con la correzione scelta, il 14% delle linee oggi fra 55% e 78% cambierebbe fascia, con uno
spostamento medio di 1,1 punti di probabilità (1,8 punti nelle assenze pesanti). Sarebbero cambi di giocata senza una
stima migliore dietro.

## Cosa dice

- Il modello di oggi misura la forza recente della squadra partita per partita: la rotazione e le assenze durature ci
  sono già dentro. Sapere gli undici aggiunge poco, e quel poco non regge da una stagione all'altra.
- È il quinto esame sulla stessa idea e il quinto che non passa (C1, Squadre v1, Squadre v2, V5 dalla rosa, questo), con
  la formazione **ufficiale**, cioè nel caso migliore. Con la formazione probabile del mattino può solo andare peggio.
- L'unico segnale coerente è la difesa avversaria decimata: esiste, va nel verso giusto, vale 0,1–0,2 tiri in porta.

## Cosa succede, come da regole

- La strada «formazione dentro i totali di squadra» **si chiude**: nessuna versione 2 sugli stessi dati.
- Il doppio controllo **calcolato** (confermata / non confermata / nuova giocata in base alla formazione) non si
  costruisce: cambierebbe le giocate senza migliorarle.
- Resta possibile, da decidere con l'utente, un **avviso** alla formazione probabile e a quella ufficiale («non partono
  due titolari abituali che facevano il 35% dei tiri in porta», «all'avversaria manca metà della difesa»), che non
  cambia la giocata e si misura in avanti. Resta il controllo dell'analista, che ha la sua prova.
- Scheda, colpi scelti e analista restano come sono.

## Difetto dei dati trovato durante l'esame

Nel 2026/27, 381 partite su 2.380 hanno una squadra con un numero di titolari diverso da undici (da 9 a 15) nelle righe
dei giocatori; 186 sono di ottobre. Nelle stagioni passate sono da 1 a 3 per stagione. Quelle partite sono rimaste fuori
dalla conferma (e dall'esame dalla rosa dell'08/12). Non cambia l'esito: l'esame non passa già sul 2025/26. Va capito e
corretto, perché il segno «titolare» serve anche ai canoni dell'analista.
