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
- «riga della tabella dei formati ancora da controllare»: attivo dal 19/12, dopo il controllo del CF della tabella
  (GET `/api/analyst-journal/formats`). Vale per le 9 righe ancora da controllare.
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

## Tabella dei formati · controllo del CF del 18/12 (risposte della sera)

- 88 righe: 79 verificate e 9 da controllare. Le 9 sono Spagna 1ª RFEF gruppi 1 e 2, Austria 2. Liga, Grecia SL2,
  Turchia 2. Lig, Slovacchia 2. liga, Bulgaria, Brasile B e Bolivia (`DA_CONTROLLARE` in `formats.py`).
- **Belgio:** 18 squadre, 34 giornate (dal 7/8/2026 al 23/5/2027), niente play-off, tagli o punti dimezzati;
  1ª titolo, 17ª-18ª retrocesse.
- **Ligue 3:** play-off 3ª-6ª (poi spareggio con la 16ª di Ligue 2), retrocessione 16ª-18ª.
- **Serbia:** 14 squadre, 26 giornate, poi gruppi prime 6 e 7ª-14ª (giornate dal calendario); 4 retrocessioni (11ª-14ª).
- **Uruguay:** 16 squadre. Le giornate restano dal calendario, perché la stessa riga vale per Intermedio (7) e Clausura (15).
- **Argentina LPF:** 30 squadre, 16 giornate per torneo. **Primera Nacional:** 36 squadre, 34 giornate.
  Le zone non si calcolano.
- **MLS:** stagione sprint 2027, 30 squadre e 14 giornate; play-off delle prime 8 di ogni conference. Il 2027/28 sarà una
  riga nuova.
- **Colombia:** verificata, con la nota sulla parità nei quadrangolari (2026-II non confermato).
- **Ecuador:** verificata, nota tolta (punti interi nella seconda fase).

## Tabella dei formati · le 9 righe rimaste (CF, 19/12)

- Chiuse 7 righe: Spagna 1ª RFEF gruppi 1 e 2, Austria 2. Liga (retrocessione 14ª-16ª), Grecia SL2 (fase unica, zone
  non pubblicate), Slovacchia 2. liga (1ª promossa, 2ª allo spareggio, 15ª-16ª retrocesse), Bolivia (coppe 2ª-6ª,
  15ª spareggio, 16ª retrocessa) e Brasile B (promozione 1ª-2ª, play-off 3ª-6ª, retrocessione 17ª-20ª).
- Restano da controllare 2 righe:
  - **Turchia 2. Lig:** giornate dal calendario (Rosso 17 squadre e 32 giornate, Bianco 18 e 34), promozione 1ª,
    play-off 2ª-5ª in ogni girone; la retrocessione non è chiara.
  - **Bulgaria:** 14 squadre; la seconda fase non è chiara.
- Nuovo campo `ricontrollo`: Bolivia a inizio 2027, Brasile B a marzo 2027, MLS a luglio 2027 con la riga 2027/28.

## Squadre riserva nelle zone (CF, 19/12)

- Le squadre riserva non entrano mai nelle zone di promozione né di play-off promozione. Quei posti scorrono alla prima
  squadra non riserva. Nelle zone di retrocessione le riserve restano. Si calcola sulla classifica alla data.
- Nella scheda di una riserva la motivazione comincia con «squadra riserva: non può salire». Per lei contano solo le
  zone di retrocessione.
- Le riserve si riconoscono dal nome: « B», « II», « III», «(Am)» e così via (05/12), più i nomi propri Bilbao
  Athletic, Real Madrid Castilla, Deportivo Fabril, FC Liefering e Young Violets. Il fornitore oggi scrive solo
  «FC Liefering» senza suffisso. Da qui le gare del Liefering escono dal Diario come quelle delle altre riserve
  (regola L del 05/12).
- I gironi della stagione regolare che il fornitore chiama «Group 1» (1ª RFEF) o «Red Group» e «White Group»
  (Turchia 2. Lig) non sono più presi per gruppi di una seconda fase. Classifica, zone e gare che restano sono quelle
  della stagione regolare.

## Tabella dei formati chiusa (CF, 19/12 notte)

- Tutte le 88 righe sono verificate: il riquadro giallo «riga ancora da controllare» oggi non scatta per nessun
  campionato. Scatterebbe di nuovo per una riga nuova messa tra quelle da controllare.
- **Turchia 2. Lig:** retrocessione 16ª-18ª. Nel girone Rosso, con 17 squadre (Altınordu ritirato), vale 16ª-17ª;
  nel Bianco 16ª-18ª. Fonte: annuncio TFF del 13/7/2026.
- **Bulgaria:** 14 squadre, 11ª allo spareggio con la 2ª della Seconda lega, 12ª-14ª retrocesse, giornate dal calendario.
  La seconda fase 2026/27 non è confermata: va ricontrollata a febbraio 2027, prima della ripresa, perché le ultime 8
  giornate della stagione regolare cominciano subito dopo la pausa.

## Ricalcolo dell'archivio alle 7 (19/12)

- Lo storico della scheda e la Tabella B si ricalcolano ogni mattina dalle 7 (ora italiana), non più dalle 4.
- Prima l'archivio restava sempre indietro di un giorno, perché le gare del giorno prima diventano «finite» solo col
  ricontrollo delle 6. Per questo il 19/12 mancavano il 18/12 e il CLV.
