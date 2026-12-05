/** Simulazione «Cosa può succedere in 4 mesi (200 giocate)» delle Progressioni (prompt di Giovanni del 05/12/2026,
 *  punto 5). È un ESEMPIO e la pagina lo scrive: i percorsi sono casuali e il ROI è un'ipotesi, non un dato.
 *
 *  Parametri (quelli del prompt): 4.000 percorsi, cassa 1.000 €, 200 giocate in 4 mesi, ROI +4,5% «con vantaggio»
 *  e −5% «senza vantaggio». Le quote si pescano da quelle vere dell'analista (ultime 200 giocate chiuse); se
 *  sono meno di 20 si usano quote tipiche del Diario (1,30–1,57).
 *
 *  Regole uguali alla progressione vera:
 *  - puntata = percentuale × cassa del mattino (al centesimo); 3 giocate al giorno, 50 al mese;
 *  - una giocata a quota q vince con probabilità (1 + ROI) / q, così il guadagno atteso è proprio il ROI;
 *  - stop del mese a −20% dalla cassa di inizio mese: il resto del mese non si gioca;
 *  - niente ripartizione dell'utile a fine mese (la tabella confronta solo il rischio delle percentuali).
 *
 *  Risultati per ogni percentuale: cassa tipica (mediana dopo 4 mesi), calo tipico (mediana del calo massimo dal
 *  punto più alto, sulle casse di fine giornata), calo 1 volta su 20 (95° percentile), stop toccato (percorsi con
 *  almeno uno stop) e, senza vantaggio, cassa tipica e stop toccato. Generatore con seme fisso: stessi numeri a
 *  ogni apertura. */

export type SimParams = {
  paths: number
  bank: number
  plays: number
  months: number
  playsPerDay: number
  roiEdge: number
  roiNoEdge: number
  stopPct: number
  pcts: number[]
  seed: number
}

export const SIM_DEFAULTS: SimParams = {
  paths: 4000,
  bank: 1000,
  plays: 200,
  months: 4,
  playsPerDay: 3,
  roiEdge: 0.045,
  roiNoEdge: -0.05,
  stopPct: 20,
  pcts: [1, 2, 3, 4, 5],
  seed: 20261205,
}

export const FALLBACK_ODDS = [1.3, 1.33, 1.36, 1.36, 1.4, 1.44, 1.5, 1.57]

export type SimRow = {
  pct: number
  bankTypical: number
  ddTypical: number
  dd95: number
  stopShare: number
  noEdgeBank: number
  noEdgeStopShare: number
}

/** mulberry32: piccolo generatore con seme, uniforme in [0, 1). */
export function rng(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const cents = (x: number) => Math.round(x * 100) / 100

function quantile(sorted: number[], q: number): number {
  if (!sorted.length) return 0
  const pos = (sorted.length - 1) * q
  const lo = Math.floor(pos)
  const hi = Math.ceil(pos)
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo)
}

/** Un percorso: torna cassa finale, calo massimo (0–1) e se lo stop è scattato almeno una volta. */
export function runPath(pct: number, roi: number, odds: number[], p: SimParams, rand: () => number) {
  const perMonth = Math.round(p.plays / p.months)
  let bank = p.bank
  let peak = bank
  let maxDd = 0
  let stopped = false
  for (let m = 0; m < p.months; m++) {
    const start = bank
    const stopLevel = start * (1 - p.stopPct / 100)
    let left = perMonth
    let monthStop = false
    while (left > 0 && !monthStop) {
      const morning = cents(bank)
      const stake = (morning * pct) / 100
      const n = Math.min(p.playsPerDay, left)
      for (let i = 0; i < n; i++) {
        const q = odds[Math.floor(rand() * odds.length)]
        const win = rand() < Math.min(1, (1 + roi) / q)
        bank += win ? stake * (q - 1) : -stake
      }
      left -= n
      if (bank > peak) peak = bank
      const dd = peak > 0 ? (peak - bank) / peak : 0
      if (dd > maxDd) maxDd = dd
      if (bank <= stopLevel) {
        monthStop = true
        stopped = true
      }
    }
  }
  return { bank, maxDd, stopped }
}

export function simulate(oddsIn: number[], params: Partial<SimParams> = {}): SimRow[] {
  const p = { ...SIM_DEFAULTS, ...params }
  const odds = oddsIn.filter((q) => Number.isFinite(q) && q > 1).length >= 20 ? oddsIn.filter((q) => Number.isFinite(q) && q > 1) : FALLBACK_ODDS
  return p.pcts.map((pct, k) => {
    const randEdge = rng(p.seed + k * 7919)
    const randNo = rng(p.seed + 104729 + k * 7919)
    const banks: number[] = []
    const dds: number[] = []
    let stops = 0
    const noBanks: number[] = []
    let noStops = 0
    for (let i = 0; i < p.paths; i++) {
      const a = runPath(pct, p.roiEdge, odds, p, randEdge)
      banks.push(a.bank)
      dds.push(a.maxDd)
      if (a.stopped) stops++
      const b = runPath(pct, p.roiNoEdge, odds, p, randNo)
      noBanks.push(b.bank)
      if (b.stopped) noStops++
    }
    banks.sort((x, y) => x - y)
    dds.sort((x, y) => x - y)
    noBanks.sort((x, y) => x - y)
    return {
      pct,
      bankTypical: quantile(banks, 0.5),
      ddTypical: quantile(dds, 0.5),
      dd95: quantile(dds, 0.95),
      stopShare: stops / p.paths,
      noEdgeBank: quantile(noBanks, 0.5),
      noEdgeStopShare: noStops / p.paths,
    }
  })
}
