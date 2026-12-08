import { useCallback, useEffect, useMemo, useState } from 'react'
import { CecchinoV5Panel, FoundQuote, Reticle, type ReticleMark } from '../components/cecchino/CecchinoV5Panel'
import { todayCard, todaySectionTitle, todaySkeleton } from '../components/cecchino/cecchinoTodayStyles'
import { MARKET_LABEL, V5MarketIcon } from '../components/cecchino/V5MarketIcon'
import {
  fetchV5Board,
  type V5Board,
  type V5BoardFixture,
  type V5BoardKind,
  type V5BoardLevel,
  type V5BoardPlay,
  type V5BoardStat,
} from '../lib/cecchinoV5Api'

// Pagina «Cecchino V5» (08/12/2026): solo i 16 campionati su cui lavora la V5, una card per partita con stemmi,
// icona del mercato, mirino della probabilità e livello di rischio. Cecchino Today resta com'è.
// Niente è obbligatorio: una partita senza giocate resta in elenco.

type KindFilter = 'tutte' | 'giocata' | 'singola' | 'multipla'
type Sort = 'quota' | 'orario' | 'prob'

const LABEL = 'text-[13px] text-slate-500'
const CHIP = 'inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide'
const KIND_LABEL: Record<V5BoardKind, string> = { singola: 'Singola', multipla: 'Multipla', scheda: 'Scheda' }
const LEVEL_LABEL: Record<V5BoardLevel, string> = { prudente: 'Prudente', media: 'Media', rischiosa: 'Rischiosa' }
const LEVEL_PLURAL: Record<V5BoardLevel, string> = { prudente: 'Prudenti', media: 'Medie', rischiosa: 'Rischiose' }
const LEVEL_CHIP: Record<V5BoardLevel, string> = {
  prudente: `${CHIP} bg-win-bg text-win`,
  media: `${CHIP} bg-warn-bg text-warn`,
  rischiosa: `${CHIP} bg-loss-bg text-loss`,
}
const LEVELS: V5BoardLevel[] = ['prudente', 'media', 'rischiosa']
const STATS: V5BoardStat[] = ['sot', 'shots', 'corners', 'cards', 'fouls', 'saves']
const FILTER_BASE =
  'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-1 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500'
const FILTER_ON = `${FILTER_BASE} border-brand bg-brand-tint text-brand`
const FILTER_OFF = `${FILTER_BASE} border-slate-200 bg-white text-slate-600 hover:border-slate-300`
const SELECT =
  'w-full min-w-0 sm:w-auto rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[13px] text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500'
const ARROW =
  'flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-lg font-semibold text-slate-700 hover:border-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500'

function romeToday(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(new Date())
}

function shiftDay(day: string, delta: number): string {
  const d = new Date(`${day}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + delta)
  return d.toISOString().slice(0, 10)
}

function dayLabel(day: string): string {
  const text = new Date(`${day}T12:00:00Z`).toLocaleDateString('it-IT', { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long' })
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function hour(iso: string | null): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleTimeString('it-IT', { timeZone: 'Europe/Rome', hour: '2-digit', minute: '2-digit' })
}

function pct(v: number | null | undefined): string {
  return v == null ? '–' : `${Math.round(100 * v)}%`
}

function num(v: number | null | undefined): string {
  return v == null ? '–' : v.toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

/** La quota da mostrare in grande e che cosa è: trovata dall'utente, del book al sigillo, oppure la minima. */
function quotaOf(p: V5BoardPlay): { text: string; caption: string } {
  if (p.found) return { text: num(p.found.quota), caption: 'quota trovata' }
  if (p.quota != null) return { text: num(p.quota), caption: p.bookmaker ?? 'quota del book' }
  return { text: `≥ ${num(p.min_quota)}`, caption: 'quota minima' }
}

function initials(name: string): string {
  const words = name.replace(/[^\p{L}\s]/gu, ' ').split(/\s+/).filter(Boolean)
  const text = words.length >= 2 ? words[0][0] + words[1][0] + (words[2]?.[0] ?? '') : (words[0] ?? '?').slice(0, 3)
  return text.toUpperCase()
}

/** Stemma della squadra; se l'immagine manca o non si carica, un cerchio con le iniziali. */
function Crest({ src, name, size }: { src: string | null; name: string; size: number }) {
  const [broken, setBroken] = useState(false)
  if (!src || broken) {
    return (
      <span
        className="flex shrink-0 items-center justify-center rounded-full bg-slate-100 text-[11px] font-semibold text-slate-500"
        style={{ width: size, height: size }}
        aria-hidden="true"
      >
        {size >= 32 ? initials(name) : ''}
      </span>
    )
  }
  return <img src={src} alt="" width={size} height={size} loading="lazy" className="shrink-0 object-contain" style={{ width: size, height: size }} onError={() => setBroken(true)} />
}

function Team({ name, logo }: { name: string; logo: string | null }) {
  return (
    <div className="flex min-w-0 flex-col items-center gap-1.5 text-center">
      <Crest src={logo} name={name} size={44} />
      <span className="max-w-full break-words text-sm font-semibold leading-tight text-slate-900">{name}</span>
    </div>
  )
}

function Tile({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="min-w-0 rounded-xl bg-slate-100/80 px-2.5 py-2 sm:px-3 sm:py-2.5">
      <div className="text-[11px] leading-tight text-slate-500 sm:text-[13px]">{label}</div>
      <div className="text-xl font-semibold tabular-nums text-slate-900 sm:text-2xl">{value}</div>
      {hint ? <div className="hidden text-[11px] text-slate-500 sm:block">{hint}</div> : null}
    </div>
  )
}

function ResultChip({ result }: { result: string | null }) {
  if (result === 'vinta') return <span className={`${CHIP} bg-win-bg text-win`}>vinta</span>
  if (result === 'persa') return <span className={`${CHIP} bg-loss-bg text-loss`}>persa</span>
  return null
}

function markOf(p: V5BoardPlay): ReticleMark {
  if (p.result === 'vinta') return 'won'
  if (p.result === 'persa') return 'lost'
  return 'aim'
}

type Filters = { kind: KindFilter; level: V5BoardLevel | null; stat: V5BoardStat | null }

/** Le giocate della partita che passano i filtri (tipo, rischio, mercato). */
function pool(f: V5BoardFixture, flt: Filters): V5BoardPlay[] {
  return f.plays.filter(
    (p) =>
      (flt.kind === 'singola' || flt.kind === 'multipla' ? p.kind === flt.kind : true) &&
      (flt.level ? p.level === flt.level : true) &&
      (flt.stat ? p.stat === flt.stat : true),
  )
}

/** La giocata in evidenza segue filtri e ordinamento: con «Quota più alta» quella che paga di più, con «Probabilità»
 *  la più probabile; altrimenti prima la singola, poi la multipla, poi la scheda. */
function featured(f: V5BoardFixture, flt: Filters, sort: Sort): V5BoardPlay | null {
  const plays = pool(f, flt)
  if (!plays.length) return null
  if (sort === 'orario') return plays[0]
  const key = (p: V5BoardPlay) => (sort === 'quota' ? p.best_quota : p.probability) ?? -1
  return plays.reduce((best, p) => (key(p) > key(best) ? p : best), plays[0])
}

function matches(f: V5BoardFixture, flt: Filters, league: string): boolean {
  if (league && f.league_code !== league) return false
  if (flt.kind === 'tutte' && !flt.level && !flt.stat) return true
  return pool(f, flt).length > 0
}

function ordered(rows: V5BoardFixture[], flt: Filters, sort: Sort): V5BoardFixture[] {
  const byTime = (a: V5BoardFixture, b: V5BoardFixture) => (a.kickoff_at ?? '').localeCompare(b.kickoff_at ?? '') || a.fixture_id - b.fixture_id
  if (sort === 'orario') return [...rows].sort(byTime)
  // si ordina sulla giocata in evidenza, così il numero in grande spiega la posizione della card
  const key = (f: V5BoardFixture) => {
    const p = featured(f, flt, sort)
    return (p ? (sort === 'quota' ? p.best_quota : p.probability) : null) ?? -1
  }
  return [...rows].sort((a, b) => key(b) - key(a) || byTime(a, b))
}

/** Le altre giocate della partita, raggruppate per mercato: icona e quante sono. */
function others(f: V5BoardFixture, top: V5BoardPlay | null): { stat: V5BoardStat | null; n: number }[] {
  const counts = new Map<V5BoardStat | null, number>()
  for (const p of f.plays) if (!top || p.play_id !== top.play_id) counts.set(p.stat, (counts.get(p.stat) ?? 0) + 1)
  return [...counts.entries()].map(([stat, n]) => ({ stat, n }))
}

const FINISHED = ['FT', 'AET', 'PEN']
const NOT_PLAYED = ['PST', 'CANC', 'ABD', 'AWD', 'WO', 'TBD']
type Phase = 'prima' | 'in_corso' | 'vinta' | 'persa' | 'finita'

/** Stato della partita per il contorno della card: in corso, oppure finita con la giocata in evidenza vinta o persa. */
function phaseOf(f: V5BoardFixture, top: V5BoardPlay | null, now: number): Phase {
  if (FINISHED.includes(f.status)) return top?.result === 'vinta' ? 'vinta' : top?.result === 'persa' ? 'persa' : 'finita'
  if (NOT_PLAYED.includes(f.status)) return 'prima'
  const kickoff = f.kickoff_at ? new Date(f.kickoff_at).getTime() : Number.POSITIVE_INFINITY
  return f.status !== 'NS' || kickoff <= now ? 'in_corso' : 'prima'
}

// contorno: arancio = partita iniziata, verde = finita e vinta, rosso = finita e persa
const PHASE_RING: Record<Phase, string> = {
  prima: '',
  in_corso: 'ring-2 ring-amber-400',
  vinta: 'ring-2 ring-emerald-500',
  persa: 'ring-2 ring-rose-500',
  finita: '',
}

function FixtureCard({
  f,
  top,
  open,
  now,
  onToggle,
  onChanged,
}: {
  f: V5BoardFixture
  top: V5BoardPlay | null
  open: boolean
  now: number
  onToggle: () => void
  onChanged: () => void
}) {
  const quota = top ? quotaOf(top) : null
  const rest = others(f, top)
  const phase = phaseOf(f, top, now)
  return (
    <li
      className={`${todayCard} overflow-hidden ${PHASE_RING[phase]} ${open ? 'md:col-span-2 xl:col-span-3' : ''}`}
      data-testid="v5-board-card"
      data-phase={phase}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="block w-full px-4 pt-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500 sm:px-5 sm:pt-5"
      >
        <div className="flex items-center justify-between gap-2">
          <div className={`${LABEL} flex min-w-0 items-center gap-1.5`}>
            {f.league_logo ? <Crest src={f.league_logo} name={f.competition} size={16} /> : null}
            <span className="min-w-0 break-words">
              {f.competition} · {hour(f.kickoff_at)}
              {phase === 'in_corso' ? <b className="font-semibold text-warn"> · in corso</b> : null}
              {phase === 'vinta' || phase === 'persa' || phase === 'finita' ? ' · finita' : null}
            </span>
          </div>
          {top?.level ? <span className={`${LEVEL_CHIP[top.level]} shrink-0`}>{LEVEL_LABEL[top.level]}</span> : null}
        </div>

        <div className="mt-3 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-2">
          <Team name={f.home_team} logo={f.home_logo} />
          <div className="flex h-11 items-center justify-center px-1">
            {f.score ? (
              <span className="text-base font-semibold tabular-nums text-slate-900">
                {f.score[0]}-{f.score[1]}
              </span>
            ) : (
              <span className="text-[11px] font-medium uppercase tracking-wide text-slate-400">vs</span>
            )}
          </div>
          <Team name={f.away_team} logo={f.away_logo} />
        </div>

        {top ? (
          <div className="mt-3 flex items-center gap-3 rounded-xl bg-slate-100/80 p-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-tint text-brand">
              <V5MarketIcon stat={top.stat} size={26} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                {KIND_LABEL[top.kind]}
                {top.stat ? ` · ${MARKET_LABEL[top.stat]}` : ''}
              </div>
              <div className="break-words text-[15px] font-semibold leading-snug text-slate-900">{top.label}</div>
              {top.p_season != null ? <div className="text-[12px] text-slate-500">medie di stagione {pct(top.p_season)}</div> : null}
            </div>
            <div className="flex shrink-0 flex-col items-center gap-0.5">
              <Reticle p={top.probability} mark={markOf(top)} size={46} label={`Stima del modello ${pct(top.probability)}`} />
              <span className="text-[13px] font-semibold tabular-nums text-slate-900">{pct(top.probability)}</span>
            </div>
          </div>
        ) : (
          <p className="mt-3 rounded-xl bg-slate-100/80 p-3 text-sm text-slate-500">Nessuna giocata per questa partita.</p>
        )}

      </button>
      <div className="px-4 pb-4 pt-3 sm:px-5 sm:pb-5">
        {top && !top.result && top.play_id != null ? <FoundQuote key={top.play_id} pick={top} buttons quotaClosed={phase !== 'prima'} onChange={onChanged} /> : null}
        <div className="mt-3 flex items-end justify-between gap-3">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            {rest.map((o) => (
              <span
                key={o.stat ?? 'altro'}
                className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[12px] font-medium text-slate-600"
                title={`${o.stat ? MARKET_LABEL[o.stat] : 'Altro'}: ${o.n}`}
              >
                <V5MarketIcon stat={o.stat} size={15} />
                {o.n}
              </span>
            ))}
            {top ? <ResultChip result={top.result} /> : null}
            {top?.analyst ? <span className={`${CHIP} bg-wait-bg text-wait`}>analista: {top.analyst.verdict}</span> : null}
            <button
              type="button"
              onClick={onToggle}
              className="text-[12px] font-medium text-slate-500 underline-offset-2 hover:text-slate-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              {open ? 'Chiudi' : 'Apri la scheda'}
            </button>
          </div>
          {quota ? (
            <div className="shrink-0 text-right">
              <div className="text-xl font-semibold tabular-nums text-slate-900">{quota.text}</div>
              <div className="text-[11px] text-slate-500">{quota.caption}</div>
            </div>
          ) : null}
        </div>
      </div>
      {open ? (
        <div className="border-t border-slate-100 bg-slate-50/60 p-3 sm:p-4">
          <CecchinoV5Panel v4FixtureId={f.fixture_id} />
        </div>
      ) : null}
    </li>
  )
}

export function CecchinoV5Page() {
  const today = romeToday()
  const [day, setDay] = useState(today)
  const [board, setBoard] = useState<V5Board | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [kind, setKind] = useState<KindFilter>('tutte')
  const [level, setLevel] = useState<V5BoardLevel | null>(null)
  const [stat, setStat] = useState<V5BoardStat | null>(null)
  const [league, setLeague] = useState('')
  const [sort, setSort] = useState<Sort>('orario')
  const [openId, setOpenId] = useState<number | null>(null)
  const [now, setNow] = useState(() => Date.now())

  // ogni minuto si rivede quali partite sono iniziate; ogni cinque si rilegge il giorno (risultati e stato), senza svuotare
  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now()), 60_000)
    return () => window.clearInterval(tick)
  }, [])
  const reload = useCallback(() => {
    fetchV5Board(day)
      .then((b) => setBoard(b))
      .catch(() => undefined)
  }, [day])
  useEffect(() => {
    const id = window.setInterval(reload, 300_000)
    return () => window.clearInterval(id)
  }, [reload])

  useEffect(() => {
    let alive = true
    setBoard(null)
    setError(null)
    setOpenId(null)
    setLeague('')
    setStat(null)
    fetchV5Board(day)
      .then((b) => alive && setBoard(b))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [day])

  const flt = useMemo<Filters>(() => ({ kind, level, stat }), [kind, level, stat])
  const plain = kind === 'tutte' && !level && !stat
  const rows = useMemo(() => (board ? ordered(board.fixtures.filter((f) => matches(f, flt, league)), flt, sort) : []), [board, flt, league, sort])
  const s = board?.summary
  // quante giocate per livello e per mercato nel giorno: i filtri mostrano solo ciò che esiste
  const tally = useMemo(() => {
    const levels: Record<V5BoardLevel, number> = { prudente: 0, media: 0, rischiosa: 0 }
    const stats = new Map<V5BoardStat, number>()
    for (const f of board?.fixtures ?? []) {
      for (const p of f.plays) {
        if (p.level) levels[p.level] += 1
        if (p.stat) stats.set(p.stat, (stats.get(p.stat) ?? 0) + 1)
      }
    }
    return { levels, stats }
  }, [board])
  const kinds: { key: KindFilter; label: string; n: number | null }[] = [
    { key: 'tutte', label: 'Tutte', n: s?.fixtures ?? null },
    { key: 'giocata', label: 'Con giocata', n: s?.with_play ?? null },
    { key: 'singola', label: 'Singola', n: s?.singola.fixtures ?? null },
    { key: 'multipla', label: 'Multipla', n: s?.multipla.fixtures ?? null },
  ]

  return (
    <div className="w-full space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold text-slate-900">Cecchino V5</h1>
          <p className={LABEL}>Solo i {board?.leagues_total ?? 16} campionati della V5, con le giocate già sigillate.</p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" className={ARROW} onClick={() => setDay(shiftDay(day, -1))} aria-label="Giorno precedente">
            ‹
          </button>
          <div className="min-w-0 text-center">
            <div className="text-sm font-semibold text-slate-900">{dayLabel(day)}</div>
            {day !== today ? (
              <button type="button" className="text-[12px] font-medium text-brand underline-offset-2 hover:underline" onClick={() => setDay(today)}>
                torna a oggi
              </button>
            ) : (
              <div className="text-[12px] text-slate-500">oggi</div>
            )}
          </div>
          <button type="button" className={ARROW} onClick={() => setDay(shiftDay(day, 1))} aria-label="Giorno successivo">
            ›
          </button>
        </div>
      </header>

      {error ? <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div> : null}

      {!board && !error ? (
        <div className="space-y-3" aria-busy="true">
          <div className={`${todaySkeleton} h-20`} />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            <div className={`${todaySkeleton} h-56`} />
            <div className={`${todaySkeleton} h-56`} />
            <div className={`${todaySkeleton} hidden h-56 xl:block`} />
          </div>
        </div>
      ) : null}

      {board && s ? (
        <>
          <div className="grid grid-cols-4 gap-2 sm:gap-2.5">
            <Tile label="Partite" value={s.fixtures} />
            <Tile label="Con giocata" value={s.with_play} />
            <Tile label="Singole" value={s.singola.plays} hint={s.singola.plays ? `in ${s.singola.fixtures} ${s.singola.fixtures === 1 ? 'partita' : 'partite'}` : undefined} />
            <Tile label="Multiple" value={s.multipla.plays} hint={s.multipla.plays ? `in ${s.multipla.fixtures} ${s.multipla.fixtures === 1 ? 'partita' : 'partite'}` : undefined} />
          </div>

          {/* una riga sola sugli schermi larghi (scorre di lato se non ci sta); sotto va a capo */}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 2xl:flex-nowrap 2xl:overflow-x-auto 2xl:pb-1">
            <div className="flex flex-wrap gap-1.5 2xl:shrink-0 2xl:flex-nowrap" role="group" aria-label="Tipo di giocata">
              {kinds.map((x) => (
                <button key={x.key} type="button" className={kind === x.key ? FILTER_ON : FILTER_OFF} aria-pressed={kind === x.key} onClick={() => setKind(x.key)}>
                  {x.label}
                  {x.n != null ? <span className="tabular-nums opacity-70">{x.n}</span> : null}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap gap-1.5 2xl:shrink-0 2xl:flex-nowrap" role="group" aria-label="Livello di rischio">
              {LEVELS.map((lv) => (
                <button key={lv} type="button" className={level === lv ? FILTER_ON : FILTER_OFF} aria-pressed={level === lv} onClick={() => setLevel(level === lv ? null : lv)}>
                  {LEVEL_PLURAL[lv]}
                  <span className="tabular-nums opacity-70">{tally.levels[lv]}</span>
                </button>
              ))}
            </div>
            {tally.stats.size ? (
              <div className="flex flex-wrap gap-1.5 2xl:shrink-0 2xl:flex-nowrap" role="group" aria-label="Mercato">
                {STATS.filter((st) => tally.stats.has(st)).map((st) => (
                  <button key={st} type="button" className={stat === st ? FILTER_ON : FILTER_OFF} aria-pressed={stat === st} onClick={() => setStat(stat === st ? null : st)}>
                    <V5MarketIcon stat={st} size={16} />
                    {MARKET_LABEL[st]}
                    <span className="tabular-nums opacity-70">{tally.stats.get(st)}</span>
                  </button>
                ))}
              </div>
            ) : null}
            <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:shrink-0 sm:items-center">
              <label className="min-w-0">
                <span className="sr-only">Campionato</span>
                <select className={SELECT} value={league} onChange={(e) => setLeague(e.target.value)}>
                  <option value="">Campionati: tutti</option>
                  {board.leagues.map((lg) => (
                    <option key={lg.code} value={lg.code}>
                      {lg.name} ({lg.fixtures})
                    </option>
                  ))}
                </select>
              </label>
              <label className="min-w-0">
                <span className="sr-only">Ordina per</span>
                <select className={SELECT} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                  <option value="orario">Ordina: orario</option>
                  <option value="quota">Ordina: quota più alta</option>
                  <option value="prob">Ordina: probabilità più alta</option>
                </select>
              </label>
            </div>
          </div>

          {board.fixtures.length === 0 ? (
            <div className={`${todayCard} p-5 text-sm text-slate-600`}>
              <h2 className={todaySectionTitle}>Nessuna partita in questo giorno</h2>
              <p className="mt-1">I 16 campionati della V5 non giocano. Prova un altro giorno con le frecce.</p>
            </div>
          ) : rows.length === 0 ? (
            <div className={`${todayCard} p-5 text-sm text-slate-600`}>
              Nessuna partita con questi filtri. È una risposta valida: niente è obbligatorio.
            </div>
          ) : (
            <ul className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-3">
              {rows.map((f) => (
                <FixtureCard
                  key={f.fixture_id}
                  f={f}
                  top={featured(f, flt, sort) ?? (plain ? f.top : null)}
                  open={openId === f.fixture_id}
                  now={now}
                  onChanged={reload}
                  onToggle={() => setOpenId(openId === f.fixture_id ? null : f.fixture_id)}
                />
              ))}
            </ul>
          )}

          <p className="text-[12px] leading-snug text-slate-500">
            Il livello dice quanto il modello ci crede (prudente dal {pct(board.levels.prudente)}, media dal {pct(board.levels.media)}, sotto
            rischiosa), non quanto ha avuto ragione: i mercati sono ancora in prova. La quota in grande è quella trovata da te, se l'hai
            inserita; altrimenti quella del book al sigillo, o la quota minima sotto cui la giocata non conviene.
          </p>
        </>
      ) : null}
    </div>
  )
}
