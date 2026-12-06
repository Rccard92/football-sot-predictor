/** Formati, colori e piccoli calcoli della scheda del Diario (capitolato di Giovanni del 24/11/2026). */

import type { EvaluatedSign, MatchTableRow, OddsMoveMarket, RowEvaluation, TableOutcome, TeamSchedule, TeamSquad } from '../../lib/analystJournalApi'

// un colore per ogni significato
export const C = {
  win: { text: 'var(--color-emerald-700)', fill: 'var(--color-emerald-600)', bg: 'var(--color-emerald-50)' },
  loss: { text: 'var(--color-red-700)', fill: 'var(--color-red-600)', bg: 'var(--color-red-50)' },
  even: { text: 'var(--color-slate-600)', fill: 'var(--color-slate-400)', bg: 'var(--color-slate-100)' },
  warn: { text: 'var(--color-amber-800)', dot: 'var(--color-amber-500)', bg: 'var(--color-amber-50)' },
  cmd: { text: 'var(--c-brand)', bg: 'var(--c-brand-tint)' },
  market: { bg: 'var(--color-slate-100)' },
  model: { text: 'var(--c-brand)', bg: 'var(--c-brand-tint)' },
  level: 'var(--color-slate-600)',
}
export const OUTCOME_FILL: Record<TableOutcome, string> = { V: C.win.fill, N: C.even.fill, P: C.loss.fill }

/** tipo di partita ed equilibrio (modifica 16): mai verde o rosso */
export const CLASS_STYLE: Record<string, { color: string; background: string; borderColor: string }> = {
  Squilibrio: { color: 'var(--color-orange-700)', background: 'var(--color-orange-50)', borderColor: 'var(--color-orange-300)' },
  Equilibrio: { color: 'var(--color-sky-700)', background: 'var(--color-sky-50)', borderColor: 'var(--color-sky-300)' },
  // 05/12/2026 sera (prompt M): colore suo, mai verde o rosso
  'Equilibrio aperto': { color: 'var(--color-violet-700)', background: 'var(--color-violet-50)', borderColor: 'var(--color-violet-300)' },
  'Equilibrio forte': { color: 'var(--color-white)', background: 'var(--color-sky-700)', borderColor: 'var(--color-sky-700)' },
  'Scala 1X': { color: 'var(--color-slate-600)', background: 'var(--color-slate-100)', borderColor: 'var(--color-slate-300)' },
  'Scala X2': { color: 'var(--color-slate-600)', background: 'var(--color-slate-100)', borderColor: 'var(--color-slate-300)' },
  Transizione: { color: 'var(--color-slate-600)', background: 'var(--color-slate-100)', borderColor: 'var(--color-slate-300)' },
}
export const MATCH_TYPE_HELP =
  'Squilibrio: X almeno 4,00 e la quota più alta fra 1 e 2 è almeno il doppio dell’altra. Equilibrio: rapporto fra 1 e 2 sotto 1,5 e X fino a 3,60. Equilibrio aperto: rapporto sotto 1,5 e X sopra 3,60. Altrimenti Scala 1X o X2, verso la favorita.'
export const OPEN_BALANCE_HELP = 'quote 1 e 2 vicine, X alta: il book aspetta gol'
// 05/12/2026 sera (prompt K): parole lunghe e comuni a molte squadre, accorciate solo nelle caselle della forma
const NAME_SHORT: [RegExp, string][] = [
  [/\bUniversidad\b/g, 'U.'],
  [/\bUniversitatea\b/g, 'U.'],
  [/\bUniversitario\b/g, 'Univ.'],
  [/\bDeportivo\b/g, 'Dep.'],
  [/\bDeportes\b/g, 'Dep.'],
  [/\bAtlético\b/g, 'Atl.'],
  [/\bAtletico\b/g, 'Atl.'],
  [/\bSporting\b/g, 'Sp.'],
  [/\bInternacional\b/g, 'Inter.'],
]
/** Nome dell'avversaria per una casella stretta: le parole comuni si accorciano, cosi' due «Universidad de ...» si
 *  distinguono; il nome intero resta al passaggio del mouse. I nomi fino a 14 lettere restano come sono. */
export function boxName(name: string | null | undefined): string {
  if (!name) return '?'
  if (name.length <= 14) return name
  return NAME_SHORT.reduce((s, [re, to]) => s.replace(re, to), name)
}

/** Testo al passaggio del mouse sul tipo partita (prompt M: l'equilibrio aperto ha il suo). */
export function matchTypeTitle(matchType: string | null | undefined, fallback: string): string {
  return matchType === 'Equilibrio aperto' ? OPEN_BALANCE_HELP : fallback
}
export const BALANCE_HELP = 'Indice del Cecchino da 0 a 100. Da 90 Equilibrio forte, da 70 Equilibrio, da 50 Transizione, sotto 50 Squilibrio.'

export function q2(v: number | null | undefined): string {
  return v == null ? 'n.d.' : v.toFixed(2).replace('.', ',')
}
export function pct0(v: number | null | undefined): string {
  return v == null ? 'n.d.' : `${Math.round(v * 100)}%`
}
export function signedPct(v: number | null | undefined, digits = 0): string {
  if (v == null) return 'n.d.'
  const n = v * 100
  const text = Math.abs(n).toLocaleString('it-IT', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  const zero = Number(Math.abs(n).toFixed(digits)) === 0
  return zero ? `${text}%` : `${n > 0 ? '+' : '−'}${text}%`
}
export function hhmm(iso: string | null | undefined): string {
  if (!iso) return 'n.d.'
  return new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' })
}
export function ddmm(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso.length <= 10 ? `${iso}T12:00:00Z` : iso).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', timeZone: 'Europe/Rome' })
}
export function dec1(v: number | null | undefined): string {
  return v == null ? 'n.d.' : v.toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
}
/** "Over 2.5" -> "Over 2,5" */
export function signLabel(label: string): string {
  return label.replace(/(\d)\.(\d)/g, '$1,$2')
}

/** Pulsante «Salva giocata» nella testata (modifica 15): tre stati. */
export function saveButtonFor(sign: EvaluatedSign | null): { tone: 'off' | 'blue' | 'red'; text: string; short: string } {
  if (!sign) return { tone: 'off', text: '+ Salva giocata · scegli un segno', short: '+ Salva · scegli un segno' }
  // correttivi del 04/12/2026 (prompt 11): fuori e bloccati si comprano solo come eccezione, con il motivo
  if (sign.state === 'blocked' || sign.state === 'out') {
    return {
      tone: 'red',
      text: `🔒 Compra come eccezione · ${signLabel(sign.label)} a ${q2(sign.q)}`,
      short: `🔒 Eccezione · ${signLabel(sign.label)} a ${q2(sign.q)}`,
    }
  }
  return { tone: 'blue', text: `+ Salva giocata · ${signLabel(sign.label)} a ${q2(sign.q)}`, short: `+ Salva · ${signLabel(sign.label)} a ${q2(sign.q)}` }
}

/** Quote e Cecchino non concordano: una misura dice Squilibrio e l'altra Equilibrio (o forte). */
export function balanceDisagree(matchType: string | null | undefined, cls: string | null | undefined): boolean {
  const eq = (c: string | null | undefined) => c === 'Equilibrio' || c === 'Equilibrio forte'
  return (matchType === 'Squilibrio' && eq(cls)) || (cls === 'Squilibrio' && eq(matchType))
}

/** ora della quota usata dalle regole: seconda lettura se c'e', altrimenti quella del mattino */
export function readTime(ev: RowEvaluation | undefined): string {
  if (!ev) return 'n.d.'
  if (!ev.second_read.done) return hhmm(ev.odds_at)
  // 05/12/2026 sera (prompt F): se qualche segno non e' stato letto alla seconda lettura, lo si dice
  // 06/12/2026 (punto 1): dal 7/12 i segni senza quota sono «mancante» o presi dal secondo tentativo a T-30
  const parts: string[] = []
  const stale = ev.signs.filter((s) => s.q_source === 'morning').length
  const retry = ev.signs.filter((s) => s.q_source === 't30').length
  const missing = ev.signs.filter((s) => s.q_source === 'mancante').length
  if (stale) parts.push(`${stale} segni sulla quota delle ${hhmm(ev.odds_at)}`)
  if (retry) parts.push(`${retry} segni dal secondo tentativo delle ${hhmm(ev.second_read.retry_at ?? null)}`)
  if (missing) parts.push(`${missing} segni con quota 2ª lettura mancante`)
  return parts.length ? `${hhmm(ev.second_read.at)} (${parts.join(', ')})` : hhmm(ev.second_read.at)
}

/** vero quando la seconda lettura c'e' ma questo segno e' rimasto sulla quota del mattino (prompt F, 05/12/2026 sera) */
export function staleSign(ev: RowEvaluation | undefined, s: { q_source?: string | null }): boolean {
  return Boolean(ev?.second_read.done) && s.q_source === 'morning'
}

/** origine della quota usata dalle regole, in parole (06/12/2026, punto 1) */
export function quoteSourceText(source: string | null | undefined): string {
  if (source === 't75') return 'seconda lettura'
  if (source === 't30') return 'secondo tentativo a 30 minuti'
  if (source === 'mancante') return 'quota 2ª lettura mancante, riferimento del mattino'
  if (source === 'live') return 'quota live Bet365'
  return 'mattino'
}

/** titolari fuori: «n.d.» se il fornitore non ha dato gli indisponibili (mai 0) */
export function starters(s: TeamSquad | undefined): string {
  if (!s || !s.injuries_known) return 'n.d.'
  return String(s.missing_starters)
}

function scheduleBits(s: TeamSchedule | null | undefined): { rest: number | null; g7: number; next: string | null } | null {
  if (!s) return null
  return { rest: s.last?.days ?? null, g7: s.games_7, next: s.next?.date ?? null }
}

export function calendarSummary(row: MatchTableRow): string {
  const h = scheduleBits(row.schedule?.home)
  const a = scheduleBits(row.schedule?.away)
  if (!h && !a) return 'calendario n.d.'
  const one = (b: ReturnType<typeof scheduleBits>) =>
    b ? `${b.rest != null ? `${b.rest} giorni di riposo` : 'riposo n.d.'}, ${b.g7 === 1 ? '1 gara' : `${b.g7} gare`} negli ultimi 7 giorni${b.next ? `, prossima il ${ddmm(b.next)}` : ''}` : 'n.d.'
  if (h && a && h.rest === a.rest && h.g7 === a.g7 && h.next === a.next) return `entrambe ${one(h)}`
  return `${row.home_team}: ${one(h)} · ${row.away_team}: ${one(a)}`
}

export const MOVE_KEYS = ['HOME', 'DRAW', 'AWAY', 'OVER_1_5', 'OVER_2_5', 'UNDER_2_5', 'UNDER_3_5', 'DRAW_PT', 'UNDER_PT_1_5']

export type MoveRow = { key: string; label: string; morning: number | null; later: number | null; change: number | null; toward: boolean | null }

/** righe del movimento quota (modifica 9): senza seconda lettura la quota a −75' e' «n.d.» */
export function moveRows(row: MatchTableRow): MoveRow[] {
  const m = row.odds_move
  const by = new Map<string, OddsMoveMarket>((m?.status === 'ok' ? m.markets : []).map((x) => [x.key, x]))
  return MOVE_KEYS.map((k) => {
    const q = row.quotes.find((x) => x.key === k)
    const x = by.get(k)
    const morning = x?.morning_quota ?? q?.quota ?? null
    const later = x?.later_quota ?? null
    return { key: k, label: signLabel(q?.label ?? k), morning, later, change: morning && later ? later / morning - 1 : null, toward: x ? x.toward_cecchino : null }
  }).filter((r) => r.morning != null)
}

export function moveSummary(row: MatchTableRow): string {
  const ev = row.evaluation
  if (!ev?.second_read.done) return `seconda lettura Bet365 alle ${hhmm(ev?.second_read.due)}`
  const moved = moveRows(row).filter((r) => r.change != null && Math.abs(r.change) > 0.03).length
  return moved ? `${moved} segni mossi più del 3%` : `seconda lettura Bet365 alle ${hhmm(ev.second_read.at)}`
}
