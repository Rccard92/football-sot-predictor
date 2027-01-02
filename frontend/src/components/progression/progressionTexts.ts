/** Testi fissi delle Progressioni, dal PDF di Giovanni del 05/12/2026 e dal prompt rivisto lo stesso giorno
 *  (schermate «vista amministratori» e «vista analista»). Stanno tutti qui, così il controllo è facile.
 *  Dal 06/12/2026 (correzioni di Giovanni, punto 6) le cifre del rischio sono quelle della simulazione del CF
 *  (4.000 percorsi, 200 giocate, cassa 1.000 €, stop mensile -20%), scritte qui sotto: la simulazione d'esempio della
 *  pagina e il riquadro «Cosa può succedere in 4 mesi» sono tolti (risposta 4 del CF). */

export type RiskNumbers = { dd: string; dd1: string; stop: string; gainVsPrev: string }

/** «2.00» -> «2,00», «Under PT 1.5» -> «Under PT 1,5» (le ore «18:30» non cambiano) */
export const comma = (text: string | number | null | undefined): string => String(text ?? '').replace(/(\d)\.(\d)/g, '$1,$2')

/** riga della tabella dei rischi: cassa tipica dopo 200 giocate, calo tipico, calo 1 volta su 20, stop toccato (in %) */
export type RiskRow = { pct: number; bank: number; dd: number; dd95: number; stop: number }

/** con il vantaggio delle giocate (simulazione del CF del 06/12/2026) */
export const RISK_WITH_EDGE: RiskRow[] = [
  { pct: 1, bank: 1093, dd: 8, dd95: 16, stop: 0 },
  { pct: 2, bank: 1172, dd: 16, dd95: 30, stop: 6 },
  { pct: 3, bank: 1229, dd: 24, dd95: 41, stop: 31 },
  { pct: 4, bank: 1259, dd: 30, dd95: 50, stop: 57 },
  { pct: 5, bank: 1278, dd: 35, dd95: 56, stop: 72 },
]

/** se non c'è vantaggio: stesse giocate ma senza margine sopra il book */
export const RISK_NO_EDGE: RiskRow[] = [
  { pct: 1, bank: 899, dd: 15, dd95: 26, stop: 0 },
  { pct: 2, bank: 796, dd: 29, dd95: 45, stop: 27 },
  { pct: 3, bank: 714, dd: 39, dd95: 56, stop: 72 },
  { pct: 4, bank: 659, dd: 45, dd95: 62, stop: 90 },
  { pct: 5, bank: 613, dd: 50, dd95: 64, stop: 97 },
]

export const T = {
  // P1
  kicker: (monthYear: string) => `LA MIA CASSA · ${monthYear.toUpperCase()}`,
  title: (name: string) => `Progressione di ${name}`,
  // 07/12/2026 (prompt «stake secondo la quota», punto 6)
  method: 'Metodo: stake secondo la quota · ridotto nel calo · niente recuperi · stop del mese −20%',
  statusLabels: { attiva: 'Attiva', pausa: 'In pausa', stop: 'Stop del mese', chiusa: 'Chiusa' } as const,
  lastReport: (month: string) => `Report di ${month}`,
  bankNow: 'Cassa adesso',
  bankNowSub: (start: string) => `Inizio mese ${start} · lo stop si calcola da qui`,
  // 12/12/2026 (cassa in tempo reale): i tre numeri in alto
  available: 'Cassa disponibile',
  availableSub: (closed: string, open: string) => `Cassa chiusa ${closed} − in corso ${open}`,
  inPlay: 'In gioco',
  inPlaySub: (n: number) => (n === 0 ? 'Nessuna giocata in corso' : n === 1 ? '1 giocata in corso' : `${n} giocate in corso`),
  ifAllWon: 'Cassa se vincono tutte',
  ifAllWonSub: 'Solo per informazione: non cambia le puntate',
  refreshNow: 'Aggiorna ora',
  refreshing: 'Aggiorno…',
  lastCheck: (hour: string) => `Partite controllate alle ${hour}`,
  readAt: (hour: string) => `Cassa aggiornata alle ${hour}`,
  refreshRule: (minutes: number) => `Con partite in corso si controllano ogni ${minutes} minuti.`,
  worstStop: (available: string, stop: string) =>
    `Nuove giocate ferme: se quelle in corso andassero tutte perse resterebbero ${available}, troppo vicino allo stop del mese (${stop}). Si sbloccano da sole quando le giocate si chiudono.`,
  // doppie da 2 gare (12/12/2026; nome e regole del 30/12/2026)
  combo: 'DOPPIA',
  comboPick: 'Aggiungi a doppia',
  comboPicked: 'Scelta per la doppia',
  comboBarOne: 'Scegli un’altra gara per la doppia',
  comboBarTwo: 'Due gare scelte',
  comboCreate: 'Crea doppia',
  comboTitle: 'Crea doppia',
  comboSave: 'Salva doppia',
  close: 'Chiudi',
  comboQuota: 'Quota della doppia',
  comboQuotaHint: (product: string) => `Quota 1 × quota 2 = ${product}. Scrivi quella del book se è diversa.`,
  comboIn: (other: string, stake: string) => `In doppia con ${other} · ${stake}`,
  comboNote: 'Persa alla prima gara persa, vinta quando si chiude l’ultima. Una gara rinviata o annullata vale quota 1: resta la quota dell’altra.',
  comboRemove: 'Togli la doppia',
  comboPaying: (q: string) => `una gara nulla: paga ${q}`,
  nextStake: (pct: string) => `Prossima puntata (${pct}% del mese)`,
  nextStakeSub: (bank: string) => `Calcolata sulla cassa di stamattina: ${bank}`,
  // 07/12/2026: una sola cassa di riferimento; dal 30/12/2026 sotto 1,45 vale la puntata di 1,45
  nextStakeAt: (pct: string) => `Prossima puntata (${pct}%, fino a quota 1,45)`,
  nextStakeExamples: (items: { quota: string; stake: string }[]) => items.map((i) => `a ${comma(i.quota)}: ${i.stake}`).join(' · '),
  nextStakeRef: (bank: string, peak: string, calo: string) => `Sulla cassa disponibile ${bank} · massimo ${peak} · calo attuale ${calo}`,
  monthProfit: 'Utile del mese',
  monthProfitSub: (closed: number, open: number) => `${closed} giocate chiuse · ${open} in corso`,
  stopDistance: 'Distanza dallo stop (-20%)',
  stopDistanceSub: (stop: string) => `Lo stop scatta a ${stop}: la progressione va in pausa fino al 1° del mese`,
  // 30/12/2026 (punto 11): il cambio vale subito, dalla prossima giocata, e il 1° del mese si torna al 2%
  menuLabel: 'Vale dalla prossima giocata, fino a fine mese',
  preview: (pctNow: string, pctNew: string, admin: boolean) =>
    `Dalla prossima giocata si passa dal ${pctNow}% al ${pctNew}%${admin ? '' : ', dopo il sì dell’amministratore'}. Le puntate già messe non cambiano. Il 1° del mese si torna al 2%.`,
  chartTitle: (month: string) => `Andamento della cassa a ${month}`,
  chartLegend: 'Linea tratteggiata: stop -20%',
  addFromGiocate: 'Aggiungi dalle Giocate',
  // 07/12/2026 (punto 1): «Cassa del mattino» diventa «Cassa al salvataggio» (i valori già salvati non cambiano)
  tableCols: ['Data', 'Gara', 'Segno', 'Quota', 'Cassa al salvataggio', 'Puntata', 'Esito', 'Utile', 'Cassa dopo'],
  tableNote:
    'Lo stake si calcola al salvataggio sulla cassa disponibile (le giocate chiuse meno le puntate in corso) e poi resta fisso, anche quando la cassa cambia: lo cambia solo l’amministratore, con il motivo nel Registro. Una giocata in progressione si toglie solo prima del via, con il motivo scritto.',
  savedBank: 'Cassa al salvataggio',
  stakeNote: (reason: string) => `Stake cambiato dall’amministratore: ${reason}`,
  changeStake: 'Cambia stake',
  rulesTitle: 'Regole della progressione',
  rules: [
    'Stake = cassa disponibile (cassa chiusa meno le puntate in corso) × percentuale × coefficiente quota × coefficiente calo. Il coefficiente quota è la radice di 0,40 ÷ (quota − 1); sotto quota 1,45 vale quello di 1,45, quindi la puntata non cresce più. Dopo una perdita non si aumenta mai.',
    'Calo dal massimo (cassa più alta a fine giornata): sotto il 5% stake pieno; dal 5% al 10% × 0,75; dal 10% in giù × 0,50.',
    'Una sola giocata in progressione per partita. Nello stesso giorno (data della gara) gli stake non superano il 12% della cassa chiusa.',
    'Doppie: esattamente 2 gare, puntata sulla quota totale con la stessa formula. Con 2 doppie già aperte compare un avviso giallo, ma la terza si salva lo stesso. Una gara già giocata da singola può stare anche in una doppia: sono due giocate separate.',
    'Esposizione massima: le giocate aperte insieme non superano il 10% della cassa chiusa.',
    'Stop del mese a -20% dalla cassa di inizio mese: pausa fino al 1° del mese dopo. Se ci si arriverebbe perdendo tutte le giocate in corso, le nuove si fermano finché non si chiudono.',
    'Gara rinviata o annullata: vale quota 1 e la puntata torna in cassa; in una doppia resta la quota dell’altra gara.',
    'Il 1° di ogni mese la percentuale torna al 2%. Durante il mese la cambia l’amministratore e vale dalla prossima giocata. Sopra il 2% serve un CLV positivo su 100 giocate dell’analista.',
    'Il tetto di giocate al giorno è un avviso giallo: la giocata si salva lo stesso, senza motivo.',
    'Le eccezioni alle regole del Diario entrano con etichetta «eccezione» e si contano a parte.',
    'A fine mese l’amministratore sceglie: «Continua» lascia tutto in cassa, «Riporta a 1.000 €» ricarica o toglie la differenza. Se si toglie, prima si recuperano le ricariche dell’anno, poi si divide: 30% amministratori, 50% analista, 20% riserva per le ricariche.',
  ],
  // Appendice A — riquadro del rischio (nei testi del 4% e del 5% nome e CLV sono quelli dell'analista)
  // il riquadro sotto il menù; s = numeri della tabella dei rischi del CF per quella percentuale
  risk: (pct: number, name: string, clv: string, s: RiskNumbers | null): string =>
    ({
      1: 'Consigliato. È il metodo che abbiamo approvato il 6 novembre: cali piccoli, lo stop quasi mai toccato, si arriva vivi a fine anno anche se il vantaggio sparisse.',
      2: s
        ? `Prudente, ma il calo tipico passa dal ${s.dd1} al ${s.dd} e lo stop del mese scatta in ${s.stop} casi su 100.`
        : 'Prudente, ma il calo tipico raddoppia e lo stop del mese scatta più spesso.',
      3: s
        ? `Rischio alto: il guadagno in più è piccolo (${s.gainVsPrev} sul 2%) e lo stop arriva in ${s.stop} casi su 100.`
        : 'Rischio alto: il guadagno in più è piccolo e lo stop arriva spesso.',
      4: `Rischio molto alto: ${s ? `la cassa cala del ${s.dd} in un caso tipico e lo stop arriva in ${s.stop} casi su 100` : 'cali grandi e stop frequenti'}. Il vantaggio di ${name} non è ancora provato (${clv}).`,
      5: 'Sconsigliato: più si punta, più le perdite pesano.',
    })[pct] ?? '',
  riskSource: 'Cifre dalla tabella dei rischi qui accanto.',
  locked: (pct: number) => `${pct}% · bloccato`,
  // P2
  giocateSubtitle: 'Ogni giocata comprata finisce qui. Sei tu a decidere quali vanno nella tua progressione.',
  exposureTitle: 'Esposizione in progressione oggi',
  exposureOf: (max: string) => `su ${max} massimo`,
  // 06/12/2026 (correzioni, punto 7): decimali sempre con la virgola («2,00%», «Under PT 1,5»)
  exposureSub: (bank: string, pct: string, stake: string) => `Cassa disponibile ${bank} · puntata ${comma(pct)}% fino a quota 1,45 = ${stake}`,
  started: 'Iniziata: non si aggiunge più',
  put: 'Metti in progressione',
  inProg: (stake: string) => `In progressione · ${stake}`,
  remove: 'Togli',
  howTitle: 'Come funziona',
  how: 'Premi «Metti in progressione» su una giocata: il Diario calcola la puntata con la tua percentuale, controlla le regole e ti chiede conferma. Da quel momento la giocata è bloccata: si toglie solo prima del via, scrivendo il motivo. Per una doppia premi «Aggiungi a doppia» su due gare diverse e poi «Crea doppia».',
  // P2b
  confirmTitle: 'Mettere in progressione?',
  confirmLine: (sign: string, quota: string, hour: string) => `${comma(sign)} a ${comma(quota)} · via alle ${hour}`,
  stakeLabel: (pct: string) => `Puntata (${comma(pct)}%)`,
  winLabel: 'Vincita possibile',
  exposureAfter: 'Esposizione dopo',
  confirm: 'Conferma',
  cancel: 'Annulla',
  confirmNote: 'Se una regola non è rispettata il pulsante si blocca e spiega perché. Un’eccezione entra solo con il motivo scritto e resta etichettata.',
  // P2d
  removeTitle: 'Togliere dalla progressione?',
  removeReason: 'Motivo (obbligatorio, resta nello storico)',
  removePlaceholder: 'Es. formazione cambiata, titolare out',
  removeButton: 'Togli dalla progressione',
  removeNote: 'La giocata resta nelle tue Giocate: esce solo dalla cassa della progressione.',
  // P3
  monthStart: 'Cassa a inizio mese',
  monthEnd: 'Cassa a fine mese',
  monthResult: 'Risultato del mese',
  distributable: 'Utile da dividere',
  splitPhrase: (rest: string) => `La cassa è riportata a 1.000 €. Si divide la parte sopra: ${rest}.`,
  splitAfterRecover: (recovered: string, rest: string) => `La cassa è riportata a 1.000 €. Prima ${recovered} recuperano le ricariche dell’anno, poi si divide il resto: ${rest}.`,
  lossPhrase: (loss: string) => `Il mese chiude a −${loss}. Non si divide nulla: né amministratori né analista prendono una parte.`,
  noSplitPhrase: (gain: string) => `Il mese chiude a +${gain}. Non si divide nulla finché l’amministratore non sceglie «Riporta a 1.000 €».`,
  adminShare: 'Amministratori',
  adminSub: 'Esce dalla cassa',
  reinvest: 'Riserva',
  reinvestSub: 'Messa da parte per le ricariche',
  analystShare: 'Analista',
  analystSub: 'Compenso, fuori dalla cassa di gioco',
  restart: 'Cassa che riparte',
  restartOpen: 'Valore di adesso: a fine mese l’amministratore sceglie se continuare o riportare a 1.000 €.',
  restartDeposit: (x: string) => `Ricarica di ${x} per tornare a 1.000 €.`,
  restartBack: 'La parte sopra 1.000 € è uscita dalla cassa.',
  restartContinue: 'La cassa continua com’è: resta tutto dentro.',
  whyTitle: 'Perché si divide l’utile e non la cassa',
  // testo corretto dal prompt del 05/12/2026, punto 4 (sostituisce «uscissimo con 805,62 €»)
  why: [
    'Se ogni mese si togliesse il 30% e il 50% dalla cassa intera, cioè l’80%, a fine novembre resterebbero 201,40 € su 1.007,02 €.',
    'Dopo tre mesi con questo meccanismo resterebbero circa 8 €.',
    'Per questo si divide solo la parte sopra 1.000 €, e solo quando l’amministratore sceglie «Riporta a 1.000 €»: i soldi di partenza non si toccano mai, e prima si recuperano le ricariche dell’anno.',
  ],
  reportKicker: (name: string) => `REPORT MENSILE · ${name.toUpperCase()}`,
  reportTitle: 'Chiusura del mese',
  reportSub: (a: string, r: string, n: string) => `Il 1° di ogni mese il Diario chiude il mese precedente. Se l’amministratore riporta la cassa a 1.000 €, l’utile si divide: ${a}% amministratori, ${n}% analista, ${r}% riserva per le ricariche.`,
  real: (month: string) => `${month} (reale)`,
  open: (month: string) => `${month} (in corso)`,
  exampleLoss: 'Esempio: riporta dopo una perdita',
  exampleAfterLoss: 'Esempio: riporta dopo un utile',
  exampleNote: 'Esempio con cifre inventate: mostra come funziona la chiusura, non è un mese della progressione.',
  split: 'Ripartizione',
  historyTitle: 'Storico dei mesi',
  historyNote: (month: string, plays: number, name: string, pct: string, rebuilt: boolean) =>
    `${month} ${rebuilt ? 'ricalcolato' : 'calcolato'} sulle ${plays} giocate chiuse di ${name} all’${pct}% della cassa del mattino.`,
  whatIf: (pct: number, end: string) => `Con le stesse giocate al ${pct}% il mese finiva a ${end}.`,
  // tabella dei rischi (correzioni del 06/12/2026, punto 6): cifre del CF, niente «esempio»
  riskTitle: 'Rischio per percentuale — simulazione su 200 giocate, cassa 1.000 €, stop -20% al mese',
  riskEdge: 'Con il vantaggio delle giocate',
  riskNoEdge: 'Se non c’è vantaggio (stesse giocate ma senza margine sopra il book)',
  riskCols: ['Percentuale', 'Cassa tipica dopo 200', 'Calo tipico', 'Calo 1 volta su 20', 'Stop toccato'],
  riskFoot: (pct: number) => `Simulazione del CF su 4.000 percorsi. In grassetto la percentuale in uso (${pct}%).`,
  // 07/12/2026 (punto 6): riga sotto la tabella dei rischi, testo del prompt
  riskQuotaNote:
    'Stake secondo la quota con riduzione nel calo, simulazione del CF sulle giocate vere (rendimento di oggi −6%): cassa tipica dopo 200 giocate 840 € contro 765 € a stake fisso, caso peggiore 1 su 20 716 € contro 568 €.',
  downloadExcel: 'Scarica Excel',
  downloadPdf: 'Scarica PDF',
  approveClose: 'Approva chiusura (amministratore)',
  historyCols: ['Mese', '%', 'Giocate', 'Vinte', 'Inizio', 'Fine', 'Calo max', 'Amministratori', 'Riserva', 'Analista', 'Stato'],
  // P4
  adminKicker: (month: string) => `VISTA AMMINISTRATORI · ${month.toUpperCase()}`,
  adminTitle: 'Tutte le casse degli analisti',
  adminPageSub: 'Ogni analista vede solo la sua pagina. Gli amministratori vedono tutte le casse, approvano le chiusure e i cambi di percentuale.',
  analystsTitle: 'Analisti',
  notActive: 'Non attivata',
  openBtn: 'Apri',
  inGiocate: (n: number, w: number) => `${n} (${w}) nelle Giocate`,
  // 07/12/2026 (punto 6): tolto «(sotto 100 giocate resta l'1%)», sbagliato: il 2% è permesso (decisione del 6/12)
  adminRulesList: (r: { initial: string; cap: string; minPlays: number; exp: string; day: string; stop: string; a: string; re: string; an: string }) => [
    `Cassa iniziale di ogni analista (esempio: ${r.initial}).`,
    `Percentuale massima permessa: ${r.cap}% finché il CLV non è positivo su almeno ${r.minPlays} giocate.`,
    'Stake secondo la quota (sotto 1,45 come a 1,45) e ridotto nel calo: × 0,75 dal 5%, × 0,50 dal 10%. Calcolato al salvataggio e bloccato: lo cambia solo l’amministratore, con il motivo.',
    `Tetto di esposizione: ${r.exp}% della cassa nelle giocate aperte insieme.`,
    `Tetto del giorno: ${r.day}% della cassa chiusa. Una sola giocata in progressione per partita.`,
    `Stop del mese: −${r.stop}%. Pausa automatica, riapre il 1° del mese.`,
    `Con «Riporta a 1.000 €», dopo il recupero delle ricariche: ${r.a}% amministratori, ${r.an}% analista, ${r.re}% riserva.`,
    'Ricariche: al massimo 600 € l’anno per analista, dal 1° gennaio 2027.',
    'Il 1° del mese la percentuale torna al 2% per tutti.',
  ],
  editRules: 'Modifica le regole',
  pendingCloses: (n: number) => `${n} ${n === 1 ? 'chiusura' : 'chiusure'} da approvare`,
  totalBank: 'Cassa totale in gioco',
  // 20/12/2026 (cassa unica): una cassa per analista, con dentro le Segni X e X PT
  totalBankSub: (n: number) => `${n} ${n === 1 ? 'analista' : 'analisti'} · casse uniche`,
  adminQuota: 'Quota amministratori maturata',
  analystComp: 'Compensi agli analisti',
  openExposure: 'Esposizione aperta adesso',
  openExposureSub: (pct: string, cap: string) => `normali + Segni · ${pct}% della cassa · tetto ${cap}%`,
  // 08/12/2026 (risposta 3 di Giovanni): «Calo max» resta com'è, si aggiunge «Calo attuale»
  analystCols: ['Analista', 'Stato', '%', 'Cassa', 'Mese', 'Calo max', 'Calo attuale', 'Giocate (vinte)', 'CLV', 'Azioni'],
  pause: 'Metti in pausa',
  resume: 'Riattiva',
  activateWith: (bank: string) => `Attiva con ${bank}`,
  closeProg: 'Chiudi progressione',
  clvNote: 'Il CLV negativo dice che il vantaggio non è ancora provato: finché resta sotto zero la percentuale non sale oltre il 2%.',
  adminRules: 'Regole che decide l’amministratore',
  logTitle: 'Registro delle modifiche',
} as const
