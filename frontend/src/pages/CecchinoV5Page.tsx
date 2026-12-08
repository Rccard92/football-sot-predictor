import { useEffect, useMemo, useState } from 'react'
import { CecchinoV5Panel } from '../components/cecchino/CecchinoV5Panel'
import { todayCard, todaySectionTitle, todaySkeleton } from '../components/cecchino/cecchinoTodayStyles'
import { fetchV5Board, type V5Board, type V5BoardFixture, type V5BoardKind, type V5BoardPlay } from '../lib/cecchinoV5Api'

// Pagina «Cecchino V5» (08/12/2026): solo i 16 campionati su cui lavora la V5, con le giocate già sigillate.
// Cecchino Today resta com'è. Niente è obbligatorio: una partita senza giocate resta in elenco, in grigio.

type Filter = 'tutte' | 'giocata' | V5BoardKind
type Sort = 'quota' | 'orario' | 'prob'

const LABEL = 'text-[13px] text-slate-500'
const CHIP = 'inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide'
const KIND_CHIP: Record<V5BoardKind, string> = {
  singola: `${CHIP} bg-cta text-cta-ink`,
  multipla: `${CHIP} bg-brand-tint text-brand`,
  scheda: `${CHIP} bg-slate-100 text-slate-600`,
}
const FILTER_BASE =
  'rounded-full border px-3 py-1.5 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500'
const FILTER_ON = `${FILTER_BASE} border-brand bg-brand-tint text-brand`
const FILTER_OFF = `${FILTER_BASE} border-slate-200 bg-white text-slate-600 hover:border-slate-300`
const SELECT =
  'min-w-0 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[13px] text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500'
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

function Tile({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-xl bg-slate-100/80 px-3 py-2.5">
      <div className={LABEL}>{label}</div>
      <div className="text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {hint ? <div className="text-[11px] text-slate-500">{hint}</div> : null}
    </div>
  )
}

function ResultChip({ result }: { result: string | null }) {
  if (result === 'vinta') return <span className={`${CHIP} bg-win-bg text-win`}>vinta</span>
  if (result === 'persa') return <span className={`${CHIP} bg-loss-bg text-loss`}>persa</span>
  return null
}

/** La giocata messa in evidenza segue filtro e ordinamento: con «Multipla» si vede la multipla, con «Quota più alta»
 *  quella che paga di più, con «Probabilità» la più probabile; altrimenti prima la singola, poi la multipla, poi la scheda. */
function featured(f: V5BoardFixture, filter: Filter, sort: Sort): V5BoardPlay | null {
  const pool = filter === 'singola' || filter === 'multipla' ? f.plays.filter((p) => p.kind === filter) : f.plays
  if (!pool.length) return f.top
  if (sort === 'orario') return pool[0]
  const key = (p: V5BoardPlay) => (sort === 'quota' ? p.best_quota : p.probability) ?? -1
  return pool.reduce((best, p) => (key(p) > key(best) ? p : best), pool[0])
}

function FixtureRow({ f, top, open, onToggle }: { f: V5BoardFixture; top: V5BoardPlay | null; open: boolean; onToggle: () => void }) {
  const quota = top ? quotaOf(top) : null
  const others = f.plays.length - 1
  return (
    <li className={`${todayCard} overflow-hidden`} data-testid="v5-board-row">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="block w-full p-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500 sm:p-5"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className={`${LABEL} break-words`}>
              {f.competition} · {hour(f.kickoff_at)}
              {f.score ? (
                <>
                  {' '}
                  · finita <b className="text-slate-700">{f.score[0]}-{f.score[1]}</b>
                </>
              ) : null}
            </div>
            <div className="break-words text-[15px] font-semibold leading-snug text-slate-900">
              {f.home_team} – {f.away_team}
            </div>
          </div>
          {quota ? (
            <div className="shrink-0 text-right">
              <div className="text-xl font-semibold tabular-nums text-slate-900">{quota.text}</div>
              <div className="text-[11px] text-slate-500">{quota.caption}</div>
            </div>
          ) : null}
        </div>
        {top ? (
          <p className="mt-1.5 break-words text-sm leading-snug text-slate-800">
            {top.label}{' '}
            <span className="text-slate-500">
              · modello {pct(top.probability)}
              {top.p_season != null ? `, medie ${pct(top.p_season)}` : ''}
            </span>
          </p>
        ) : (
          <p className="mt-1.5 text-sm text-slate-500">Nessuna giocata per questa partita.</p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {f.counts.singola ? <span className={KIND_CHIP.singola}>Singola{f.counts.singola > 1 ? ` · ${f.counts.singola}` : ''}</span> : null}
          {f.counts.multipla ? <span className={KIND_CHIP.multipla}>Multipla{f.counts.multipla > 1 ? ` · ${f.counts.multipla}` : ''}</span> : null}
          {f.counts.scheda ? (
            <span className={KIND_CHIP.scheda}>
              Scheda · {f.counts.scheda} {f.counts.scheda === 1 ? 'mercato' : 'mercati'}
            </span>
          ) : null}
          {top && top.kind === 'scheda' && (f.counts.singola || f.counts.multipla) ? <span className={LABEL}>in evidenza: scheda</span> : null}
          {top ? <ResultChip result={top.result} /> : null}
          {top?.analyst ? <span className={`${CHIP} bg-wait-bg text-wait`}>analista: {top.analyst.verdict}</span> : null}
          <span className="ml-auto text-[12px] text-slate-500">
            {open ? 'Chiudi' : others > 0 ? `Apri · altre ${others}` : 'Apri la scheda'}
          </span>
        </div>
      </button>
      {open ? (
        <div className="border-t border-slate-100 bg-slate-50/60 p-3 sm:p-4">
          <CecchinoV5Panel v4FixtureId={f.fixture_id} />
        </div>
      ) : null}
    </li>
  )
}

function matches(f: V5BoardFixture, filter: Filter, league: string): boolean {
  if (league && f.league_code !== league) return false
  if (filter === 'tutte') return true
  if (filter === 'giocata') return f.plays.length > 0
  return f.counts[filter] > 0
}

function ordered(rows: V5BoardFixture[], filter: Filter, sort: Sort): V5BoardFixture[] {
  const byTime = (a: V5BoardFixture, b: V5BoardFixture) => (a.kickoff_at ?? '').localeCompare(b.kickoff_at ?? '') || a.fixture_id - b.fixture_id
  if (sort === 'orario') return [...rows].sort(byTime)
  // si ordina sulla giocata in evidenza, così il numero in grande spiega la posizione della riga
  const key = (f: V5BoardFixture) => {
    const p = featured(f, filter, sort)
    return (p ? (sort === 'quota' ? p.best_quota : p.probability) : null) ?? -1
  }
  return [...rows].sort((a, b) => key(b) - key(a) || byTime(a, b))
}

export function CecchinoV5Page() {
  const today = romeToday()
  const [day, setDay] = useState(today)
  const [board, setBoard] = useState<V5Board | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>('tutte')
  const [league, setLeague] = useState('')
  const [sort, setSort] = useState<Sort>('orario')
  const [openId, setOpenId] = useState<number | null>(null)

  useEffect(() => {
    let alive = true
    setBoard(null)
    setError(null)
    setOpenId(null)
    setLeague('')
    fetchV5Board(day)
      .then((b) => alive && setBoard(b))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [day])

  const rows = useMemo(() => (board ? ordered(board.fixtures.filter((f) => matches(f, filter, league)), filter, sort) : []), [board, filter, league, sort])
  const s = board?.summary
  const filters: { key: Filter; label: string; n: number | null }[] = [
    { key: 'tutte', label: 'Tutte', n: s?.fixtures ?? null },
    { key: 'giocata', label: 'Con giocata', n: s?.with_play ?? null },
    { key: 'singola', label: 'Singola', n: s?.singola.fixtures ?? null },
    { key: 'multipla', label: 'Multipla', n: s?.multipla.fixtures ?? null },
  ]

  return (
    <div className="mx-auto w-full max-w-4xl space-y-4">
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
          <div className={`${todaySkeleton} h-28`} />
          <div className={`${todaySkeleton} h-28`} />
        </div>
      ) : null}

      {board && s ? (
        <>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <Tile label="Partite" value={s.fixtures} />
            <Tile label="Con giocata" value={s.with_play} />
            <Tile label="Singole" value={s.singola.plays} hint={s.singola.plays ? `in ${s.singola.fixtures} ${s.singola.fixtures === 1 ? 'partita' : 'partite'}` : undefined} />
            <Tile label="Multiple" value={s.multipla.plays} hint={s.multipla.plays ? `in ${s.multipla.fixtures} ${s.multipla.fixtures === 1 ? 'partita' : 'partite'}` : undefined} />
          </div>

          <div className="space-y-2.5">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filtra le partite">
              {filters.map((x) => (
                <button key={x.key} type="button" className={filter === x.key ? FILTER_ON : FILTER_OFF} aria-pressed={filter === x.key} onClick={() => setFilter(x.key)}>
                  {x.label}
                  {x.n != null ? <span className="ml-1.5 tabular-nums opacity-70">{x.n}</span> : null}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex min-w-0 items-center gap-1.5">
                <span className={LABEL}>Campionato</span>
                <select className={SELECT} value={league} onChange={(e) => setLeague(e.target.value)}>
                  <option value="">Tutti</option>
                  {board.leagues.map((lg) => (
                    <option key={lg.code} value={lg.code}>
                      {lg.name} ({lg.fixtures})
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex min-w-0 items-center gap-1.5">
                <span className={LABEL}>Ordina per</span>
                <select className={SELECT} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                  <option value="orario">Orario</option>
                  <option value="quota">Quota più alta</option>
                  <option value="prob">Probabilità più alta</option>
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
              Nessuna partita con questo filtro. È una risposta valida: niente è obbligatorio.
            </div>
          ) : (
            <ul className="space-y-3">
              {rows.map((f) => (
                <FixtureRow key={f.fixture_id} f={f} top={featured(f, filter, sort)} open={openId === f.fixture_id} onToggle={() => setOpenId(openId === f.fixture_id ? null : f.fixture_id)} />
              ))}
            </ul>
          )}

          <p className="text-[12px] leading-snug text-slate-500">
            La quota in grande è quella trovata da te, se l'hai inserita; altrimenti quella del book al sigillo, o la quota minima sotto cui la
            giocata non conviene. Singole e multiple sono in prova.
          </p>
        </>
      ) : null}
    </div>
  )
}
