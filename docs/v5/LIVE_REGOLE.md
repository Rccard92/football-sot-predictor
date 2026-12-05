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
