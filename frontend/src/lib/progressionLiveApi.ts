/** «Progressioni live» della home e notifiche push (09/12/2026). Importi come testo con 2 decimali ("1024.24"). */

import { AdminHttpError } from './api'
import type { CapitalCard, DoppieStats, ProgLeg, RowState } from './progressionApi'

function apiBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL
  if (raw === undefined || raw === null || String(raw).trim() === '') throw new Error('VITE_API_BASE_URL non configurata.')
  return String(raw).replace(/\/+$/, '')
}

const BASE = '/api/analyst-journal/progressions'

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

const post = <T,>(path: string, payload?: unknown) =>
  request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload ?? {}) })

export type Watch = {
  status: string
  status_label: string
  minute: number | null
  score: string | null
  seen_at: string | null
  in_play: boolean
  finished: boolean
  /** se finisse adesso: 'won' | 'lost' (solo indicazione) */
  trend: 'won' | 'lost' | null
}

export type BoardRow = {
  row_id: number
  entry_id: number
  day: string
  kickoff: string | null
  home_team: string
  away_team: string
  league_name: string | null
  country_name: string | null
  market_key: string
  market_label: string
  quota: string
  stake: string
  state: RowState
  profit: string | null
  bank_after: string | null
  user_id: number
  user_name: string | null
  progression_id: number
  home_logo: string | null
  away_logo: string | null
  league_logo: string | null
  watch: Watch | null
  result_ft: string | null
  result_ht: string | null
  settled_at: string | null
  live_note: string | null
  is_exception: boolean
  /** doppia da 2 gare (12/12/2026): loghi, minuto e punteggio stanno su ogni gara */
  kind?: 'singola' | 'doppia'
  /** doppia sulla carta: nessun euro */
  paper?: boolean
  paper_reason?: string | null
  legs?: BoardLeg[]
  /** cassa unica (20/12/2026): giocata Segni X o X PT, etichetta viola; row_id negativo */
  segni_label?: string | null
  segni_mode?: 'reale' | 'carta' | null
}

export type BoardLeg = ProgLeg & { home_logo?: string | null; away_logo?: string | null; watch: Watch | null }

export type BoardAnalyst = {
  user_id: number
  name: string | null
  full_name: string | null
  progression_id: number
  status: string
  status_label: string
  pct: string
  bank_now: string
  /** cassa chiusa meno le puntate in corso (12/12/2026) */
  bank_available?: string
  exposure?: string
  month_start_bank: string
  month_profit: string
  month_profit_pct: string | null
  calo_pct: string | null
  plays_won: number
  plays_closed: number
  open_count: number
  // Word unico del 30/12/2026
  calo_advice?: string | null
  doppie?: DoppieStats
  capital?: CapitalCard
  /** cassa di prova delle Segni, null se non c'è */
  paper_bank?: string | null
  today: { plays: number; closed: number; won: number; lost: number; profit: string }
}

export type Board = {
  now: string
  today?: string
  has_progression: boolean
  analysts: BoardAnalyst[]
  live: BoardRow[]
  upcoming: BoardRow[]
  closed: BoardRow[]
  refresh_note?: string
}

export const getBoard = () => request<Board>('/board')

/* ---------------------------------------------------------------- notifiche */

export type PushEventKind = 'added' | 'started' | 'goal' | 'settled' | 'day'

export type PushPrefs = {
  events: Record<PushEventKind, boolean>
  /** amministratori: 'all' oppure gli id degli analisti seguiti; analisti: 'self' */
  follow: 'all' | 'self' | number[]
}

export type PushRecent = { key: string; kind: string; title: string; body: string; at: string }

export type PushConfig = {
  enabled: boolean
  public_key: string | null
  prefs: PushPrefs
  is_admin: boolean
  devices: number
  analysts: { user_id: number; name: string | null }[]
  event_labels: Record<PushEventKind, string>
  recent: PushRecent[]
}

export const getPushConfig = () => request<PushConfig>('/push/config')
export const pushSubscribe = (subscription: PushSubscriptionJSON) => post<{ ok: boolean; devices: number }>('/push/subscribe', { subscription })
export const pushUnsubscribe = (endpoint: string) => post<{ ok: boolean; devices: number }>('/push/unsubscribe', { endpoint })
export const savePushPrefs = (prefs: Partial<PushPrefs>) => post<{ prefs: PushPrefs }>('/push/prefs', prefs)
export const sendPushTest = () => post<{ sent: number; failed: number; devices: number }>('/push/test')

/* ---------------------------------------------------------------- browser */

export type PushSupport = 'ok' | 'ios-home' | 'unsupported'

export function isIos(): boolean {
  const ua = navigator.userAgent
  // iPad con Safari si presenta come «Macintosh» con il tocco
  return /iPhone|iPad|iPod/.test(ua) || (ua.includes('Macintosh') && navigator.maxTouchPoints > 1)
}

export function isStandalone(): boolean {
  return window.matchMedia?.('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true
}

export function pushSupport(): PushSupport {
  const ok = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  if (isIos() && !isStandalone()) return 'ios-home'
  return ok ? 'ok' : 'unsupported'
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const pad = '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob((base64url + pad).replace(/-/g, '+').replace(/_/g, '/'))
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

export async function registration(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null
  const existing = await navigator.serviceWorker.getRegistration('/')
  return existing ?? navigator.serviceWorker.register('/sw.js', { scope: '/' })
}

export async function currentSubscription(): Promise<PushSubscription | null> {
  const reg = await registration()
  return reg ? reg.pushManager.getSubscription() : null
}

/** Chiede il permesso (deve partire da un tocco) e iscrive questo dispositivo. */
export async function enableOnThisDevice(publicKey: string): Promise<number> {
  const perm = await Notification.requestPermission()
  if (perm !== 'granted') throw new Error(perm === 'denied' ? 'Permesso negato: riattivalo dalle impostazioni del browser.' : 'Permesso non dato.')
  const reg = await registration()
  if (!reg) throw new Error('Questo browser non gestisce le notifiche.')
  await navigator.serviceWorker.ready
  let sub = await reg.pushManager.getSubscription()
  if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) })
  const out = await pushSubscribe(sub.toJSON())
  return out.devices
}

export async function disableOnThisDevice(): Promise<number | null> {
  const sub = await currentSubscription()
  if (!sub) return null
  const endpoint = sub.endpoint
  await sub.unsubscribe().catch(() => undefined)
  const out = await pushUnsubscribe(endpoint)
  return out.devices
}

/** All'apertura: se il permesso c'e' gia', riconferma l'iscrizione al server (riaccende quelle spente). */
export async function syncSubscription(): Promise<void> {
  if (pushSupport() !== 'ok' || Notification.permission !== 'granted') return
  const sub = await currentSubscription()
  if (sub) await pushSubscribe(sub.toJSON())
}
