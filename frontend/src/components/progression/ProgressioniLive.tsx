import { useCallback, useEffect, useMemo, useState, type CSSProperties, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { getBoard, type Board, type BoardAnalyst, type BoardLeg, type BoardRow } from '../../lib/progressionLiveApi'
import { eur, quotaText } from '../../lib/progressionApi'
import { PushPanel } from './PushPanel'
import { clvPct, PaperTag, WarnList } from './Doppie'
import { SegniTag } from './SegniPanel'
import { usePushState } from './usePushState'

/** «Progressioni live» in cima alla home (09/12/2026): le giocate in progressione di Giovanni e Cristian in card,
 *  divise in «In campo», «Da giocare» e «Chiuse», con i loghi delle squadre, minuto e punteggio (aggiornati dal cron
 *  ogni 10 minuti) e il riepilogo di ogni analista. Si ricarica da sola ogni minuto mentre la pagina è aperta. */

const REFRESH_MS = 60_000
const ANALYST_COLORS = ['#0b5d3b', '#2f54d4', '#c2410c', '#7c3aed', '#0e7490']
const ROME = 'Europe/Rome'

/* ---------------------------------------------------------------- tempi */

function romeDay(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: ROME, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
}

function hhmm(d: Date): string {
  return new Intl.DateTimeFormat('it-IT', { timeZone: ROME, hour: '2-digit', minute: '2-digit' }).format(d)
}

/** «Oggi», «Domani», «Ieri» o «mer 10/12». */
function dayWord(d: Date, now: Date): string {
  const day = romeDay(d)
  const today = romeDay(now)
  const shift = (n: number) => romeDay(new Date(now.getTime() + n * 86_400_000))
  if (day === today) return 'Oggi'
  if (day === shift(1)) return 'Domani'
  if (day === shift(-1)) return 'Ieri'
  return new Intl.DateTimeFormat('it-IT', { timeZone: ROME, weekday: 'short', day: 'numeric', month: 'numeric' }).format(d)
}

function countdown(ko: Date, now: Date): string {
  const min = Math.round((ko.getTime() - now.getTime()) / 60_000)
  if (min <= 1) return 'sta per iniziare'
  if (min < 60) return `tra ${min} min`
  const h = Math.floor(min / 60)
  const m = min % 60
  if (h < 24) return m ? `tra ${h} h ${m} min` : `tra ${h} h`
  const d = Math.round(h / 24)
  return d === 1 ? 'tra 1 giorno' : `tra ${d} giorni`
}

/* ---------------------------------------------------------------- pezzi */

function initials(name: string): string {
  const parts = name.replace(/[^\p{L}\s]/gu, ' ').trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return '?'
  return (parts.length === 1 ? parts[0].slice(0, 2) : parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

function TeamLogo({ src, name, size = 28 }: { src: string | null; name: string; size?: number }) {
  const [broken, setBroken] = useState(false)
  const style = { width: size, height: size } as CSSProperties
  if (!src || broken) {
    return (
      <span
        style={{ ...style, fontSize: Math.max(10, Math.round(size * 0.36)) }}
        className="inline-flex shrink-0 items-center justify-center rounded-full bg-surface-2 font-semibold text-muted ring-1 ring-line"
        aria-hidden
      >
        {initials(name)}
      </span>
    )
  }
  return (
    <img
      src={src}
      alt=""
      width={size}
      height={size}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setBroken(true)}
      style={style}
      className="shrink-0 object-contain"
    />
  )
}

function AnalystDot({ name, color, size = 22 }: { name: string; color: string; size?: number }) {
  return (
    <span
      title={name}
      style={{ width: size, height: size, background: color, fontSize: Math.round(size * 0.48) }}
      className="inline-flex shrink-0 items-center justify-center rounded-full font-bold text-white"
    >
      {name.charAt(0).toUpperCase()}
    </span>
  )
}

function AnalystTag({ name, color }: { name: string; color: string }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5 text-[13px] font-semibold text-ink">
      <AnalystDot name={name} color={color} size={20} />
      <span className="truncate">{name}</span>
    </span>
  )
}

/** Segni in prova o doppia sulla carta: nessun euro vero. */
const isPaper = (r: BoardRow) => r.segni_mode === 'carta' || Boolean(r.paper)

function MarketLine({ r }: { r: BoardRow }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="rounded-lg bg-brand-tint px-2 py-0.5 text-[13px] font-semibold text-brand">{r.market_label}</span>
      <span className="text-[13px] font-semibold tabular-nums text-ink">@{quotaText(r.quota)}</span>
      <span className="text-[13px] tabular-nums text-muted">· {eur(r.stake)}</span>
      {r.is_exception ? <span className="rounded-lg bg-warn-bg px-1.5 py-0.5 text-[12px] font-semibold text-warn">eccezione</span> : null}
      {r.segni_label ? <SegniTag label={r.segni_label} /> : null}
      {isPaper(r) ? <PaperTag text={r.legs?.length ? 'Sulla carta' : 'Prova'} /> : null}
    </div>
  )
}

function SectionHead({ title, count, children }: { title: string; count: number; children?: ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-2 px-1">
      <h3 className="flex items-center gap-2 text-[13px] font-semibold uppercase tracking-wide text-muted">
        {title}
        <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[12px] font-semibold tabular-nums text-ink">{count}</span>
      </h3>
      {children}
    </div>
  )
}

/* ---------------------------------------------------------------- card */

const LEG_TONE: Record<string, string> = { vinta: 'text-brand', persa: 'text-loss', nulla: 'text-muted', in_corso: 'text-ink' }

/** Una gara della doppia (12/12/2026): loghi, punteggio o orario, segno e quota. */
function LegLine({ l, now }: { l: BoardLeg; now: Date }) {
  const w = l.watch
  const ko = l.kickoff ? new Date(l.kickoff) : null
  const score = l.result_ft ?? w?.score ?? null
  const when = l.state !== 'in_corso' ? { vinta: 'vinta', persa: 'persa', nulla: 'nulla, vale 1' }[l.state] : w?.in_play ? (w.status === 'HT' ? 'intervallo' : w.minute != null ? `${w.minute}'` : w.status_label) : ko ? `${dayWord(ko, now)} ${hhmm(ko)}` : ''
  return (
    <li className="min-w-0">
      <p className="flex min-w-0 items-center gap-1.5 text-[14px] font-medium text-ink">
        <TeamLogo src={l.home_logo ?? null} name={l.home_team} size={18} />
        <span className="truncate">{l.home_team}</span>
        <span className="shrink-0 rounded-md bg-surface-2 px-1.5 text-[13px] font-bold tabular-nums">{score ?? '–'}</span>
        <span className="truncate">{l.away_team}</span>
        <TeamLogo src={l.away_logo ?? null} name={l.away_team} size={18} />
      </p>
      <p className="mt-0.5 truncate text-[12px] text-muted">
        {l.market_label} @{quotaText(l.quota)} · <span className={`font-semibold ${LEG_TONE[l.state] ?? ''}`}>{when}</span>
      </p>
    </li>
  )
}

/** Doppia «In campo» o «Da giocare». */
function ComboCard({ r, color, now }: { r: BoardRow; color: string; now: Date }) {
  const ko = r.kickoff ? new Date(r.kickoff) : null
  return (
    <article className="rounded-3xl border border-line bg-surface p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <AnalystTag name={r.user_name ?? 'Analista'} color={color} />
        {ko && ko > now ? <span className="shrink-0 text-[12px] font-semibold text-brand">{countdown(ko, now)}</span> : null}
      </div>
      <ul className="mt-3 space-y-2">
        {(r.legs ?? []).map((l) => (
          <LegLine key={l.entry_id} l={l} now={now} />
        ))}
      </ul>
      <div className="mt-3 border-t border-line pt-3">
        <MarketLine r={{ ...r, market_label: 'DOPPIA' }} />
      </div>
    </article>
  )
}

function LivePill({ r }: { r: BoardRow }) {
  const w = r.watch
  if (w?.in_play) {
    const text = w.status === 'HT' ? 'Intervallo' : w.minute != null ? `${w.minute}'` : w.status_label
    return (
      <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-loss-bg px-2.5 py-1 text-[12px] font-bold text-loss">
        <span className="relative flex h-2 w-2" aria-hidden>
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-60" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-current" />
        </span>
        LIVE {text}
      </span>
    )
  }
  const label = w?.finished ? 'Finita · esito in arrivo' : w ? w.status_label : 'Iniziata · punteggio in arrivo'
  return <span className="shrink-0 rounded-full bg-wait-bg px-2.5 py-1 text-[12px] font-semibold text-wait">{label}</span>
}

function TeamSide({ name, logo }: { name: string; logo: string | null }) {
  return (
    <div className="flex min-w-0 flex-col items-center gap-1.5 text-center">
      <TeamLogo src={logo} name={name} size={40} />
      <span className="line-clamp-2 text-[13px] font-semibold leading-tight text-ink">{name}</span>
    </div>
  )
}

function LiveCard({ r, color }: { r: BoardRow; color: string }) {
  const w = r.watch
  const [h, a] = (w?.score ?? '').split('-')
  const trend = w?.trend
  const bar = trend === 'won' ? 'bg-brand' : trend === 'lost' ? 'bg-loss' : 'bg-line'
  return (
    <article className="relative overflow-hidden rounded-3xl border border-line bg-surface p-4 shadow-card">
      <span className={`absolute inset-x-0 top-0 h-1 ${bar}`} aria-hidden />
      <div className="flex items-center justify-between gap-2">
        <AnalystTag name={r.user_name ?? 'Analista'} color={color} />
        <LivePill r={r} />
      </div>
      <p className="mt-2 flex min-w-0 items-center gap-1.5 text-[12px] text-muted">
        {r.league_logo ? <TeamLogo src={r.league_logo} name={r.league_name ?? ''} size={16} /> : null}
        <span className="truncate">
          {r.league_name}
          {r.country_name ? ` · ${r.country_name}` : ''}
        </span>
      </p>
      <div className="mt-3 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
        <TeamSide name={r.home_team} logo={r.home_logo} />
        <div className="px-1 text-center">
          {w?.score ? (
            <p className="text-[30px] font-bold leading-none tabular-nums text-ink">
              {h}
              <span className="px-1 text-muted">–</span>
              {a}
            </p>
          ) : (
            <p className="text-[18px] font-semibold text-muted">vs</p>
          )}
          {r.kickoff ? <p className="mt-1 text-[12px] text-muted">via {hhmm(new Date(r.kickoff))}</p> : null}
        </div>
        <TeamSide name={r.away_team} logo={r.away_logo} />
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <MarketLine r={r} />
        {trend ? (
          <span className={`text-[13px] font-semibold ${trend === 'won' ? 'text-brand' : 'text-loss'}`}>
            {trend === 'won' ? 'Per ora vinta' : 'Per ora persa'}
          </span>
        ) : null}
      </div>
    </article>
  )
}

function UpcomingCard({ r, color, now }: { r: BoardRow; color: string; now: Date }) {
  const ko = r.kickoff ? new Date(r.kickoff) : null
  return (
    <article className="flex gap-3 rounded-3xl border border-line bg-surface p-3.5 shadow-card">
      <div className="flex w-[64px] shrink-0 flex-col items-center justify-center rounded-2xl bg-surface-2 px-1 py-2 text-center">
        <span className="text-[12px] font-semibold text-muted">{ko ? dayWord(ko, now) : '—'}</span>
        <span className="text-[18px] font-bold leading-tight tabular-nums text-ink">{ko ? hhmm(ko) : '--:--'}</span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <AnalystTag name={r.user_name ?? 'Analista'} color={color} />
          {ko ? <span className="shrink-0 text-[12px] font-semibold text-brand">{countdown(ko, now)}</span> : null}
        </div>
        <div className="mt-2 space-y-1">
          <p className="flex min-w-0 items-center gap-2 text-[14px] font-medium text-ink">
            <TeamLogo src={r.home_logo} name={r.home_team} size={20} />
            <span className="truncate">{r.home_team}</span>
          </p>
          <p className="flex min-w-0 items-center gap-2 text-[14px] font-medium text-ink">
            <TeamLogo src={r.away_logo} name={r.away_team} size={20} />
            <span className="truncate">{r.away_team}</span>
          </p>
        </div>
        <p className="mt-1 truncate text-[12px] text-muted">{r.league_name}</p>
        <div className="mt-2">
          <MarketLine r={r} />
        </div>
      </div>
    </article>
  )
}

const CLOSED_STYLE: Record<string, { label: string; badge: string; bar: string }> = {
  vinta: { label: 'Vinta', badge: 'bg-win-bg text-win', bar: 'bg-brand' },
  persa: { label: 'Persa', badge: 'bg-loss-bg text-loss', bar: 'bg-loss' },
  nulla: { label: 'Nulla', badge: 'bg-wait-bg text-wait', bar: 'bg-line' },
  in_corso: { label: 'In corso', badge: 'bg-brand-tint text-brand', bar: 'bg-line' },
}

function ClosedRow({ r, color, now }: { r: BoardRow; color: string; now: Date }) {
  const st = CLOSED_STYLE[r.state] ?? CLOSED_STYLE.nulla
  const ko = r.kickoff ? new Date(r.kickoff) : null
  const profit = r.profit == null ? null : Number(r.profit)
  return (
    <li className="relative flex gap-3 overflow-hidden rounded-2xl border border-line bg-surface py-3 pl-4 pr-3">
      <span className={`absolute inset-y-0 left-0 w-1 ${st.bar}`} aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <AnalystDot name={r.user_name ?? 'A'} color={color} size={18} />
          <span className="truncate text-[12px] text-muted">
            {r.user_name} · {ko ? `${dayWord(ko, now)} ${hhmm(ko)}` : r.day}
          </span>
        </div>
        {r.legs?.length ? (
          <ul className="mt-1.5 space-y-1.5">
            {r.legs.map((l) => (
              <LegLine key={l.entry_id} l={l} now={now} />
            ))}
          </ul>
        ) : (
          <p className="mt-1.5 flex min-w-0 items-center gap-1.5 text-[14px] font-medium text-ink">
            <TeamLogo src={r.home_logo} name={r.home_team} size={18} />
            <span className="truncate">{r.home_team}</span>
            <span className="shrink-0 rounded-md bg-surface-2 px-1.5 text-[13px] font-bold tabular-nums">{r.result_ft ?? '–'}</span>
            <span className="truncate">{r.away_team}</span>
            <TeamLogo src={r.away_logo} name={r.away_team} size={18} />
          </p>
        )}
        <p className="mt-1 flex min-w-0 items-center gap-1.5 text-[13px] text-muted">
          <span className="truncate">
            {r.legs?.length ? 'DOPPIA' : r.market_label} @{quotaText(r.quota)} · {eur(r.stake)}
          </span>
          {r.segni_label ? <SegniTag label={r.segni_label} /> : null}
          {isPaper(r) ? <PaperTag text={r.legs?.length ? 'Sulla carta' : 'Prova'} /> : null}
        </p>
        {r.live_note ? <p className="truncate text-[12px] text-muted">{r.live_note}</p> : null}
      </div>
      <div className="flex shrink-0 flex-col items-end justify-between gap-1">
        <span className={`rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${st.badge}`}>{st.label}</span>
        <span className={`text-[15px] font-bold tabular-nums ${profit == null || profit === 0 ? 'text-ink' : profit > 0 ? 'text-brand' : 'text-loss'}`}>
          {eur(r.profit, true)}
        </span>
        {r.bank_after ? <span className="text-[12px] tabular-nums text-muted">cassa {eur(r.bank_after)}</span> : null}
      </div>
    </li>
  )
}

function AnalystCard({ a, color }: { a: BoardAnalyst; color: string }) {
  const month = Number(a.month_profit)
  const today = Number(a.today.profit)
  return (
    <div className="rounded-3xl border border-line bg-surface p-4 shadow-card">
      <div className="flex items-center gap-3">
        <AnalystDot name={a.name ?? 'A'} color={color} size={36} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-[15px] font-semibold text-ink">{a.name}</p>
          <p className="text-[12px] text-muted">
            {a.status_label} · {a.pct}%{a.calo_pct && Number(a.calo_pct) > 0 ? ` · calo ${a.calo_pct.replace('.', ',')}%` : ''}
          </p>
        </div>
        <div className="text-right">
          <p className="text-[12px] text-muted">{a.bank_available ? 'Cassa disponibile' : 'Cassa'}</p>
          <p className="text-[18px] font-bold leading-tight tabular-nums text-ink">{eur(a.bank_available ?? a.bank_now)}</p>
          {Number(a.exposure) > 0 ? <p className="text-[12px] tabular-nums text-muted">in gioco {eur(a.exposure)}</p> : null}
        </div>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <div className="rounded-2xl bg-surface-2 px-2.5 py-2">
          <p className="text-[12px] text-muted">Mese</p>
          <p className={`text-[14px] font-semibold tabular-nums ${month > 0 ? 'text-brand' : month < 0 ? 'text-loss' : 'text-ink'}`}>
            {a.month_profit_pct != null ? `${month > 0 ? '+' : month < 0 ? '−' : ''}${Math.abs(Number(a.month_profit_pct)).toLocaleString('it-IT')}%` : '—'}
          </p>
        </div>
        <div className="rounded-2xl bg-surface-2 px-2.5 py-2">
          <p className="text-[12px] text-muted">Oggi</p>
          <p className={`text-[14px] font-semibold tabular-nums ${today > 0 ? 'text-brand' : today < 0 ? 'text-loss' : 'text-ink'}`}>
            {a.today.closed ? eur(a.today.profit, true) : '—'}
          </p>
        </div>
        <div className="rounded-2xl bg-surface-2 px-2.5 py-2">
          <p className="text-[12px] text-muted">Giocate oggi</p>
          <p className="text-[14px] font-semibold tabular-nums text-ink">
            {a.today.plays ? `${a.today.plays} · ${a.today.won}V ${a.today.lost}P` : '0'}
          </p>
        </div>
      </div>
      <AnalystExtras a={a} />
    </div>
  )
}

/** 30/12/2026: doppie del mese, cassa di prova delle Segni, consiglio sul calo e avvisi delle ricariche. */
function AnalystExtras({ a }: { a: BoardAnalyst }) {
  const d = a.doppie
  const money = d ? Number(d.profit) : 0
  return (
    <div className="mt-3 space-y-2">
      {d ? (
        <div className="rounded-2xl bg-surface-2 px-3 py-2 text-[13px] tabular-nums text-ink">
          <p>
            <b>Doppie</b> · {d.played ? `${d.played} nel mese · ${d.won} vinte su ${d.closed}` : 'nessuna nel mese'}
            {d.expected_wins !== null ? ` · attese ${d.expected_wins.toLocaleString('it-IT', { maximumFractionDigits: 1 })}` : ''}
          </p>
          <p className="text-muted">
            Utile <span className={money > 0 ? 'text-brand' : money < 0 ? 'text-loss' : ''}>{eur(d.profit, true)}</span> · CLV {d.clv_avg === null ? 'n.d.' : clvPct(d.clv_avg)} · aperte {d.open}
            {d.open ? ` (${eur(d.open_stake)})` : ''}
          </p>
        </div>
      ) : null}
      {a.paper_bank ? (
        <p className="flex flex-wrap items-center gap-2 px-1 text-[13px] tabular-nums text-muted">
          <PaperTag /> Cassa di prova delle Segni {eur(a.paper_bank)}
        </p>
      ) : null}
      <WarnList items={[...(a.calo_advice ? [{ key: 'calo', tone: 'yellow' as const, text: a.calo_advice }] : []), ...(a.capital?.year.warnings ?? [])]} />
    </div>
  )
}

/* ---------------------------------------------------------------- blocco */

type Load = { status: 'loading' } | { status: 'ok'; data: Board; at: Date } | { status: 'error'; message: string }

export function ProgressioniLive({ isAdmin, onOpenCount }: { isAdmin: boolean; onOpenCount?: (n: number) => void }) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [now, setNow] = useState(() => new Date())
  const [who, setWho] = useState<number | 'all'>('all')
  const [showAllClosed, setShowAllClosed] = useState(false)
  const [panel, setPanel] = useState(false)
  const push = usePushState()

  const refresh = useCallback(() => {
    getBoard()
      .then((data) => {
        setLoad({ status: 'ok', data, at: new Date() })
        onOpenCount?.(data.live.length + data.upcoming.length)
      })
      .catch((e: unknown) =>
        setLoad((prev) => (prev.status === 'ok' ? prev : { status: 'error', message: e instanceof Error ? e.message : 'Errore' })),
      )
  }, [onOpenCount])

  useEffect(() => {
    refresh()
    const tick = window.setInterval(() => {
      setNow(new Date())
      if (document.visibilityState === 'visible') refresh()
    }, REFRESH_MS)
    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        setNow(new Date())
        refresh()
      }
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.clearInterval(tick)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [refresh])

  const data = load.status === 'ok' ? load.data : null
  const colors = useMemo(() => {
    const m = new Map<number, string>()
    data?.analysts.forEach((a, i) => m.set(a.user_id, ANALYST_COLORS[i % ANALYST_COLORS.length]))
    return m
  }, [data])
  const color = (uid: number) => colors.get(uid) ?? ANALYST_COLORS[0]
  const pick = <T extends { user_id: number }>(rows: T[]) => (who === 'all' ? rows : rows.filter((r) => r.user_id === who))

  const live = data ? pick(data.live) : []
  const upcoming = data ? pick(data.upcoming) : []
  const closedAll = data ? pick(data.closed) : []
  const closed = showAllClosed ? closedAll : closedAll.slice(0, 6)
  const analysts = data ? pick(data.analysts) : []

  return (
    <section className="space-y-3" aria-label="Progressioni live">
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-2">
          <h2 className="text-[18px] font-semibold text-ink sm:text-[20px]">Progressioni live</h2>
          {live.length ? (
            <span className="relative flex h-2.5 w-2.5" aria-label="partite in corso">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-loss opacity-60" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-loss" />
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setPanel(true)}
            className={`inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-[13px] font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${
              push.active ? 'bg-brand-tint text-brand' : 'border border-line bg-surface text-ink hover:bg-surface-2'
            }`}
          >
            <BellIcon />
            {push.active ? 'Notifiche attive' : 'Notifiche'}
          </button>
          <Link
            to="/progressioni"
            className="rounded-xl px-2.5 py-1.5 text-[13px] font-semibold text-brand hover:bg-brand-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
          >
            Apri →
          </Link>
        </div>
      </div>

      {load.status === 'loading' ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {[0, 1].map((i) => (
            <div key={i} className="h-[150px] animate-pulse rounded-3xl bg-surface-2" />
          ))}
        </div>
      ) : load.status === 'error' ? (
        <p className="rounded-2xl bg-warn-bg px-4 py-3 text-[13px] text-warn">Progressioni non disponibili: {load.message}</p>
      ) : !data?.has_progression ? (
        <p className="rounded-3xl border border-line bg-surface px-4 py-6 text-center text-[14px] text-muted">Nessuna progressione aperta.</p>
      ) : (
        <>
          {isAdmin && data.analysts.length > 1 ? (
            <div className="flex gap-1.5 overflow-x-auto px-1 pb-0.5" role="tablist" aria-label="Analista">
              {[{ id: 'all' as const, name: 'Tutti' }, ...data.analysts.map((a) => ({ id: a.user_id, name: a.name ?? 'Analista' }))].map((o) => (
                <button
                  key={String(o.id)}
                  type="button"
                  role="tab"
                  aria-selected={who === o.id}
                  onClick={() => setWho(o.id)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-semibold ${
                    who === o.id ? 'bg-ink text-surface' : 'border border-line bg-surface text-ink hover:bg-surface-2'
                  }`}
                >
                  {o.id !== 'all' ? <AnalystDot name={o.name} color={color(o.id)} size={16} /> : null}
                  {o.name}
                </button>
              ))}
            </div>
          ) : null}

          <div>
            <SectionHead title="In campo" count={live.length} />
            {live.length ? (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {live.map((r) =>
                  r.legs?.length ? (
                    <ComboCard key={r.row_id} r={r} color={color(r.user_id)} now={now} />
                  ) : (
                    <LiveCard key={r.row_id} r={r} color={color(r.user_id)} />
                  ),
                )}
              </div>
            ) : (
              <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13px] text-muted">Nessuna partita in corso adesso.</p>
            )}
          </div>

          <div>
            <SectionHead title="Da giocare" count={upcoming.length} />
            {upcoming.length ? (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {upcoming.map((r) =>
                  r.legs?.length ? (
                    <ComboCard key={r.row_id} r={r} color={color(r.user_id)} now={now} />
                  ) : (
                    <UpcomingCard key={r.row_id} r={r} color={color(r.user_id)} now={now} />
                  ),
                )}
              </div>
            ) : (
              <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13px] text-muted">Nessuna giocata in attesa.</p>
            )}
          </div>

          <div className={`grid grid-cols-1 gap-3 ${analysts.length > 1 ? 'md:grid-cols-2' : ''}`}>
            {analysts.map((a) => (
              <AnalystCard key={a.user_id} a={a} color={color(a.user_id)} />
            ))}
          </div>

          <div>
            <SectionHead title="Chiuse" count={closedAll.length}>
              {closedAll.length > 6 ? (
                <button type="button" onClick={() => setShowAllClosed((v) => !v)} className="text-[13px] font-semibold text-brand">
                  {showAllClosed ? 'Mostra meno' : `Mostra tutte (${closedAll.length})`}
                </button>
              ) : null}
            </SectionHead>
            {closed.length ? (
              <ul className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {closed.map((r) => (
                  <ClosedRow key={r.row_id} r={r} color={color(r.user_id)} now={now} />
                ))}
              </ul>
            ) : (
              <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13px] text-muted">Nessuna giocata chiusa negli ultimi giorni.</p>
            )}
          </div>

          <p className="px-1 text-[12px] text-muted">
            Aggiornato alle {hhmm(load.at)} · minuto e punteggio si aggiornano ogni 10 minuti circa.
          </p>
        </>
      )}

      {panel ? <PushPanel onClose={() => setPanel(false)} state={push} /> : null}
    </section>
  )
}

function BellIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
      <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
    </svg>
  )
}
