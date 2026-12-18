# Ritocchi del Diario del 17/12/2026 · riferimento unico

Fonti: «Prompt Ritocchi Diario 17 dic v2» di Giovanni (CF), con le sue risposte del 18/12 alle correzioni e alle
domande. Il v2 contiene già quelle risposte.

## 0 · Cose da non perdere

- Resta tutto quello che c'è, comprese le modifiche del 16/12. La pagina Progressioni non si tocca.
- Nessun dato salvato si cancella o si ricalcola. Lo storico salvato in una giocata resta quello del giorno del salvataggio.
- Lo scarto resta in tabella. Nessuna regola blocca una giocata. La Tabella B non si mescola mai con le giocate.

## 1 · Scarto e storico (scheda, «Segni · decidi qui»)

- **Scarto** = quota Bet365 ÷ quota Cecchino − 1. Prima si chiamava «valore». È in grigio neutro, mai verde.
  Spiegazione al passaggio del mouse: «Quanto la quota Bet365 supera quella del Cecchino (quota Bet365 ÷ quota
  Cecchino − 1). Non è un vantaggio provato: guarda la colonna storico.»
- **Storico** (colonna subito dopo): la resa a puntata fissa dello stesso segno, con lo scarto nella stessa fascia.
  - Si calcola su tutta la tabella del Diario: tutte le gare finite e tutti i segni, alla quota del mattino, con
    l'esito finale. Contano solo i campionati ammessi; le squadre riserva no. Una gara spostata conta una volta.
  - Fasce: sotto 0%, 0-5%, 5-10%, 10-15%, 15% e oltre. Un estremo va nella fascia sopra.
  - Esempio di scrittura: «−7% su 812». Sotto 100 gare scrive «pochi dati (n)». Senza quota Cecchino scrive «n.d.».
  - Colore grigio. È verde solo se tutto l'intervallo al 95% sta sopra zero: media ± 1,96 × dev. st. / √n.
  - Si ricalcola ogni notte alle 4 (ora italiana) nella tabella `analyst_sign_daily`, una riga per giorno, segno e fascia.
    L'archivio è derivato: si aggiorna sul posto e non si cancella mai.
  - Al «Salva giocata» lo storico mostrato si salva nella giocata (`storico_json`) e non si ricalcola più.

## 2 · Report «Per mercato e fascia di quota»

Il Report è cumulativo: vale il periodo scelto, «Tutto» se non se ne sceglie uno.

**Righe**
- Gruppi: 1 e 2 secchi, X, doppie chance, Under, Over, primo tempo.
- Fasce di quota: sotto 1,45 · 1,45-1,59 · 1,60-1,99 · 2,00 e oltre.

**Colonne**
- giocate, vinte, vinte attese (dalla chiusura senza margine), resa a puntata fissa, CLV medio, IC 95% «da … a …»;
- «campione piccolo» sotto 50.

**Le due tabelle**
- **Tabella A**: le giocate chiuse degli analisti, alla quota presa. Il filtro per analista vale; nulle e aperte sono
  escluse. La somma delle giocate è uguale alle giocate chiuse del termometro.
- **Tabella B**: tutti i segni di tutte le gare del Diario, alla quota del mattino. Non è mai mescolata con la A.
  - La chiusura (Bet365, circa 60' prima del via, lettura `close`) si legge per tutte le gare del Diario dal 18/12/2026,
    quindi CLV e attese della Tabella B partono da quel giorno e la tabella scrive «CLV dal …».
  - Costo: circa 75 chiamate in più al giorno, 160 il sabato, su un piano da 7.500. Il picco recente è circa 3.400.
    Nessun costo nuovo.
- Sotto la Tabella B: «Se una riga perde anche nella Tabella B, il problema è il segno, non l'analista.»

## 3 · Dati da verificare

- Riquadro giallo in alto nella scheda e nel modulo di salvataggio. Motivi:
  - «campionato senza riga nella tabella dei formati»;
  - «seconda lettura delle quote mancante»;
  - «penalità in classifica: controlla».
- «Riga ancora da controllare» entrerà solo quando il CF avrà controllato la tabella dei formati, esposta in
  GET `/api/analyst-journal/formats`.
- Al «Salva giocata» compare una conferma: «Ho controllato i dati». È un solo clic e non blocca mai. Vale anche in live.
- La giocata salva `data_check_json` = {flag, reasons, confirmed}. Nella risposta della Tabella il riquadro si chiama
  `data_verify`, perché `data_check` era già il controllo dei dati delle squadre.
- «Quanto vale ogni regola» ha la riga «con dati da verificare». Conta le giocate salvate dal 18/12, perché quelle di
  prima non hanno il dato.

## 4 · Nomi del Report

- «A 1 unità» diventa «Resa a puntata fissa», con le unità sotto.
- «ROI in euro» diventa «Resa sulle puntate vere».
- Riga fissa sotto il termometro: «Il vantaggio si giudica con le vinte contro le attese e con il CLV, non con la
  percentuale di vinte.»

## API in lettura

- `/table`: per ogni segno ci sono `scarto`, `scarto_band` e `storico` (n, roi, ci_low, ci_high, few, green).
  `value` resta per compatibilità.
- `/entries`: `storico` (quello salvato) e `data_check`.
- `/reports`: `market_bands.a` e `market_bands.b`; nella sezione delle regole, `rule_value.data_row`.
