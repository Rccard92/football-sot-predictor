import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import {
  getJournalReport,
  listEntries,
  OUTCOME_LABELS,
  type JournalEntry,
  type JournalReport,
  type Outcome,
} from '../lib/analystJournalApi'
import {
  formatKickoffTime,
  getCecchinoTodayList,
  todayIsoRome,
  type CecchinoTodayListFixture,
  type CecchinoTodayListResponse,
} from '../lib/cecchinoTodayApi'
import { eur, getRecentProgRows, quotaText, type RecentProgRows, type RowState } from '../lib/progressionApi'

/** Stato della riga di progressione -> stesso badge degli esiti del Diario. */
const ROW_OUTCOME: Record<RowState, Outcome> = { in_corso: 'pending', vinta: 'won', persa: 'lost', nulla: 'void' }

/** Dashboard (05/12/2026): pagina iniziale con i colori del marchio. Due blocchi, ognuno visibile solo a chi ha la scheda
 *  da cui vengono i dati: utile dal Diario analisi (in unita', perche' le giocate non hanno ancora la puntata in euro)
 *  e partite del giorno da Cecchino Today. Nessun dato nuovo: legge le stesse API delle due schede. */

type Load<T> = { status: 'loading' } | { status: 'ok'; data: T } | { status: 'error'; message: string }

const card = 'rounded-3xl border border-line bg-surface shadow-card'
const cardTitle = 'text-[13px] font-semibold uppercase tracking-wide text-muted'

function fmtUnits(v: number | null | undefined, sign = true): string {
  if (v == null || Number.isNaN(v)) return '—'
  const s = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  if (!sign) return `${s} u`
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${s} u`
}

function fmtPct(v: number | null | undefined, sign = false): string {
  if (v == null || Number.isNaN(v)) return '—'
  const s = Math.abs(v).toLocaleString('it-IT', { maximumFractionDigits: 1 })
  return `${sign ? (v > 0 ? '+' : v < 0 ? '−' : '') : ''}${s}%`
}

function fmtQuota(v: number | null | undefined): string {
  return v == null ? '—' : v.toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function toneOf(v: number | null | undefined): string {
  if (v == null || v === 0) return 'text-ink'
  return v > 0 ? 'text-brand' : 'text-loss'
}

const MONTHS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']

function monthLabel(key: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(key)
  if (!m) return key
  const name = MONTHS[Number(m[2]) - 1] ?? key
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${m[1]}`
}

function dayLabel(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  return `${d} ${MONTHS[m - 1]?.slice(0, 3) ?? ''}`
}

function useLoad<T>(enabled: boolean, fn: () => Promise<T>, deps: unknown[]): Load<T> | null {
  const [state, setState] = useState<Load<T> | null>(enabled ? { status: 'loading' } : null)
  useEffect(() => {
    if (!enabled) {
      setState(null)
      return
    }
    let alive = true
    setState({ status: 'loading' })
    fn()
      .then((data) => alive && setState({ status: 'ok', data }))
      .catch((e: unknown) => alive && setState({ status: 'error', message: e instanceof Error ? e.message : 'Errore' }))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, ...deps])
  return state
}

/* ---------------------------------------------------------------- pezzi */

function Card({ children, className = '', style }: { children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <section className={`${card} ${className}`} style={style}>
      {children}
    </section>
  )
}

function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`animate-pulse rounded-xl bg-surface-2 ${className}`} />
}

function ErrorNote({ text }: { text: string }) {
  return <p className="rounded-2xl bg-warn-bg px-4 py-3 text-[13px] text-warn">Dati non disponibili: {text}</p>
}

function Kpi({ label, value, tone = 'text-ink', hint, accent = false }: { label: string; value: string; tone?: string; hint?: string; accent?: boolean }) {
  return (
    <div className={`${card} flex min-h-[108px] flex-col justify-between p-4 sm:p-5 ${accent ? 'ring-1 ring-brand/30' : ''}`}>
      <p className="text-[13px] text-muted">{label}</p>
      <p className={`mt-2 text-[26px] font-semibold leading-none tabular-nums sm:text-[30px] ${tone}`}>{value}</p>
      {hint ? <p className="mt-2 text-[13px] text-muted">{hint}</p> : null}
    </div>
  )
}

const OUTCOME_STYLE: Record<Outcome, string> = {
  won: 'bg-win-bg text-win',
  lost: 'bg-loss-bg text-loss',
  void: 'bg-wait-bg text-wait',
  pending: 'bg-brand-tint text-brand',
}

function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  return (
    <span className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${OUTCOME_STYLE[outcome]}`}>
      {OUTCOME_LABELS[outcome]}
    </span>
  )
}

/* ---------------------------------------------------------------- grafico */

type Point = { day: string; value: number }

function cumulativeByDay(entries: JournalEntry[]): Point[] {
  const byDay = new Map<string, number>()
  for (const e of entries) {
    if (e.outcome === 'pending' || e.profit_units == null) continue
    byDay.set(e.match_date, (byDay.get(e.match_date) ?? 0) + e.profit_units)
  }
  const days = [...byDay.keys()].sort()
  let run = 0
  return days.map((day) => {
    run += byDay.get(day) ?? 0
    return { day, value: Math.round(run * 100) / 100 }
  })
}

function ProfitChart({ points }: { points: Point[] }) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const height = 220
  const pad = { top: 16, right: 12, bottom: 26, left: 44 }
  const series = points.length === 1 ? [{ day: points[0].day, value: 0 }, ...points] : points

  const geo = useMemo(() => {
    if (!width || series.length < 2) return null
    const values = series.map((p) => p.value)
    let min = Math.min(0, ...values)
    let max = Math.max(0, ...values)
    if (max - min < 1) {
      max += 0.5
      min -= 0.5
    }
    const span = max - min
    min -= span * 0.08
    max += span * 0.08
    const w = width - pad.left - pad.right
    const h = height - pad.top - pad.bottom
    const x = (i: number) => pad.left + (i / (series.length - 1)) * w
    const y = (v: number) => pad.top + (1 - (v - min) / (max - min)) * h
    const line = series.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ')
    const area = `${line} L${x(series.length - 1).toFixed(1)},${y(0).toFixed(1)} L${x(0).toFixed(1)},${y(0).toFixed(1)} Z`
    const ticks = [max - span * 0.08, 0, min + span * 0.08].filter((v, i, a) => a.findIndex((o) => Math.abs(o - v) < span * 0.15) === i)
    const labelIdx = series.length <= 4 ? series.map((_, i) => i) : [0, Math.floor((series.length - 1) / 2), series.length - 1]
    return { x, y, line, area, ticks, labelIdx }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, series])

  const last = series[series.length - 1]?.value ?? 0
  const stroke = last >= 0 ? 'var(--c-brand)' : 'var(--c-loss-text)'

  return (
    <div ref={wrapRef} className="w-full">
      {geo ? (
        <svg width={width} height={height} role="img" aria-label={`Utile cumulato: ${fmtUnits(last)}`} className="block">
          <defs>
            <linearGradient id="ck-profit-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--c-brand)" stopOpacity="0.22" />
              <stop offset="100%" stopColor="var(--c-brand)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {geo.ticks.map((t) => (
            <g key={t}>
              <line
                x1={pad.left}
                x2={width - pad.right}
                y1={geo.y(t)}
                y2={geo.y(t)}
                stroke="var(--c-border)"
                strokeDasharray={t === 0 ? undefined : '3 4'}
              />
              <text x={pad.left - 8} y={geo.y(t) + 4} textAnchor="end" fontSize="12" fill="var(--c-text-muted)">
                {t === 0 ? '0' : `${t > 0 ? '+' : '−'}${Math.abs(t).toFixed(1)}`}
              </text>
            </g>
          ))}
          <path d={geo.area} fill="url(#ck-profit-fill)" />
          <path d={geo.line} fill="none" stroke={stroke} strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />
          <circle cx={geo.x(series.length - 1)} cy={geo.y(last)} r={4.5} fill={stroke} stroke="var(--c-surface)" strokeWidth={2} />
          {geo.labelIdx.map((i) => (
            <text
              key={i}
              x={geo.x(i)}
              y={height - 6}
              fontSize="12"
              fill="var(--c-text-muted)"
              textAnchor={i === 0 ? 'start' : i === series.length - 1 ? 'end' : 'middle'}
            >
              {dayLabel(series[i].day)}
            </text>
          ))}
        </svg>
      ) : (
        <div style={{ height }} className="flex items-center justify-center text-[13px] text-muted">
          {series.length < 2 ? 'Il grafico compare dopo le prime giocate chiuse.' : ''}
        </div>
      )}
    </div>
  )
}

/* ---------------------------------------------------------------- partite */

type FlatFixture = CecchinoTodayListFixture & { league: string; country: string }

function flattenFixtures(res: CecchinoTodayListResponse): FlatFixture[] {
  const out: FlatFixture[] = []
  for (const c of res.countries) {
    for (const l of c.leagues) {
      for (const f of l.fixtures) out.push({ ...f, league: l.league_name, country: c.country_name })
    }
  }
  return out
}

function pickFixtures(all: FlatFixture[], limit: number): FlatFixture[] {
  const order = (f: FlatFixture) => (f.status === 'live' ? 0 : f.status === 'upcoming' ? 1 : 2)
  return all
    .filter((f) => !f.reserve_team && (f.status === 'live' || f.status === 'upcoming'))
    .sort((a, b) => order(a) - order(b) || (a.kickoff ?? '').localeCompare(b.kickoff ?? ''))
    .slice(0, limit)
}

function scoreText(f: FlatFixture): string | null {
  const ft = f.score?.fulltime
  if (ft?.available && ft.home != null && ft.away != null) return `${ft.home}–${ft.away}`
  return null
}

function FixtureRow({ f }: { f: FlatFixture }) {
  const live = f.status === 'live'
  const score = scoreText(f)
  const pred = f.cecchino_recommended_prediction
  const hasPick = pred && pred.status !== 'pending' && pred.market
  return (
    <li className="flex items-center gap-3 rounded-2xl px-2 py-2.5 hover:bg-surface-2">
      <div className="w-12 shrink-0 text-center">
        {live ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-warn-bg px-2 py-0.5 text-[12px] font-semibold text-warn">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" aria-hidden />
            Live
          </span>
        ) : (
          <span className="text-[14px] font-semibold tabular-nums text-ink">{formatKickoffTime(f.kickoff)}</span>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[14px] font-medium text-ink">
          {f.home_team_name} <span className="text-muted">–</span> {f.away_team_name}
        </p>
        <p className="truncate text-[13px] text-muted">
          {f.league} · {f.country}
        </p>
      </div>
      {live && score ? (
        <span className="shrink-0 rounded-xl bg-surface-2 px-2.5 py-1 text-[14px] font-semibold tabular-nums text-ink">{score}</span>
      ) : hasPick ? (
        <span className="max-w-[40%] shrink-0 truncate rounded-xl bg-brand-tint px-2.5 py-1 text-[13px] font-semibold text-brand">{pred.label}</span>
      ) : null}
    </li>
  )
}

function Chip({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className={`flex min-w-0 flex-col rounded-2xl px-3 py-2 ${tone}`}>
      <span className="text-[20px] font-semibold leading-tight tabular-nums">{value}</span>
      <span className="truncate text-[12px] font-medium">{label}</span>
    </div>
  )
}

/* ---------------------------------------------------------------- pagina */

function greeting(): string {
  const h = Number(new Intl.DateTimeFormat('it-IT', { hour: 'numeric', hour12: false, timeZone: 'Europe/Rome' }).format(new Date()))
  if (h < 13) return 'Buongiorno'
  if (h < 18) return 'Buon pomeriggio'
  return 'Buonasera'
}

function todayLong(): string {
  const s = new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Rome' }).format(new Date())
  return s.charAt(0).toUpperCase() + s.slice(1)
}

export function DashboardPage() {
  const { canSee, isAdmin, me } = useAuth()
  const showDiario = canSee('diario-analisi')
  const showToday = canSee('cecchino-today')
  const today = todayIsoRome()

  const report = useLoad<JournalReport>(showDiario, () => getJournalReport(), [])
  const entries = useLoad<JournalEntry[]>(showDiario, () => listEntries().then((r) => r.entries), [])
  const fixtures = useLoad<CecchinoTodayListResponse>(
    showToday,
    () => getCecchinoTodayList({ date: today, timezone: 'Europe/Rome' }),
    [today],
  )

  // 06/12/2026: riquadro «In progressione» e «In gioco adesso» dalle giocate in progressione, non da tutto il Diario
  const prog = useLoad<RecentProgRows>(showDiario, () => getRecentProgRows(), [])
  // l'accesso amministratore d'emergenza non ha un utente: e' Antonio
  const name = me?.user?.first_name?.trim() || (me?.kind === 'emergency_admin' ? 'Antonio' : undefined)
  const total = report?.status === 'ok' ? report.data.total : null
  const monthKey = today.slice(0, 7)
  const month = report?.status === 'ok' ? report.data.months.find((m) => m.month === monthKey) ?? null : null
  const months = report?.status === 'ok' ? report.data.months.slice(0, 6) : []
  const entryList = entries?.status === 'ok' ? entries.data : []
  const points = useMemo(() => cumulativeByDay(entryList), [entryList])

  const flat = useMemo(() => (fixtures?.status === 'ok' ? flattenFixtures(fixtures.data) : []), [fixtures])
  const next = useMemo(() => pickFixtures(flat, 8), [flat])
  const summary = fixtures?.status === 'ok' ? fixtures.data.summary : null

  return (
    <div className="ck-enter mx-auto w-full max-w-[1240px] space-y-4 sm:space-y-5">
      <header style={{ '--d': 0 } as CSSProperties} className="px-1 pt-1">
        <p className="text-[13px] text-muted">{todayLong()}</p>
        <h1 className="mt-1 text-[24px] font-semibold leading-tight text-ink sm:text-[28px]">
          {greeting()}
          {name ? `, ${name}` : ''}
        </h1>
        <p className="mt-1 text-[14px] text-muted">
          {showDiario
            ? isAdmin
              ? 'Come stanno andando le giocate di tutti gli analisti, e le partite di oggi.'
              : 'Come stanno andando le tue giocate, e le partite di oggi.'
            : 'Le partite di oggi.'}
        </p>
      </header>

      {showDiario ? (
        <div style={{ '--d': 1 } as CSSProperties} className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          {report?.status === 'ok' ? (
            <>
              <Kpi
                accent
                label="Utile totale"
                value={fmtUnits(total?.profit_units)}
                tone={toneOf(total?.profit_units)}
                hint={total?.roi_units_pct != null ? `Resa ${fmtPct(total.roi_units_pct, true)}` : undefined}
              />
              <Kpi
                label={`Utile di ${MONTHS[Number(monthKey.slice(5)) - 1]}`}
                value={fmtUnits(month?.profit_units ?? 0)}
                tone={toneOf(month?.profit_units)}
                hint={month ? `${month.settled} chiuse` : 'Nessuna giocata chiusa'}
              />
              <Kpi
                label="Giocate vinte"
                value={fmtPct(total?.win_pct)}
                hint={total ? `${total.won} su ${total.won + total.lost} · quota media ${fmtQuota(total.avg_quota)}` : undefined}
              />
              <Kpi
                label="In gioco adesso"
                value={prog?.status === 'ok' ? String(prog.data.open_count) : '—'}
                hint={prog?.status === 'ok' ? (prog.data.open_count === 1 ? 'giocata aperta in progressione' : 'giocate aperte in progressione') : undefined}
              />
            </>
          ) : report?.status === 'error' ? (
            <div className="col-span-2 lg:col-span-4">
              <ErrorNote text={report.message} />
            </div>
          ) : (
            [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[108px] rounded-3xl" />)
          )}
        </div>
      ) : null}

      {showDiario ? (
        <div style={{ '--d': 2 } as CSSProperties} className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <Card className="p-4 sm:p-5 lg:col-span-8">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className={cardTitle}>Andamento dell'utile</h2>
              <p className={`text-[14px] font-semibold tabular-nums ${toneOf(total?.profit_units)}`}>{fmtUnits(total?.profit_units)}</p>
            </div>
            {entries?.status === 'ok' ? (
              <ProfitChart points={points} />
            ) : entries?.status === 'error' ? (
              <ErrorNote text={entries.message} />
            ) : (
              <Skeleton className="h-[220px]" />
            )}
            <p className="mt-2 text-[13px] text-muted">In unità: 1 u = una puntata. Contano solo le giocate chiuse.</p>
          </Card>

          <Card className="p-4 sm:p-5 lg:col-span-4">
            <h2 className={`${cardTitle} mb-3`}>Mese per mese</h2>
            {report?.status === 'ok' ? (
              months.length ? (
                <ul className="divide-y divide-line">
                  {months.map((m) => (
                    <li key={m.month} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-[14px] font-medium text-ink">{monthLabel(m.month)}</p>
                        <p className="text-[13px] text-muted">
                          {m.won}V · {m.lost}P{m.void ? ` · ${m.void}N` : ''} · {fmtPct(m.win_pct)}
                        </p>
                      </div>
                      <span className={`shrink-0 text-[14px] font-semibold tabular-nums ${toneOf(m.profit_units)}`}>{fmtUnits(m.profit_units)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[14px] text-muted">Ancora nessuna giocata.</p>
              )
            ) : report?.status === 'error' ? (
              <ErrorNote text={report.message} />
            ) : (
              <div className="space-y-2">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-11" />
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      <div style={{ '--d': 3 } as CSSProperties} className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {showToday ? (
          <Card className={`p-4 sm:p-5 ${showDiario ? 'lg:col-span-7' : 'lg:col-span-12'}`}>
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className={cardTitle}>Partite di oggi</h2>
              <Link
                to="/cecchino-today"
                className="rounded-xl px-2.5 py-1.5 text-[13px] font-semibold text-brand hover:bg-brand-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
              >
                Apri Cecchino Today →
              </Link>
            </div>
            {fixtures?.status === 'ok' && summary ? (
              <>
                <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <Chip label="In corso" value={summary.live_count} tone="bg-warn-bg text-warn" />
                  <Chip label="Da giocare" value={summary.upcoming_count} tone="bg-brand-tint text-brand" />
                  <Chip label="Finite" value={summary.finished_count} tone="bg-wait-bg text-wait" />
                  <Chip label="In lista" value={summary.eligible_count} tone="bg-surface-2 text-ink" />
                </div>
                {next.length ? (
                  <ul className="-mx-2">
                    {next.map((f) => (
                      <FixtureRow key={f.today_fixture_id} f={f} />
                    ))}
                  </ul>
                ) : (
                  <p className="py-6 text-center text-[14px] text-muted">
                    {fixtures.data.is_scanned ? 'Per oggi le partite sono finite.' : 'La giornata non è ancora stata letta.'}
                  </p>
                )}
              </>
            ) : fixtures?.status === 'error' ? (
              <ErrorNote text={fixtures.message} />
            ) : (
              <div className="space-y-2">
                <Skeleton className="h-14" />
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-12" />
                ))}
              </div>
            )}
          </Card>
        ) : null}

        {showDiario ? (
          <Card className={`p-4 sm:p-5 ${showToday ? 'lg:col-span-5' : 'lg:col-span-12'}`}>
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className={cardTitle}>In progressione</h2>
              <Link
                to="/progressioni"
                className="rounded-xl px-2.5 py-1.5 text-[13px] font-semibold text-brand hover:bg-brand-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
              >
                Apri le Progressioni →
              </Link>
            </div>
            {prog?.status === 'ok' ? (
              prog.data.rows.length ? (
                <ul className="-mx-2">
                  {prog.data.rows.map((r) => {
                    const profit = r.profit === null ? null : Number(r.profit)
                    return (
                      <li key={r.row_id} className="flex items-center gap-3 rounded-2xl px-2 py-2.5 hover:bg-surface-2">
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-[14px] font-medium text-ink">
                            {r.home_team} <span className="text-muted">–</span> {r.away_team}
                          </p>
                          <p className="truncate text-[13px] text-muted">
                            {r.market_label} · {quotaText(r.quota)} · {eur(r.stake)}
                            {isAdmin && r.user_name ? ` · ${r.user_name}` : ''}
                          </p>
                          {r.live_note ? <p className="truncate text-[12px] text-muted">{r.live_note}</p> : null}
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <OutcomeBadge outcome={ROW_OUTCOME[r.state]} />
                          {profit !== null ? (
                            <span className={`text-[13px] font-semibold tabular-nums ${toneOf(profit)}`}>{eur(r.profit, true)}</span>
                          ) : (
                            <span className="text-[13px] tabular-nums text-muted">{r.kickoff ? formatKickoffTime(r.kickoff) : dayLabel(r.day)}</span>
                          )}
                        </div>
                      </li>
                    )
                  })}
                </ul>
              ) : (
                <p className="py-6 text-center text-[14px] text-muted">
                  {prog.data.has_progression ? 'Nessuna giocata in progressione questo mese.' : 'Nessuna progressione aperta.'}
                </p>
              )
            ) : prog?.status === 'error' ? (
              <ErrorNote text={prog.message} />
            ) : (
              <div className="space-y-2">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-12" />
                ))}
              </div>
            )}
          </Card>
        ) : null}
      </div>
    </div>
  )
}
