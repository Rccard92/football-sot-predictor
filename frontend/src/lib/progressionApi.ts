/** Progressioni del Diario (Prompt P di Giovanni, 05/12/2026). Importi come testo con 2 decimali ("1024.24"). */

import { AdminHttpError } from './api'
import type { SegniMini } from './segniApi'
import type { ToolAdvice } from './analystJournalApi'

function apiBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL
  if (raw === undefined || raw === null || String(raw).trim() === '') throw new Error('VITE_API_BASE_URL non configurata.')
  return String(raw).replace(/\/+$/, '')
}

const BASE = '/api/analyst-journal/progressions'

async function request<T>(path: string, init?: RequestInit, base = BASE): Promise<T> {
  const res = await fetch(`${apiBase()}${base}${path}`, { ...init, credentials: 'include' })
  let body: unknown = null
  if ((res.headers.get('content-type') ?? '').includes('application/json')) {
    try {
      body = await res.json()
    } catch {
      body = null
    }
  }
  if (!res.ok) {
    const o = (body ?? {}) as Record<string, unknown>
    throw new AdminHttpError(res.status, typeof o.detail === 'string' ? o.detail : res.statusText, body)
  }
  return body as T
}

const send = <T,>(method: string, path: string, payload?: unknown) =>
  request<T>(path, { method, headers: { 'Content-Type': 'application/json' }, body: payload === undefined ? undefined : JSON.stringify(payload) })

export type ProgStatus = 'attiva' | 'pausa' | 'stop' | 'chiusa'
export type RowState = 'in_corso' | 'vinta' | 'persa' | 'nulla'

export type ProgRules = {
  initial_bank: string
  default_pct: string
  max_pct: string
  exposure_cap_pct: string
  stop_pct: string
  admin_pct: string
  reinvest_pct: string
  analyst_pct: string
  clv_cap_pct: string
  clv_min_plays: number
  /** tetto del giorno in % della cassa di riferimento (07/12/2026) */
  day_cap_pct?: string
}

export type ProgSummary = {
  id: number
  user_id: number
  user_name: string | null
  status: ProgStatus
  status_label: string
  pct: string
  pct_next: string | null
  pct_next_approved: boolean
  initial_bank: string
  month: string
  month_start_bank: string
  hwm: string
  opened_at: string
  closed_at: string | null
  /** primo mese ricostruito dalle giocate già chiuse (es. novembre di Cristian) */
  rebuilt_from?: string | null
  bank_now: string
  month_profit: string
  month_profit_pct: string | null
  bank_morning: string
  next_stake: string
  exposure: string
  exposure_cap: string
  stop_level: string
  stop_distance: string
  stop_bar: number
  plays_closed: number
  plays_open: number
  plays_won: number
  max_drawdown_pct: string
  clv?: { plays: number; mean_pct: number | null }
  // stake secondo la quota (prompt di Giovanni del 07/12/2026): campi aggiunti
  /** cassa dopo le giocate chiuse adesso: la usano la carta, il salvataggio e i tetti */
  reference_bank?: string
  /** massimo per il calo: cassa più alta a fine giornata (non è hwm, che resta la soglia dei compensi) */
  calo_peak?: string
  /** calo attuale dal massimo, in % al centesimo */
  calo_pct?: string
  stake_coef_calo?: string
  next_stake_quota?: string
  /** «2% × coeff. a quota 1,40 × calo 1 = 19,22 €» */
  next_stake_formula?: string
  next_stake_examples?: { quota: string; stake: string }[]
  day_cap_pct?: string
  day_cap?: string
  // cassa in tempo reale (12/12/2026)
  /** cassa chiusa meno le puntate in corso: da qui si calcola la prossima puntata */
  bank_available?: string
  bank_if_all_won?: string
  /** perdendo tutte le giocate aperte si arriverebbe allo stop: niente nuove giocate finché non si chiudono */
  stop_worst_blocked?: boolean
  /** Capitolo 2 del 16/12/2026: giocate del mese sotto 1,45 e da 1,45 in su */
  quota_145?: Quota145Row[]
  /** 20/12/2026 (cassa unica): giocate Segni a soldi veri del mese (gia' dentro giocate e vinte) */
  segni_plays?: number
  segni_won?: number
  /** solo in «Tutte le casse»: stato delle due progressioni Segni dell'analista */
  segni?: { X: SegniMini; XPT: SegniMini } | null
  // Word unico del 30/12/2026
  /** «Calo del 10%: valuta di scendere all'1%» */
  calo_advice?: string | null
  doppie?: DoppieStats
  capital?: CapitalCard
}

/** Una gara della doppia (12/12/2026). */
export type ProgLeg = {
  entry_id: number
  home_team: string
  away_team: string
  league_name: string | null
  kickoff: string | null
  market_label: string
  quota: string
  state: RowState
  result_ht: string | null
  result_ft: string | null
  live_note: string | null
}

/** Ultimo controllo delle partite in corso (12/12/2026). */
export type ProgRefresh = { last_check: string | null; in_play: number; every_seconds: number }

export type ProgRow = {
  row_id: number
  entry_id: number
  day: string
  kickoff: string | null
  home_team: string
  away_team: string
  league_name: string | null
  market_label: string
  quota: string
  pct: string
  bank_morning: string
  stake: string
  state: RowState
  profit: string | null
  bank_after: string | null
  is_exception: boolean
  exception_reason: string | null
  live_note?: string | null
  /** giocata LIVE (06/12/2026, punto 10): «LIVE 63' · 0-0», null per il pre-gara */
  live_badge?: string | null
  /** CF 06/12/2026: «annullata dal Report: motivo» per una live annullata (resta in progressione) */
  live_annulled?: string | null
  /** «registrata a posteriori: motivo» (06/12/2026) */
  late_note?: string | null
  /** 20/12/2026: X o X PT messa nella progressione del mese dopo la regola del 17/12 (resta, segnata) */
  out_of_rule?: string | null
  /** stake secondo la quota (07/12/2026): null sulle giocate salvate prima */
  reference_bank?: string | null
  stake_coef_quota?: string | null
  stake_coef_calo?: string | null
  calo_pct?: string | null
  /** «2% × coeff. quota 1,054 × calo 1» */
  stake_formula?: string | null
  /** stake cambiato dall'amministratore: motivo */
  stake_note?: string | null
  /** momento dell'acquisto (12/12/2026) */
  added_at?: string | null
  kind?: 'singola' | 'doppia'
  /** doppia sulla carta: nessun euro, fuori dai conti (dal 02/01/2027 non se ne creano più) */
  paper?: boolean
  paper_reason?: string | null
  /** doppia: dove si gioca */
  bookmaker?: string | null
  clv?: number | null
  expected?: number | null
  /** «Casa – Ospite», per la doppia le due gare */
  title?: string
  legs?: ProgLeg[]
  /** doppia con una gara nulla: quota che paga adesso */
  paying_quota?: string | null
  /** Capitolo 2 del 16/12/2026: quota della riga sotto 1,45 (etichetta rossa, nessun blocco) */
  low_quota?: boolean
  /** Capitolo 3: stesso valore di bank_morning, con il nome giusto */
  bank_at_save?: string
  settled_at?: string | null
}

/** Nome della riga: la gara, o le due gare della doppia. */
export const rowTitle = (r: { title?: string; home_team: string; away_team: string }) => r.title ?? `${r.home_team} – ${r.away_team}`

export type PctOption = { pct: number; label: string; enabled: boolean; reason: string | null }

export type ProgDetail = {
  progression: ProgSummary
  rows: ProgRow[]
  chart: { day: string; bank: string }[]
  menu: PctOption[]
  clv: { plays: number; mean_pct: number | null }
  last_month: { id: number; month: string } | null
  rules: ProgRules
  today: string
  can_admin: boolean
  is_owner: boolean
  /** quote delle ultime 200 giocate chiuse (simulazione d'esempio) */
  odds_sample?: string[]
  refresh?: ProgRefresh
}

export type ProgMonth = {
  id: number | null
  month: string
  pct: string
  plays: number
  won: number
  start_bank: string
  end_bank: string
  hwm_before: string
  distributable: string
  admin_share: string
  reinvest: string
  analyst_share: string
  next_bank: string
  hwm_after: string
  to_recover: string
  max_drawdown_pct: string | null
  status: 'da_approvare' | 'approvata' | 'aperto'
  status_label: string
  approved_by: string | null
  approved_at: string | null
  /** mese ricostruito dalle giocate già chiuse */
  rebuilt?: boolean
  /** le stesse giocate con la percentuale più alta del menù */
  what_if?: { pct: number; end_bank: string } | null
}

export type AdminOverview = {
  cards: {
    pending_closes: { id: number; progression_id: number; month: string }[]
    total_bank: string
    active_count: number
    analysts_count: number
    admin_share: string
    analyst_share: string
    shares_month: string | null
    shares_status: string | null
    exposure: string
    exposure_pct: string
  }
  progressions: ProgSummary[]
  without: { user_id: number; user_name: string | null; plays?: number; won?: number; clv?: { plays: number; mean_pct: number | null } }[]
  rules: ProgRules
  /** 20/12/2026: anche le righe delle progressioni Segni, con l'etichetta viola «Segni X» o «Segni X PT» */
  log: { at: string; user_name: string | null; action: string; detail: string; segni_label?: string | null }[]
}

export type ProgList = {
  mine: ProgSummary | null
  is_admin: boolean
  rules: ProgRules
  admin?: AdminOverview
  /** tetto di giocate al giorno per analista (dal 30/12/2026 solo un avviso): {id: numero}; nessuna voce = nessun tetto */
  day_limits?: Record<string, number>
}

/** Avviso che informa e non blocca (Word unico del 30/12/2026). */
export type Warn = { key: string; tone: 'yellow' | 'red'; text: string }

/** Riquadro «Doppie» del mese (30/12/2026, punto 9). */
export type DoppieStats = {
  played: number
  closed: number
  won: number
  won_with_closing: number
  expected_wins: number | null
  profit: string
  clv_avg: number | null
  clv_n: number
  open: number
  open_stake: string
  max_open: number
  /** doppie sulla carta del mese (dal 02/01/2027 non se ne creano più) */
  paper: number
}

export type CapitalPreview = {
  deposit: string
  withdrawal: string
  recovered: string
  admin_share: string
  analyst_share: string
  reserve_share: string
  new_bank: string
}
export type CapitalKind = 'riporta' | 'continua'
/** I due pulsanti di fine mese (30/12/2026, punto 10). */
export type CapitalChoice = {
  month: string
  can_choose: boolean
  can_bring_back?: boolean
  open_plays: number
  choice: CapitalKind | null
  decided: boolean
  reason: string | null
  preview: CapitalPreview | null
}
export type CapitalYear = {
  year: number
  /** null: nessun tetto (prima del 2027) */
  cap: string | null
  deposited: string
  left: string | null
  to_recover: string
  reserve: string
  in_a_row: number
  warnings: Warn[]
}
export type CapitalCard = { choice: CapitalChoice | null; year: CapitalYear }
export type CapitalRow = Omit<CapitalPreview, 'new_bank'> & {
  month: string
  choice: CapitalKind | null
  choice_label: string
  decided: boolean
  approved: boolean
  to_approve: boolean
  open: boolean
  start_bank: string
  result: string
  end_bank: string
  new_bank: string
  net_capital: string
  total_result: string
}
export type CapitalTotal = Omit<CapitalPreview, 'new_bank'> & { net_capital: string; total_result: string; bank: string }
export type CapitalAnalyst = {
  user_id: number
  user_name: string | null
  progression_id: number
  rows: CapitalRow[]
  total: CapitalTotal
  year: CapitalYear
  choice: CapitalChoice | null
  paper: { rows: CapitalRow[]; total: CapitalTotal; started_at: string; start_bank: string } | null
}
export type CapitalRegister = { generated_at: string; target: string; year_cap: string; is_admin: boolean; analysts: CapitalAnalyst[] }

export type Quota145Row = { band: 'sotto' | 'sopra'; label: string; entries: number; settled: number; won: number; profit_units: string; profit: string | null }

export type AddCheck = {
  entry_id: number
  home_team: string
  away_team: string
  market_label: string
  quota: string
  kickoff: string | null
  pct: string
  bank_morning: string
  stake: string
  potential_win: string
  exposure_before: string
  exposure_after: string
  exposure_cap: string
  checks: { key: string; label: string; ok: boolean; reason: string | null }[]
  /** avvisi che non bloccano (30/12/2026): tetto del giorno, sotto 1,45, già giocata da un altro, margine doppio */
  warnings?: Warn[]
  ok: boolean
  blocked: string | null
  is_exception: boolean
  exception_reason: string | null
  // stake secondo la quota (07/12/2026)
  reference_bank?: string
  stake_coef_quota?: string
  stake_coef_calo?: string
  calo_pct?: string
  calo_peak?: string
  stake_formula?: string
  day?: string
  day_stake_total?: string
  day_stake_after?: string
  day_cap?: string
  /** cassa disponibile dopo questa giocata (12/12/2026) */
  bank_after_stake?: string
}

/** Conferma della doppia da 2 gare (12/12/2026): stessi campi della singola, più le gare e la quota totale. */
export type ComboCheck = Omit<AddCheck, 'entry_id' | 'home_team' | 'away_team' | 'market_label'> & {
  entry_ids: number[]
  /** ogni gamba con i «Consigli del tool» */
  legs: (ProgLeg & { advice?: ToolAdvice | null })[]
  quota_product: string
  /** book delle due giocate se è lo stesso, altrimenti null (02/01/2027) */
  bookmaker?: string | null
}

/** Giocata salvata che può fare da gamba di una doppia (02/01/2027). */
export type ComboOption = {
  entry_id: number
  today_fixture_id: number | null
  /** stessa partita = stesso valore */
  match: string
  home_team: string
  away_team: string
  league_name: string | null
  kickoff: string | null
  market_key: string
  market_label: string
  quota: string
  bookmaker: string | null
  in_progression: boolean
}
export type ComboOptions = { progression_id: number; blocked: string | null; options: ComboOption[] }

/** Doppia in cui sta una giocata del Diario. */
export type EntryCombo = { row_id: number; progression_id: number; stake: string; quota: string; with: string; can_remove: boolean }

/** Stake che la progressione darebbe adesso a una quota (modulo «Aggiungi al diario», 07/12/2026). */
export type StakePreview = {
  quota: string
  stake: string
  reference_bank: string
  stake_coef_quota: string
  stake_coef_calo: string
  calo_pct: string
  stake_formula: string
  exposure: string
  exposure_cap: string
}

/** Campo aggiunto alle giocate (colonna «Progressione» di Giocate). */
export type EntryProgression = {
  state: 'in' | 'can_add' | 'started' | 'blocked' | 'none'
  progression_id: number | null
  stake: string | null
  can_remove: boolean
  reason: string | null
  /** doppie (12/12/2026) */
  combos?: EntryCombo[]
  can_combo?: boolean
}

export const listProgressions = () => request<ProgList>('')
/** Riquadro «In progressione» della Dashboard (06/12/2026): aperte prima, poi le chiuse più recenti. */
export type RecentProgRows = { has_progression: boolean; open_count: number; rows: (ProgRow & { user_name: string | null })[] }
export const getRecentProgRows = () => request<RecentProgRows>('/recent')
export const getProgression = (id: number) => request<ProgDetail>(`/${id}`)
export const getMonths = (id: number) => request<{ progression: ProgSummary; months: ProgMonth[]; rules: ProgRules; can_admin: boolean }>(`/${id}/months`)
export const getMonthRows = (id: number, month: string) => request<{ rows: ProgRow[] }>(`/${id}/months/${month}/rows`)
export const monthsExportUrl = (id: number) => `${apiBase()}${BASE}/${id}/months/export`
export const checkAdd = (id: number, entryId: number) => request<AddCheck>(`/${id}/check/${entryId}`)
export const addEntry = (id: number, entryId: number) => send<{ added: AddCheck }>('POST', `/${id}/entries`, { entry_id: entryId })
export const stakePreview = (id: number, quota: number | string) => request<StakePreview>(`/${id}/stake-preview?quota=${encodeURIComponent(String(quota))}`)
export const setProgStake = (id: number, entryId: number, stake: string, reason: string) =>
  send<{ ok: boolean }>('POST', `/${id}/entries/${entryId}/stake`, { stake, reason })
export const setComboStake = (id: number, rowId: number, stake: string, reason: string) =>
  send<{ ok: boolean }>('POST', `/${id}/combos/${rowId}/stake`, { stake, reason })
export const checkCombo = (id: number, entryIds: number[], quota: string | null) => send<ComboCheck>('POST', `/${id}/combos/check`, { entry_ids: entryIds, quota })
export const addCombo = (id: number, entryIds: number[], quota: string | null, bookmaker: string) =>
  send<{ added: ComboCheck & { row_id: number } }>('POST', `/${id}/combos`, { entry_ids: entryIds, quota, bookmaker })
export const getComboOptions = (id: number) => request<ComboOptions>(`/${id}/combo-options`)
export const removeCombo = (id: number, rowId: number, reason: string) =>
  send<{ removed: boolean }>('POST', `/${id}/combos/${rowId}/remove`, { reason })
/** Controlla le partite in corso se l'ultimo controllo è vecchio: una sola chiamata per tutti ogni 2 minuti. */
export const refreshLive = (manual = false) =>
  send<ProgRefresh & { checked: boolean; settled: number; reason: string | null }>('POST', `/refresh${manual ? '?manual=true' : ''}`)
export const removeEntry = (id: number, entryId: number, reason: string) => send<{ removed: boolean }>('POST', `/${id}/entries/${entryId}/remove`, { reason })
export const requestPct = (id: number, pct: number) => send<{ ok: boolean }>('POST', `/${id}/pct-request`, { pct })
export const approvePct = (id: number) => send<{ ok: boolean }>('POST', `/${id}/pct-approve`)
/** Percentuale cambiata dall'amministratore durante il mese (30/12/2026): vale dalla prossima giocata. */
export const setPct = (id: number, pct: number) => send<{ ok: boolean }>('POST', `/${id}/pct`, { pct })
/** Fine mese (30/12/2026): «Riporta a 1.000 €» o «Continua con la cassa attuale», solo amministratore. */
export const chooseCapital = (id: number, choice: CapitalKind) => send<{ ok: boolean }>('POST', `/${id}/capital`, { choice })
export const getCapital = () => request<CapitalRegister>('', undefined, '/api/analyst-journal/capital')
export const setProgressionStatus = (id: number, action: 'pause' | 'resume' | 'close') => send<{ status: ProgStatus }>('POST', `/${id}/${action}`)
export const openProgression = (userId: number, initialBank: string, pct: number, startMonth: string | null = null) =>
  send<{ id: number }>('POST', '', { user_id: userId, initial_bank: initialBank, pct, start_month: startMonth })
export const approveMonth = (monthId: number) => send<{ id: number; status: string }>('POST', `/months/${monthId}/approve`)
export const saveProgRules = (rules: Partial<ProgRules>) => send<{ rules: ProgRules }>('PATCH', '/rules', rules)
/** Tetto di giocate al giorno di un analista (dal 30/12/2026 solo un avviso): null o vuoto = nessun tetto. */
export const setDayLimit = (userId: number, limit: number | null) => send<{ user_id: number; limit: number | null }>('PATCH', '/day-limits', { user_id: userId, limit })

/** "1024" -> "1.024" */
export function thousands(digits: string): string {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, '.')
}

/** "1024.24" -> "1.024,24" */
export function eur(v: string | number | null | undefined, signed = false): string {
  if (v === null || v === undefined || v === '') return '—'
  const n = typeof v === 'number' ? v : Number(v)
  if (!Number.isFinite(n)) return '—'
  // a mano: il formato it-IT del browser non mette il punto nei numeri a 4 cifre (1024,24 invece di 1.024,24)
  const [int, dec] = Math.abs(n).toFixed(2).split('.')
  const s = `${thousands(int)},${dec}`
  const sign = n < 0 ? '−' : signed && n > 0 ? '+' : ''
  return `${sign}${s} €`
}

export function quotaText(v: string | number): string {
  return Number(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const MONTHS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']

/** "2026-12-01" -> "dicembre 2026" */
export function monthName(iso: string, withYear = true): string {
  const [y, m] = iso.split('-').map(Number)
  return withYear ? `${MONTHS[m - 1]} ${y}` : MONTHS[m - 1]
}

export function nextMonthName(iso: string): string {
  const [y, m] = iso.split('-').map(Number)
  return MONTHS[m % 12] + (m === 12 ? ` ${y + 1}` : '')
}

export function prevMonthName(iso: string): string {
  const [, m] = iso.split('-').map(Number)
  return MONTHS[(m + 10) % 12]
}

export function dayShort(iso: string): string {
  const [, m, d] = iso.split('-')
  return `${d}/${m}`
}
