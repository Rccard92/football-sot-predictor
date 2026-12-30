/** Progressioni Segni X e Segni X PT (prompt del 16/12/2026, risposte di Giovanni del 17/12/2026).
 *  I conti li fa il server: qui solo letture e i comandi. Importi come testo con 2 decimali ("1003.00"). */

import { AdminHttpError } from './api'

function apiBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL
  if (raw === undefined || raw === null || String(raw).trim() === '') throw new Error('VITE_API_BASE_URL non configurata.')
  return String(raw).replace(/\/+$/, '')
}

const BASE = '/api/analyst-journal/segni'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${apiBase()}${BASE}${path}`, { ...init, credentials: 'include' })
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

export type SegniKind = 'X' | 'XPT'
export type SegniMode = 'reale' | 'carta'

export type SegniCycle = {
  number: number
  started_at: string | null
  ended_at: string | null
  reason: string | null
  reason_label: string | null
  bank_start: string
  bank_end: string | null
  cycle_bank: string
  base: string
  games: number
  won: number
  lost: number
  void: number
  pnl: string
  stop_win: string
  stop_loss: string
}

export type SegniRow = {
  n: number
  row_id: number
  entry_id: number
  day: string
  kickoff: string | null
  home_team: string
  away_team: string
  league_name: string | null
  market_label: string
  quota: string
  low_quota: boolean
  bookmaker: string | null
  mode: SegniMode
  stake: string
  chain_stake: string
  cycle_at_insert: number
  bank_at_insert: string
  state: 'in_corso' | 'vinta' | 'persa' | 'nulla'
  profit: string | null
  closed_at: string | null
  close_order: number | null
  cycle: number | null
  bank_after: string | null
  next_after: string | null
  cycle_closed: string | null
  clv: number | null
  closing_quota: string | null
  closing_prob: number | null
  result_ht: string | null
  result_ft: string | null
  is_exception: boolean
  exception_reason: string | null
  added_at: string | null
}

/** Dal 20/12/2026 (cassa unica): cassa, esposizione e stop sono quelli della progressione normale dell'analista;
 *  initial_bank, general_stop e le opzioni di esposizione restano solo per le progressioni senza cassa unica. */
export type SegniDetail = {
  id: number
  kind: SegniKind
  title: string
  market_key: string
  min_text: string
  closes: string
  user_id: number
  user_name: string | null
  mode: SegniMode
  /** in PROVA (30/12/2026): puntate sulla cassa di prova dell'analista, una per X e X PT */
  paper: boolean
  real_bank?: string | null
  paper_start_bank?: string | null
  paper_since?: string | null
  month_stop?: string | null
  /** vinte ed euro separati fra soldi veri e prova */
  by_mode?: Record<SegniMode, { played: number; closed: number; won: number; win_pct: number | null; profit: string }>
  paused: boolean
  manual_pause: boolean
  general_stop_hit: boolean
  resumed_at: string | null
  opened_at: string
  bank_stopped?: boolean
  cassa_unica?: boolean
  progression_id?: number | null
  initial_bank: string | null
  bank: string
  in_play: string
  available: string
  exposure_pct: string
  exposure_cap: string
  exposure_open?: string
  exposure_options: string[]
  cycle: SegniCycle & {
    games_of: number
    open?: number
    open_stake?: string
    next_stake: string
    next_if_won?: string
    next_if_lost?: string
    half: string
    quarter: string
    to_stop_win: string
    to_stop_loss: string
  }
  next_stake: string
  stake_cap: string
  general_stop: string | null
  general_stop_distance: string | null
  won: number
  lost: number
  void: number
  open: number
  expected_wins: number | null
  expected_wins_on: number
  won_with_prob: number
  clv_avg: number | null
  clv_n: number
  rows: SegniRow[]
  cycles: SegniCycle[]
  rules: Record<string, string | number>
  log?: { at: string; action: string; detail: string; user_name: string | null }[]
}

/** Riquadro vuoto (immagine 4 del 20/12): cassa del ciclo e base sulla cassa unica di oggi. */
export type SegniPreview = {
  kind: SegniKind
  title: string
  min_text: string
  mode: SegniMode
  cassa_unica: boolean
  bank: string | null
  cycle_bank: string | null
  base: string | null
  stop_win: string | null
  stop_loss: string | null
  games_of: number
}

/** Riga piccola sotto ogni analista in «Tutte le casse» (20/12/2026). */
export type SegniMini = {
  kind: SegniKind
  label: string
  empty: boolean
  mode: SegniMode
  cycle: number
  games: number
  games_of: number
  open: number
  open_stake: string
  base: string | null
  next_stake: string | null
}

export type SegniAnalyst = {
  user_id: number
  user_name: string | null
  X: SegniDetail | null
  XPT: SegniDetail | null
  previews?: Partial<Record<SegniKind, SegniPreview>>
}

export type SegniBoard = {
  analysts: SegniAnalyst[]
  is_admin: boolean
  candidates?: { user_id: number; user_name: string }[]
  day_limits?: Record<string, number>
}

export type SegniCheckItem = { key: string; label: string; ok: boolean; reason: string | null; overridable?: boolean }

export type SegniCheck = {
  kind: SegniKind
  progression_id: number
  entry_id: number
  home_team: string
  away_team: string
  market_label: string
  quota: string
  bookmaker: string | null
  kickoff: string | null
  mode: SegniMode
  stake: string
  chain_stake: string
  stake_capped: boolean
  potential_win: string
  bank: string
  in_play: string
  exposure_cap: string
  cycle: number
  cycle_base: string
  checks: SegniCheckItem[]
  ok: boolean
  blocked?: string | null
  is_exception: boolean
  exception_reason: string | null
}

/** Campo «segni» delle giocate del Diario (X e X PT). Dal 20/12/2026 entrano da sole al salvataggio:
 *  «in» la progressione Segni, «carta» con il motivo, «tolta» dall'analista con il motivo. */
export type EntrySegni = {
  kind: SegniKind
  title: string
  progression_id: number | null
  paper: boolean
  state: 'in' | 'carta' | 'tolta'
  stake: string | null
  can_remove: boolean
  reason: string | null
}

/** Dove va una X o una X PT al salvataggio (anteprima della finestra e risposta del salvataggio, 20/12/2026). */
export type SegniPlacement = {
  kind: SegniKind
  title: string
  dest: 'segni' | 'carta'
  reason: string | null
  progression_id: number | null
  stake: string | null
  mode: SegniMode | null
  opened: boolean
  needs_cap_reason: boolean
  is_exception?: boolean
  exception_reason?: string | null
}

export const previewSegni = (p: { todayFixtureId: number; marketKey: string; quota: number; exception: boolean; exceptionReason?: string }) => {
  const q = new URLSearchParams({ today_fixture_id: String(p.todayFixtureId), market_key: p.marketKey, quota: String(p.quota), exception: String(p.exception) })
  if (p.exception && p.exceptionReason?.trim()) q.set('exception_reason', p.exceptionReason.trim())
  return request<{ segni: SegniPlacement | null }>(`/preview?${q.toString()}`)
}

export const getSegniBoard = () => request<SegniBoard>('')
export const checkSegni = (kind: SegniKind, entryId: number) => request<SegniCheck>(`/${kind}/check/${entryId}`)
export const removeSegni = (kind: SegniKind, entryId: number, reason: string) => send<{ removed: boolean }>('POST', `/${kind}/entries/${entryId}/remove`, { reason })
export const setSegniExposure = (pid: number, pct: string) => send<{ exposure_pct: string }>('PATCH', `/${pid}/exposure`, { pct })
export const setSegniMode = (pid: number, mode: SegniMode) => send<{ mode: SegniMode }>('PATCH', `/${pid}/mode`, { mode })
export const setSegniPause = (pid: number, action: 'pause' | 'resume') => send<{ ok: boolean }>('POST', `/${pid}/${action}`)
