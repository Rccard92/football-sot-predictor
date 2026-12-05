# Esame M1 — motore giocatori v1: risultato (05/12/2026)

Eseguito una volta dopo la preregistrazione (`M1_MOTORE_GIOCATORI_PREREGISTRAZIONE.md`), in 20 secondi.
Titolari non portieri: 9.919 nella prima metà, 6.296 nella seconda.

## Scelte sulla prima metà

Per **tutti e cinque i mercati** vince la variante **SL con beta = 0,5**: quota del giocatore sui tiri della squadra ×
tiri attesi della squadra (V5) × minuti attesi, con **metà** della parte di chi manca ridistribuita sugli altri.
Distribuzione: Poisson per 1+ tiro, binomiale negativa per gli altri (r = 8 per 2+ tiri, 2 per 3+ tiri e 2+ in porta,
4 per 1+ in porta).

## Seconda metà (09/11–04/12/2026)

| Mercato | Taratura (errore medio) | Linee ≥ 50%: vinte / stimate | Meglio di C2 (A) | Esito |
|---|---|---|---|---|
| Almeno 1 tiro | 2,9 punti | **73,7% / 71,6%** (3.715) | sì, IC 95% +0,030 … +0,104 | **passa** |
| Almeno 2 tiri | 4,4 punti | 67,9% / 61,5% (921) | sì, +0,023 … +0,114 | non passa: **troppo prudente** |
| Almeno 3 tiri | 2,4 punti | 69,8% / 55,1% (**43**) | sì, +0,052 … +0,167 | non passa: poche linee ≥ 50% |
| Almeno 1 tiro in porta | 2,5 punti | **58,2% / 59,6%** (935) | sì, +0,012 … +0,079 | **passa** |
| Almeno 2 tiri in porta | 0,7 punti | 58,3% / 53,7% (12) | no (IC tocca lo zero) | non passa: poche linee ≥ 50% |

Dove non passa, il modello **sottostima** i giocatori che tirano tanto: 2+ tiri, fascia 40–50% stimata 44,9%, vinta
53,9%; 3+ tiri, fascia 30–40% stimata 34,6%, vinta 48,9%. Sbaglia dal lato prudente, ma la regola chiede la taratura.

## Le assenze pesanti tolgono tiri alla squadra

Beta scelto = 0,5: quando mancano titolari che tirano molto, gli altri ne recuperano solo metà. Sulla seconda metà,
tiri della squadra veri rispetto a quelli attesi dalla V5 (che non guarda la formazione):

| | Partite di squadra | Tiri: veri / attesi | Tiri in porta: veri / attesi |
|---|---|---|---|
| Assenze pesanti (formazione sotto il 90% del solito) | 62 tiri · 101 in porta | **94,9%** | **89,5%** |
| Formazione solita | 748 · 709 | 99,3% | 100,2% |

Con le assenze pesanti la squadra tira circa il 5% in meno e fa circa il 10% in meno di tiri in porta di quanto la V5
si aspetta. Campione piccolo, ma va nella direzione dell'ipotesi: si misura sul serio nel punto 3 (totali di squadra
dai giocatori), con un esame suo.

## Dal vivo (come preregistrato)

- **Almeno 1 tiro**: M1 sostituisce C2 nella scheda partita (passa ed è migliore). La verifica in avanti di C2 (R6) si
  chiude con le linee sigillate fino al 05/12 sera e si riporta a parte.
- **Almeno 1 tiro in porta**: nuovo blocco nella scheda.
- Entrambi con formazione ufficiale, probabilità ≥ 60%, al massimo 8 tiri e 4 tiri in porta per partita, quota minima
  1,05 / probabilità e **quota Bet365** di confronto quando c'è (oggi solo per i tiri: i tiri in porta per giocatore di
  Bet365 non arrivano in forma leggibile). Sigillati in osservazione con la quota Bet365 quando c'è.
- **2+ e 3+ tiri**: non si mostrano. Sono il mercato dove Bet365 paga: una correzione della taratura (M1b) va
  preregistrata e giudicata **solo su partite future**, perché questo risultato è già stato visto.
