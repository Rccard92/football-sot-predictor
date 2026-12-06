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
  method: 'Metodo: percentuale fissa della cassa del mattino · niente recuperi dopo una perdita · stop del mese a -20%',
  statusLabels: { attiva: 'Attiva · sulla carta', pausa: 'In pausa', stop: 'Stop del mese', chiusa: 'Chiusa' } as const,
  lastReport: (month: string) => `Report di ${month}`,
  bankNow: 'Cassa adesso',
  bankNowSub: (start: string) => `Inizio mese ${start} · lo stop si calcola da qui`,
  nextStake: (pct: string) => `Prossima puntata (${pct}% del mese)`,
  nextStakeSub: (bank: string) => `Calcolata sulla cassa di stamattina: ${bank}`,
  monthProfit: 'Utile del mese',
  monthProfitSub: (closed: number, open: number) => `${closed} giocate chiuse · ${open} in corso`,
  stopDistance: 'Distanza dallo stop (-20%)',
  stopDistanceSub: (stop: string) => `Lo stop scatta a ${stop}: la progressione va in pausa fino al 1° del mese`,
  menuLabel: 'Scegli dal menù (vale dal 1° del mese successivo)',
  preview: (month: string, pctNow: string, pctNew: string, nextMonth: string) =>
    `Anteprima: ${month} resta all'${pctNow}%. Il ${pctNew}% partirà il 1° ${nextMonth} e va confermato dall'amministratore.`,
  chartTitle: (month: string) => `Andamento della cassa a ${month}`,
  chartLegend: 'Linea tratteggiata: stop -20%',
  addFromGiocate: 'Aggiungi dalle Giocate',
  tableCols: ['Data', 'Gara', 'Segno', 'Quota', 'Cassa del mattino', 'Puntata', 'Esito', 'Utile', 'Cassa dopo'],
  tableNote:
    'Le giocate dello stesso giorno usano la stessa cassa del mattino. Una giocata in progressione si toglie solo prima del via, con il motivo scritto.',
  rulesTitle: 'Regole della progressione',
  rules: [
    'Puntata = percentuale scelta × cassa del mattino. Dopo una perdita non si aumenta mai.',
    'Esposizione massima: le giocate aperte insieme non superano il 10% della cassa.',
    'Stop del mese a -20% dalla cassa di inizio mese: pausa fino al 1° del mese dopo.',
    'La percentuale si cambia solo per il mese successivo.',
    'Le eccezioni alle regole del Diario entrano con etichetta «eccezione» e si contano a parte.',
    'A fine mese si divide solo l’utile oltre il massimo raggiunto: 30% amministratori, 20% cassa, 50% analista.',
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
  exposureSub: (bank: string, pct: string, stake: string) => `Cassa del mattino ${bank} · puntata ${comma(pct)}% = ${stake}`,
  started: 'Iniziata: non si aggiunge più',
  put: 'Metti in progressione',
  inProg: (stake: string) => `In progressione · ${stake}`,
  remove: 'Togli',
  howTitle: 'Come funziona',
  how: 'Premi «Metti in progressione» su una giocata: il Diario calcola la puntata con la tua percentuale, controlla le regole e ti chiede conferma. Da quel momento la giocata è bloccata: si toglie solo prima del via, scrivendo il motivo.',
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
  threshold: 'Massimo raggiunto prima (soglia)',
  distributable: 'Utile da dividere',
  splitPhrase: (hwm: string) => `La cassa ha superato il massimo di ${hwm}. Si divide solo questa cifra.`,
  lossPhrase: (loss: string) => `Il mese chiude a −${loss}. Non si divide nulla: né amministratori né analista prendono una parte.`,
  toRecover: (x: string, hwm: string) => `Restano ${x} da recuperare. Si torna a dividere solo quando la cassa supera di nuovo ${hwm}.`,
  afterLossPhrase: (gain: string, recovered: string, rest: string) =>
    `Il mese ha guadagnato ${gain}, ma ${recovered} servivano a recuperare la perdita. Si divide solo la parte oltre il massimo: ${rest}.`,
  adminShare: 'Amministratori',
  adminSub: 'Esce dalla cassa',
  reinvest: 'Reinvestito',
  reinvestSub: 'Resta e fa crescere la cassa',
  analystShare: 'Analista',
  analystSub: 'Compenso, fuori dalla cassa di gioco',
  restart: 'Cassa che riparte',
  restartSub: (hwm: string, nextMonth: string) => `Il nuovo massimo diventa ${hwm}: a ${nextMonth} si divide solo ciò che lo supera.`,
  whyTitle: 'Perché si divide l’utile e non la cassa',
  // testo corretto dal prompt del 05/12/2026, punto 4 (sostituisce «uscissimo con 805,62 €»)
  why: [
    'Se ogni mese si togliesse il 30% e il 50% dalla cassa intera, cioè l’80%, a fine novembre resterebbero 201,40 € su 1.007,02 €.',
    'Dopo tre mesi con questo meccanismo resterebbero circa 8 €.',
    'Per questo si divide solo l’utile oltre il massimo già raggiunto: i soldi di partenza non si toccano mai, e una perdita va recuperata prima di dividere di nuovo.',
  ],
  reportKicker: (name: string) => `REPORT MENSILE · ${name.toUpperCase()}`,
  reportTitle: 'Chiusura del mese',
  reportSub: (a: string, r: string, n: string) => `Il 1° di ogni mese il Diario chiude il mese precedente e divide l’utile: ${a}% amministratori, ${r}% reinvestito nella cassa, ${n}% all’analista.`,
  real: (month: string) => `${month} (reale)`,
  open: (month: string) => `${month} (in corso)`,
  exampleLoss: 'Esempio: mese in perdita',
  exampleAfterLoss: 'Esempio: mese dopo la perdita',
  exampleNote: 'Esempio con cifre inventate: mostra come funziona la chiusura, non è un mese della progressione.',
  split: 'Ripartizione',
  restartNoSplit: (hwm: string) => `Il nuovo massimo diventa ${hwm}.`,
  historyTitle: 'Storico dei mesi',
  historyNote: (month: string, plays: number, name: string, pct: string, rebuilt: boolean) =>
    `${month} ${rebuilt ? 'ricalcolato' : 'calcolato'} sulle ${plays} giocate chiuse di ${name} all’${pct}% della cassa del mattino.`,
  whatIf: (pct: number, end: string, nothing: boolean) => `Con le stesse giocate al ${pct}% il mese finiva a ${end}${nothing ? ': niente da dividere' : ''}.`,
  // tabella dei rischi (correzioni del 06/12/2026, punto 6): cifre del CF, niente «esempio»
  riskTitle: 'Rischio per percentuale — simulazione su 200 giocate, cassa 1.000 €, stop -20% al mese',
  riskEdge: 'Con il vantaggio delle giocate',
  riskNoEdge: 'Se non c’è vantaggio (stesse giocate ma senza margine sopra il book)',
  riskCols: ['Percentuale', 'Cassa tipica dopo 200', 'Calo tipico', 'Calo 1 volta su 20', 'Stop toccato'],
  riskFoot: (pct: number) => `Simulazione del CF su 4.000 percorsi. In grassetto la percentuale in uso (${pct}%).`,
  downloadExcel: 'Scarica Excel',
  downloadPdf: 'Scarica PDF',
  approveClose: 'Approva chiusura (amministratore)',
  historyCols: ['Mese', '%', 'Giocate', 'Vinte', 'Inizio', 'Fine', 'Calo max', 'Amministratori', 'Reinvestito', 'Analista', 'Stato'],
  // P4
  adminKicker: (month: string) => `VISTA AMMINISTRATORI · ${month.toUpperCase()}`,
  adminTitle: 'Tutte le casse degli analisti',
  adminPageSub: 'Ogni analista vede solo la sua pagina. Gli amministratori vedono tutte le casse, approvano le chiusure e i cambi di percentuale.',
  analystsTitle: 'Analisti',
  notActive: 'Non attivata',
  openBtn: 'Apri',
  inGiocate: (n: number, w: number) => `${n} (${w}) nelle Giocate`,
  adminRulesList: (r: { initial: string; cap: string; minPlays: number; exp: string; stop: string; a: string; re: string; an: string }) => [
    `Cassa iniziale di ogni analista (esempio: ${r.initial}).`,
    `Percentuale massima permessa: ${r.cap}% finché il CLV non è positivo su almeno ${r.minPlays} giocate (sotto ${r.minPlays} giocate resta l’1%).`,
    `Tetto di esposizione: ${r.exp}% della cassa nelle giocate aperte insieme.`,
    `Stop del mese: −${r.stop}%. Pausa automatica, riapre il 1° del mese.`,
    `Ripartizione: ${r.a}% amministratori, ${r.re}% cassa, ${r.an}% analista, solo sull’utile oltre il massimo.`,
  ],
  editRules: 'Modifica le regole',
  pendingCloses: (n: number) => `${n} ${n === 1 ? 'chiusura' : 'chiusure'} da approvare`,
  totalBank: 'Cassa totale in gioco',
  totalBankSub: (n: number, m: number) => `${n} ${n === 1 ? 'progressione attiva' : 'progressioni attive'} su ${m} ${m === 1 ? 'analista' : 'analisti'}`,
  adminQuota: 'Quota amministratori maturata',
  analystComp: 'Compensi agli analisti',
  openExposure: 'Esposizione aperta adesso',
  openExposureSub: (pct: string) => `${pct}% della cassa · tetto 10%`,
  analystCols: ['Analista', 'Stato', '%', 'Cassa', 'Mese', 'Calo max', 'Giocate (vinte)', 'CLV', 'Azioni'],
  pause: 'Metti in pausa',
  resume: 'Riattiva',
  activateWith: (bank: string) => `Attiva con ${bank}`,
  closeProg: 'Chiudi progressione',
  clvNote: 'Il CLV negativo dice che il vantaggio non è ancora provato: finché resta sotto zero la percentuale non sale oltre il 2%.',
  adminRules: 'Regole che decide l’amministratore',
  logTitle: 'Registro delle modifiche',
} as const
