import { useEffect, useState } from 'react'
import {
  fetchV5Fixture,
  fetchV5TodayFixture,
  reportV5MissingMarket,
  saveV5FoundQuote,
  type V5MissingReport,
  type V5Candidate,
  type V5Combo,
  type V5Dynamic,
  type V5DynamicMarket,
  type V5DynamicStat,
  type V5FixturePlay,
  type V5FixtureView,
  type V5SpecialistView,
  type V5Status,
  type V5LadderStep,
  type V5Lineup,
  type V5LineupSide,
  type V5PlayerLine,
  type V5ProbableLine,
  type V5AnalystVerdict,
  type V5Colpi,
  type V5ColpiTrialSide,
  type V5Colpo,
  type V5Scheda,
  type V5SaferLine,
  type V5SchedaPick,
  type V5SchedaRow,
  type V5SchedaTrack,
  type V5Verdict,
  type V5Lettura,
  type V5LetturaWeight,
} from '../../lib/cecchinoV5Api'
import { quotaVerdict } from '../../lib/v5QuotaVerdict'
import {
  todayBadgeActive,
  todayBadgeMuted,
  todayBadgeOk,
  todayCard,
  todayCardPadding,
  todaySectionSubtitle,
  todaySectionTitle,
} from './cecchinoTodayStyles'

const LABEL = 'text-[13px] text-slate-500'
const SIDE_LABEL = { total: 'Totale', home: 'Casa', away: 'Ospite' } as const

function pct(v: number | null | undefined): string {
  return v == null ? '–' : `${Math.round(100 * v)}%`
}

function num(v: number | null | undefined, digits = 2): string {
  return v == null ? '–' : v.toLocaleString('it-IT', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

function time(iso: string | null | undefined): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleString('it-IT', { timeZone: 'Europe/Rome', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function StatusBadge({ status }: { status: V5Status }) {
  if (status === 'giocabile') return <span className={todayBadgeActive}>giocabile · alta probabilità</span>
  return status === 'consigliata' ? (
    <span className={todayBadgeOk}>consigliato</span>
  ) : (
    <span className={todayBadgeMuted}>osservazione · non consigliato</span>
  )
}

/** Scostamento dalla media del campionato: 1,18 -> "+18%". */
function vsLeague(v: number): string {
  const d = Math.round(100 * (v - 1))
  return d === 0 ? 'in media' : `${d > 0 ? '+' : ''}${d}%`
}

function Strength({ name, team }: { name: string; team: { attack: number; defence: number; matches: number } }) {
  return (
    <div>
      <span className="font-medium text-slate-800">{name}</span>{' '}
      <span className={LABEL}>
        produce {vsLeague(team.attack)} · concede {vsLeague(team.defence)} ({team.matches} partite)
      </span>
    </div>
  )
}

function PickRow({ m, stat }: { m: V5DynamicMarket; stat: string }) {
  const p = m.pick
  return (
    <li className="text-sm">
      <div className="flex flex-wrap items-center gap-x-2">
        <span className="w-14 shrink-0 text-[13px] text-slate-500">{SIDE_LABEL[m.side]}</span>
        {p ? (
          <>
            <span className="font-medium text-slate-900">{p.label}</span>
            {p.valore ? <span className={todayBadgeOk}>anche valore</span> : null}
          </>
        ) : (
          <span className="text-slate-500">nessuna linea giocabile</span>
        )}
      </div>
      {p ? (
        <div className={`${LABEL} pl-16`}>
          probabilità {pct(p.p_cal)} · quota <b className="tabular-nums text-slate-800">{num(p.quota)}</b> {p.bookmaker} · stima
          Cecchino {num(1 / p.p_cal)} · attesi {num(m.expected, 1)} {stat.toLowerCase()}
        </div>
      ) : (
        <div className={`${LABEL} pl-16`}>attesi {num(m.expected, 1)}</div>
      )}
    </li>
  )
}

function LinesTable({ markets }: { markets: V5DynamicMarket[] }) {
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-[13px] text-slate-500">Tutte le linee</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[300px] text-sm">
          <thead>
            <tr className={`${LABEL} border-b border-slate-200`}>
              <th className="px-2 py-1 text-left font-medium">Linea</th>
              <th className="px-2 py-1 text-right font-medium">Over</th>
              <th className="px-2 py-1 text-right font-medium">Quota</th>
              <th className="px-2 py-1 text-right font-medium">Under</th>
              <th className="px-2 py-1 text-right font-medium">Quota</th>
            </tr>
          </thead>
          <tbody>
            {markets.flatMap((m) =>
              m.lines.map((l) => {
                const picked = (d: 'over' | 'under') => m.pick?.line === l.line && m.pick?.direction === d
                const cell = (d: 'over' | 'under') => (picked(d) ? 'font-semibold text-slate-900' : '')
                return (
                  <tr key={`${m.side}-${l.line}`} className="border-b border-slate-100 last:border-0">
                    <td className="px-2 py-1 text-slate-700">
                      {SIDE_LABEL[m.side]} {num(l.line, 1)}
                    </td>
                    <td className={`px-2 py-1 text-right tabular-nums ${cell('over')}`}>{pct(l.over.p_cal)}</td>
                    <td className={`px-2 py-1 text-right tabular-nums text-slate-500 ${cell('over')}`}>{num(l.over.quota)}</td>
                    <td className={`px-2 py-1 text-right tabular-nums ${cell('under')}`}>{pct(l.under.p_cal)}</td>
                    <td className={`px-2 py-1 text-right tabular-nums text-slate-500 ${cell('under')}`}>{num(l.under.quota)}</td>
                  </tr>
                )
              }),
            )}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function DynamicStat({ s, home, away }: { s: V5DynamicStat; home: string; away: string }) {
  const b = s.breakdown
  return (
    <div className="border-t border-slate-100 pt-3 first:border-0 first:pt-0">
      <div className="mb-1 flex flex-wrap items-baseline gap-x-2">
        <h4 className="text-sm font-semibold text-slate-900">{s.label}</h4>
        {b ? (
          <span className={LABEL}>
            attesi <b className="tabular-nums text-slate-800">{num(b.expected.total, 1)}</b> · {home} {num(b.expected.home, 1)} · {away}{' '}
            {num(b.expected.away, 1)}
          </span>
        ) : null}
      </div>
      {!b ? (
        <p className="text-sm text-slate-500">Storico del campionato insufficiente.</p>
      ) : (
        <>
          <div className="mb-2 space-y-0.5 text-sm">
            <div className={LABEL}>
              Media del campionato: casa {num(b.league.home, 1)} · ospite {num(b.league.away, 1)} ({b.league.matches} partite)
              {b.referee_factor != null ? ` · arbitro ${vsLeague(b.referee_factor)}` : ''}
            </div>
            <Strength name={home} team={b.home_team} />
            <Strength name={away} team={b.away_team} />
          </div>
          <ul className="space-y-1.5">
            {s.markets.map((m) => (
              <PickRow key={m.side} m={m} stat={s.label} />
            ))}
          </ul>
          {s.exam_hit ? (
            <p className={`${LABEL} mt-1.5`}>
              Dal 20/09 al 04/12/2026, con le quote del mattino, le giocabili di questa statistica hanno vinto il{' '}
              <b className="text-slate-800">{num(s.exam_hit.win_pct, 0)}%</b> ({s.exam_hit.plays} giocate).
            </p>
          ) : null}
          {s.markets.some((m) => m.lines.length) ? <LinesTable markets={s.markets} /> : null}
        </>
      )}
    </div>
  )
}

function DynamicBlock({ d, home, away }: { d: V5Dynamic; home: string; away: string }) {
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Statistiche dinamiche e linee giocabili</h3>
        <span className={todayBadgeActive}>giocabile · alta probabilità</span>
      </div>
      <p className={`${todaySectionSubtitle} mb-3 mt-1`}>
        La forza di ogni squadra si aggiorna dopo ogni partita: contano di più le ultime e chi le ha giocate contro (tiri contro
        una difesa forte valgono di più). Per ogni mercato la giocabile è la linea con la quota più alta tra quelle con probabilità
        di almeno il {pct(d.threshold)} (quota da {num(d.min_quota)}), anche se la quota è pari alla stima del Cecchino.
        «Anche valore» quando la quota paga più della stima.
      </p>
      {d.reason ? (
        <p className="text-sm text-slate-500">{d.reason}</p>
      ) : (
        <div className="space-y-3">
          {d.stats.map((s) => (
            <DynamicStat key={s.stat} s={s} home={home} away={away} />
          ))}
        </div>
      )}
    </section>
  )
}

/** `byV4`: l'id è quello della partita dei 16 campionati (pagina «Cecchino V5»), non quello di Cecchino Today. */
function useV5Fixture(fixtureId: number, byV4 = false) {
  const [data, setData] = useState<V5FixtureView | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    setData(null)
    setError(null)
    ;(byV4 ? fetchV5Fixture(fixtureId) : fetchV5TodayFixture(fixtureId))
      .then((d) => alive && setData(d))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [fixtureId, byV4])
  return { data, error, loading: !data && !error }
}

function Playable({ items, minEdge }: { items: V5Candidate[]; minEdge: number }) {
  if (!items.length) {
    return (
      <p className="text-[13px] text-slate-500">
        Nessuna linea passa la regola (probabilità prudente × quota ≥ {num(minEdge)}).
      </p>
    )
  }
  return (
    <ul className="space-y-1">
      {items.map((c, i) => (
        <li key={c.market_key} className="flex flex-wrap items-center gap-x-2 text-sm">
          {i === 0 ? <span className={todayBadgeActive}>scelta</span> : <span className="w-[52px]" />}
          <span className="font-medium text-slate-800">{c.label}</span>
          <span className={LABEL}>
            quota <b className="tabular-nums text-slate-800">{num(c.quota)}</b> {c.bookmaker} · prob. prudente {pct(c.prob_prudent)} ·
            prob. × quota {num(c.score)}
          </span>
        </li>
      ))}
    </ul>
  )
}

function StatSpecialist({ s, minEdge }: { s: V5SpecialistView; minEdge: number }) {
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>{s.label}</h3>
        <StatusBadge status={s.status} />
      </div>
      {!s.expected ? (
        <p className="text-sm text-slate-600">{s.reason ?? 'Non calcolabile per questa partita.'}</p>
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-700">
            Attesi: <b className="tabular-nums">{num(s.expected.total, 1)}</b> in totale · casa{' '}
            <b className="tabular-nums">{num(s.expected.home, 1)}</b> · ospite <b className="tabular-nums">{num(s.expected.away, 1)}</b>
          </p>
          <div className="mb-3 overflow-x-auto">
            <table className="w-full min-w-[420px] text-sm">
              <thead>
                <tr className={`${LABEL} border-b border-slate-200`}>
                  <th className="px-2 py-1 text-left font-medium">Linea</th>
                  <th className="px-2 py-1 text-right font-medium">Over</th>
                  <th className="px-2 py-1 text-right font-medium">Quota</th>
                  <th className="px-2 py-1 text-right font-medium">Under</th>
                  <th className="px-2 py-1 text-right font-medium">Quota</th>
                </tr>
              </thead>
              <tbody>
                {(s.lines ?? []).map((l) => (
                  <tr key={`${l.side}-${l.line}`} className="border-b border-slate-100 last:border-0">
                    <td className="px-2 py-1 text-slate-700">
                      {SIDE_LABEL[l.side]} {num(l.line, 1)}
                    </td>
                    <td className="px-2 py-1 text-right tabular-nums">{pct(l.p_over)}</td>
                    <td className="px-2 py-1 text-right tabular-nums text-slate-500">{num(l.quota_over)}</td>
                    <td className="px-2 py-1 text-right tabular-nums">{pct(l.p_under)}</td>
                    <td className="px-2 py-1 text-right tabular-nums text-slate-500">{num(l.quota_under)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className={`${LABEL} mb-1`}>Linee che passano la regola</div>
          <Playable items={s.playable} minEdge={minEdge} />
        </>
      )}
    </section>
  )
}

function ValoreSpecialist({ s, minEdge, band }: { s: V5SpecialistView; minEdge: number; band: [number, number] }) {
  const rows = s.markets ?? []
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>{s.label}</h3>
        <StatusBadge status={s.status} />
      </div>
      <p className={`${todaySectionSubtitle} mb-3`}>
        Probabilità gol della V4 corrette con lo storico (taratura), solo quote tra {num(band[0])} e {num(band[1])}.
      </p>
      {!rows.length ? (
        <p className="text-sm text-slate-600">{s.reason}</p>
      ) : (
        <div className="mb-3 overflow-x-auto">
          <table className="w-full min-w-[420px] text-sm">
            <thead>
              <tr className={`${LABEL} border-b border-slate-200`}>
                <th className="px-2 py-1 text-left font-medium">Mercato</th>
                <th className="px-2 py-1 text-right font-medium">Prob. V4</th>
                <th className="px-2 py-1 text-right font-medium">Prob. tarata</th>
                <th className="px-2 py-1 text-right font-medium">Quota</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => (
                <tr key={m.market_key} className="border-b border-slate-100 last:border-0">
                  <td className="px-2 py-1 text-slate-700">{m.label}</td>
                  <td className="px-2 py-1 text-right tabular-nums text-slate-500">{pct(m.p_model)}</td>
                  <td className="px-2 py-1 text-right tabular-nums">{pct(m.p_calibrated)}</td>
                  <td className={`px-2 py-1 text-right tabular-nums ${m.in_band ? 'font-semibold text-slate-900' : 'text-slate-400'}`}>
                    {num(m.quota)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className={`${LABEL} mb-1`}>Mercati che passano la regola</div>
      <Playable items={s.playable} minEdge={minEdge} />
    </section>
  )
}

function CombosBlock({ combos }: { combos: V5Combo[] }) {
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Combo della partita</h3>
        <span className={todayBadgeMuted}>osservazione · non consigliato</span>
      </div>
      <p className={`${todaySectionSubtitle} mb-3 mt-1`}>
        Giocate coerenti della stessa partita (stesso scenario di gara), probabilità congiunta stimata con i legami tra gol, tiri in
        porta e angoli. Conviene solo se la quota della combo (es. MyCombo) è almeno la quota minima.
      </p>
      {!combos.length ? (
        <p className="text-sm text-slate-500">Nessuna combo coerente con quota equa tra 1,90 e 2,60 per questa partita.</p>
      ) : (
        <ul className="space-y-2">
          {combos.map((c) => (
            <li key={c.label} className="text-sm">
              <div className="flex flex-wrap items-center gap-x-2">
                <span className={todayBadgeActive}>{c.scenario_label}</span>
                <span className="font-medium text-slate-900">{c.label}</span>
              </div>
              <div className={LABEL}>
                probabilità {pct(c.probability)} (giocate prese da sole: {pct(c.probability_independent)}) · quota equa {num(c.fair_quota)} ·{' '}
                <b className="text-slate-800">quota minima {num(c.min_quota)}</b>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function SealedPlays({ plays, labels }: { plays: V5FixturePlay[]; labels: Record<string, string> }) {
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <h3 className={todaySectionTitle}>Giocate V5 in lista per questa partita</h3>
      <p className={`${todaySectionSubtitle} mb-3`}>Lista sigillata: la giocata e la sua quota non cambiano più.</p>
      {!plays.length ? (
        <p className="text-sm text-slate-500">Nessuna giocata V5 in lista per questa partita.</p>
      ) : (
        <ul className="space-y-2">
          {plays.map((p) => (
            <li key={`${p.specialist}-${p.label}`} className="text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-900">{labels[p.specialist] ?? p.specialist}</span>
                <StatusBadge status={p.status} />
                <span className="text-slate-800">{p.label}</span>
                <span className="ml-auto">
                  {p.result == null ? (
                    <span className={todayBadgeActive}>aperta</span>
                  ) : p.result === 'vinta' ? (
                    <span className={todayBadgeOk}>vinta {num(p.profit_units)} u</span>
                  ) : (
                    <span className={todayBadgeMuted}>
                      {p.result} {num(p.profit_units)} u
                    </span>
                  )}
                </span>
              </div>
              <div className={LABEL}>
                quota {num(p.quota)} {p.bookmaker} (letta {time(p.taken_at)}) · prob. {pct(p.probability)}
                {p.expected != null ? ` · attesi ${num(p.expected, 1)}` : ''}
                {p.closing_quota != null
                  ? ` · chiusura ${num(p.closing_quota)}${p.closing_opposite != null ? ` / opposta ${num(p.closing_opposite)}` : ''}${p.clv_novig != null ? ` · CLV ${num(100 * p.clv_novig, 1)}%` : ''}`
                  : p.result
                    ? ' · chiusura mancante'
                    : ''}
                {p.combo ? ` · quota minima ${num(p.combo.min_quota)}` : ''}
                {p.detail?.kind === 'giocabile' && p.detail.valore ? ' · anche valore' : ''}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Il verdetto in cima: cosa giocare, senza muro di numeri (richiesta del 05/12/2026). */
function ProbableLines({ lines, withTitle }: { lines: V5ProbableLine[]; withTitle: boolean }) {
  return (
    <div className={withTitle ? 'mt-4' : ''} data-testid="v5-probable">
      {withTitle ? (
        <div className='mb-1 text-[13px] font-medium uppercase tracking-wide text-slate-500'>Da cercare sul tuo bookmaker</div>
      ) : (
        <p className="mb-1 text-[15px] font-semibold text-slate-800">Linee probabili da cercare sul tuo bookmaker</p>
      )}
      <ul className="divide-y divide-slate-100">
        {lines.map((x) => (
          <li key={x.market_key} className="flex items-center gap-3 py-2.5 last:pb-0">
            <div className="min-w-0 flex-1">
              <div className="text-[15px] font-semibold leading-snug text-slate-900">{x.label}</div>
              <div className={LABEL}>
                probabilità <b className="text-slate-800">{pct(x.probability)}</b> · Bet365 e Betfair non la quotano
              </div>
            </div>
            <div className="shrink-0 text-right">
              <div className="text-xl font-semibold tabular-nums text-slate-900">≥ {num(x.min_quota)}</div>
              <div className="text-[11px] text-slate-500">quota minima</div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Titolari dalla formazione ufficiale (motore M1, esame passato il 05/12/2026): almeno 1 tiro e almeno 1 tiro in
 * porta, con la quota minima e, per i tiri, la quota Bet365 quando c'e'. */
type PlayerGroup = 'shots' | 'sot' | 'ladder' | 'fouls' | 'saves'

const PLAYER_GROUPS: { group: PlayerGroup; title: string }[] = [
  { group: 'ladder', title: 'Giocatori: scala tiri (in prova)' },
  { group: 'shots', title: 'Giocatori: almeno 1 tiro' },
  { group: 'sot', title: 'Giocatori: almeno 1 tiro in porta' },
  { group: 'fouls', title: 'Giocatori: almeno 1 fallo' },
  { group: 'saves', title: 'Portieri: parate' },
]

/** Gradini della scala tiri: "3+ 62% · min 1,69 · Bet365 2,00" (verde se Bet365 paga almeno la minima). */
function LadderSteps({ steps }: { steps: V5LadderStep[] }) {
  return (
    <div className="mt-1 flex flex-wrap gap-1.5">
      {steps.map((s) => {
        const above = s.bet365 != null && s.bet365 >= s.min_quota
        return (
          <span
            key={`${s.stat}-${s.k}`}
            className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[13px] tabular-nums text-slate-700"
          >
            <b className="text-slate-900">
              {s.k}+{s.stat === 'sot' ? ' in porta' : ''}
            </b>{' '}
            {pct(s.probability)} · min {num(s.min_quota)}
            {s.bet365 != null ? (
              <>
                {' · '}Bet365 <b className={above ? 'text-emerald-700' : 'text-slate-800'}>{num(s.bet365)}</b>
              </>
            ) : null}
          </span>
        )
      })}
    </div>
  )
}

function PlayerLines({ players }: { players: V5PlayerLine[] }) {
  return (
    <>
      {PLAYER_GROUPS.map((g) => {
        const rows = players.filter((x) => (x.group ?? x.stat ?? 'shots') === g.group)
        if (!rows.length) return null
        return (
          <div key={g.group} className="mt-4" data-testid={`v5-players-${g.group}`}>
            <div className="mb-1 text-[13px] font-medium uppercase tracking-wide text-slate-500">{g.title}</div>
            <ul className="divide-y divide-slate-100">
              {rows.map((x) => {
                const above = x.bet365 != null && x.bet365 >= x.min_quota
                return (
                  <li key={x.label} className="flex items-center gap-3 py-2.5 last:pb-0">
                    <div className="min-w-0 flex-1">
                      <div className="text-[15px] font-semibold leading-snug text-slate-900">
                        {x.name}
                        {x.what && g.group !== 'fouls' ? <span className="font-normal text-slate-600"> {x.what}</span> : null}
                      </div>
                      <div className={LABEL}>
                        {x.team ? <>{x.team} · </> : null}probabilità <b className="text-slate-800">{pct(x.probability)}</b>
                        {x.bet365 != null ? (
                          <>
                            {' · '}Bet365 <b className={above ? 'text-emerald-700' : 'text-slate-800'}>{num(x.bet365)}</b>
                            {above ? null : <span className="text-slate-500"> (sotto la minima)</span>}
                          </>
                        ) : null}
                        {x.lineup_source === 'probabile' ? <> · da probabile</> : null}
                        {x.starter_official === false ? (
                          <> · <span className="font-medium text-rose-700">non titolare nell'ufficiale</span></>
                        ) : null}
                        {x.result === 'vinta' ? <> · <span className="font-medium text-emerald-700">vinta</span></> : null}
                        {x.result === 'persa' ? <> · <span className="font-medium text-rose-700">persa</span></> : null}
                      </div>
                      {g.group === 'ladder' && x.ladder?.length ? <LadderSteps steps={x.ladder} /> : null}
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="text-xl font-semibold tabular-nums text-slate-900">≥ {num(x.min_quota)}</div>
                      <div className="text-[11px] text-slate-500">quota minima</div>
                    </div>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}
    </>
  )
}

function signedPct(x: number | null): string {
  if (x == null) return '—'
  const v = Math.round(x * 100)
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v)}%`
}

function trackText(t: V5SchedaTrack): string | null {
  if (!t.n || t.hit == null || t.p_avg == null) return `Nessun esito ancora: primo controllo a ${t.early}, giudizio a ${t.needed}.`
  const parts = [`${t.n} esiti`, `vinte ${pct(t.hit)} (stima ${pct(t.p_avg)})`]
  if (t.roi != null) {
    parts.push(`profitto ${signedPct(t.roi)}${t.quota_avg != null ? ` a quota media ${num(t.quota_avg)}` : ''}`)
  }
  if (t.real_share != null && t.real_share < 1) parts.push(`quote vere ${pct(t.real_share)}`)
  if (t.state === 'affidabile' && t.roi_low != null) parts.push(`nel caso peggiore ${signedPct(t.roi_low)}`)
  if (t.state !== 'affidabile' && t.state !== 'non_affidabile') {
    parts.push(t.n < t.early ? `primo controllo a ${t.early}` : `giudizio a ${t.needed}`)
  }
  return parts.join(' · ')
}

/** Quota trovata davvero sul proprio bookmaker: solo per i consigli sigillati e prima del calcio d'inizio. */
/** «Non c'è su Bet365» (08/12/2026): quando vai a giocare e quel mercato non c'è, lo segnali qui. Non cambia la
 *  giocata: l'elenco delle segnalazioni serve a togliere quel mercato da quel campionato. Si può annullare. */
const PILL =
  'inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:border-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-60'

function MissingMarket({
  playId,
  initial,
  block,
  buttons = false,
  onChange,
}: {
  playId: number
  initial: V5MissingReport | null
  block: boolean
  /** sulla card della pagina «Cecchino V5»: pulsante pieno invece del collegamento di testo */
  buttons?: boolean
  onChange?: () => void
}) {
  const [report, setReport] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function send(cancel: boolean) {
    setBusy(true)
    setError(null)
    try {
      const out = await reportV5MissingMarket(playId, cancel)
      setReport(out.report)
      onChange?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Segnalazione non salvata.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <span className={block ? 'mt-1.5 block' : ''} data-testid="v5-missing-market">
      {block || buttons ? null : ' · '}
      {report ? (
        <>
          <span className="font-medium text-warn">Segnalata: non c'è su Bet365</span>{' '}
          <button type="button" disabled={busy} className="text-slate-500 underline underline-offset-2 hover:text-slate-700" onClick={() => send(true)}>
            annulla
          </button>
        </>
      ) : (
        <button
          type="button"
          disabled={busy}
          className={buttons ? PILL : 'font-medium text-slate-600 underline-offset-2 hover:underline'}
          onClick={() => send(false)}
        >
          Non c'è su Bet365
        </button>
      )}
      {error ? <span className="ml-1 text-loss">{error}</span> : null}
    </span>
  )
}

/** Verdetto sulla quota trovata (11/12/2026, richiesta dell'utente; regole in lib/v5QuotaVerdict.ts): non conviene
 *  sotto la quota minima, conviene sopra, spia se è molto più alta del previsto, con la linea più sicura accanto. */
export function QuotaVerdictLine({
  quota,
  minQuota,
  probability,
  safer,
}: {
  quota: number
  minQuota: number | null | undefined
  probability: number | null | undefined
  safer?: V5SaferLine | null
}) {
  const v = quotaVerdict(quota, minQuota, probability)
  if (!v || minQuota == null || probability == null) return null
  if (v.kind === 'no') {
    return (
      <span className="block text-[13px] text-loss" data-testid="v5-quota-verdict" data-kind="no">
        <b>Non conviene.</b> Sotto la quota minima {num(minQuota)}: a {num(quota)} il rischio non vale la vincita.
      </span>
    )
  }
  if (v.kind === 'si') {
    return (
      <span className="block text-[13px] text-slate-600" data-testid="v5-quota-verdict" data-kind="si">
        {/* text-win da solo e' scuro in Notte: si usa la coppia sfondo + testo, come le etichette «vinta» */}
        <b className="rounded bg-win-bg px-1.5 py-0.5 text-win">Conviene</b> sopra la quota minima {num(minQuota)}.
      </span>
    )
  }
  return (
    <span className="block text-[13px] text-warn" data-testid="v5-quota-verdict" data-kind="alta">
      <b>Quota molto più alta del previsto.</b> A {num(quota)} Bet365 la vede al {pct(v.implied)}, il Cecchino al {pct(probability)}:
      controlla notizie e formazioni prima di giocarla.
      {safer ? (
        <span className="mt-0.5 block text-slate-600" data-testid="v5-quota-safer">
          Più sicura: <b className="text-slate-800">{safer.label ?? safer.market_key}</b>, stimata {pct(safer.probability)}, conviene da{' '}
          {num(safer.min_quota)} in su.
        </span>
      ) : null}
    </span>
  )
}

export function FoundQuote({
  pick,
  cta = false,
  buttons = false,
  quotaClosed = false,
  onChange,
}: {
  pick: Pick<V5SchedaPick, 'play_id' | 'result' | 'found' | 'min_quota' | 'bet365_report' | 'bet365_where' | 'safer'> & {
    probability?: number | null
  }
  cta?: boolean
  /** partita già iniziata: la quota non si registra più, resta solo «Non c'è su Bet365» */
  quotaClosed?: boolean
  /** sulla card della pagina «Cecchino V5»: i due comandi come pulsanti, in vista senza aprire la scheda */
  buttons?: boolean
  /** chiamata dopo un salvataggio riuscito (quota o segnalazione), per aggiornare chi mostra la giocata */
  onChange?: () => void
}) {
  const [found, setFound] = useState(pick.found)
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (pick.play_id == null || pick.result) {
    return found ? <span> · quota trovata <b className="text-slate-800">{num(found.quota)}</b></span> : null
  }
  const playId = pick.play_id
  // verdetto mentre si scrive la quota, prima di salvarla
  const typedRaw = Number(value.replace(',', '.'))
  const typed = value.trim() !== '' && Number.isFinite(typedRaw) && typedRaw >= 1.01 && typedRaw <= 100 ? typedRaw : null
  async function save() {
    const q = Number(value.replace(',', '.'))
    if (!Number.isFinite(q) || q < 1.01 || q > 100) {
      setError('Scrivi una quota valida, per esempio 1,55.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const out = await saveV5FoundQuote(playId, q)
      setFound(out.found)
      setOpen(false)
      onChange?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Quota non salvata.')
    } finally {
      setSaving(false)
    }
  }
  if (!open) {
    return (
      <div className={buttons ? 'flex flex-wrap items-center gap-2 text-[13px] text-slate-500' : 'mt-1 text-[13px] text-slate-500'}>
        {found ? (
          <>
            Quota trovata <b className="text-slate-800">{num(found.quota)}</b>
            {buttons ? null : <> ·{' '}</>}
          </>
        ) : null}
        {quotaClosed ? null : (
        <button
          type="button"
          className={
            buttons
              ? found
                ? PILL
                : `${PILL} border-brand text-brand`
              : cta && !found
                ? 'mt-1 w-full rounded-lg bg-cta px-3 py-2 text-sm font-medium text-cta-ink sm:w-auto'
                : 'font-medium text-blue-700 underline-offset-2 hover:underline'
          }
          onClick={() => {
            setValue(found ? String(found.quota).replace('.', ',') : '')
            setOpen(true)
          }}
        >
          {found ? 'modifica' : 'Ho trovato la quota'}
        </button>
        )}
        <MissingMarket playId={playId} initial={pick.bet365_report ?? null} block={!buttons && cta && !found} buttons={buttons} onChange={onChange} />
        {found ? (
          <span className={buttons ? 'basis-full' : 'mt-1 block'}>
            <QuotaVerdictLine quota={found.quota} minQuota={pick.min_quota} probability={pick.probability} safer={pick.safer} />
          </span>
        ) : null}
        {pick.bet365_where ? (
          <span className={buttons ? 'basis-full text-[13px] text-slate-500' : 'mt-1 block text-[13px] text-slate-500'} data-testid="v5-bet365-where">
            Su Bet365: <span className="font-medium text-slate-700">{pick.bet365_where}</span>
          </span>
        ) : null}
      </div>
    )
  }
  return (
    <div className="mt-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-[13px] text-slate-600" htmlFor={`fq-${playId}`}>
          Quota trovata
        </label>
        <input
          id={`fq-${playId}`}
          inputMode="decimal"
          className="w-20 rounded-md border border-slate-300 px-2 py-1 text-sm tabular-nums"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={num(pick.min_quota)}
        />
        <button
          type="button"
          disabled={saving}
          className="rounded-md bg-slate-900 px-3 py-1 text-sm font-medium text-white disabled:opacity-50"
          onClick={save}
        >
          Salva
        </button>
        <button type="button" className="text-sm text-slate-500" onClick={() => setOpen(false)}>
          Annulla
        </button>
      </div>
      {error ? <p className="mt-1 text-[13px] text-rose-700">{error}</p> : null}
      {typed != null ? (
        <span className="mt-1 block">
          <QuotaVerdictLine quota={typed} minQuota={pick.min_quota} probability={pick.probability} safer={pick.safer} />
        </span>
      ) : null}
    </div>
  )
}

const ANALYST_TEXT: Record<V5AnalystVerdict['verdict'], { cls: string; text: string }> = {
  confermo: { cls: 'text-brand', text: 'conferma' },
  dubbio: { cls: 'text-warn', text: 'ha un dubbio' },
  scarto: { cls: 'text-loss', text: 'la scarterebbe' },
}

/** Giudizio dell'analista AI sulla giocata: solo informazione finché la sua prova non è chiusa. */
function AnalystLine({ a }: { a: V5AnalystVerdict }) {
  const t = ANALYST_TEXT[a.verdict]
  if (!t) return null
  return (
    <div className="mt-1 text-[13px] leading-snug text-slate-600" data-testid="v5-analyst">
      Analista AI (in prova): <b className={`font-medium ${t.cls}`}>{t.text}</b>
      {a.verdict !== 'confermo' && a.reason !== 'nessuno' ? <> · {a.reason}</> : null}
      {a.note ? <span className="block break-words text-slate-500">{a.note}</span> : null}
    </div>
  )
}

// --- Il mirino come misura (prototipo 08/12/2026) ---------------------------------------------------------------
// Stato detto con le parole del marchio, legato a un dato vero: "agganciata" = mercato promosso dalla sua prova,
// "in mira" = mercato in prova, "fuori tiro" = nessun consiglio (regola non passata, mercato escluso o bocciato).

export type ReticleMark = 'locked' | 'aim' | 'won' | 'lost' | 'off'

const RETICLE_R = 15
const RETICLE_C = 2 * Math.PI * RETICLE_R

/** Il mirino del logo (anello, tacca sopra e sotto, punto al centro) come misura: l'anello si riempie con la
 *  probabilità; al centro lo stato. Il punto rosso del marchio compare solo sulle giocate agganciate. */
export function Reticle({ p, mark, size, label }: { p: number | null; mark: ReticleMark; size: number; label: string }) {
  const [drawn, setDrawn] = useState(false)
  useEffect(() => {
    const id = requestAnimationFrame(() => setDrawn(true))
    return () => cancelAnimationFrame(id)
  }, [])
  const off = mark === 'off'
  const color = mark === 'lost' ? 'var(--c-loss-text)' : mark === 'won' ? 'var(--c-accent)' : 'var(--c-brand)'
  const arc = off || p == null ? 0 : Math.max(0, Math.min(1, p)) * RETICLE_C
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} role="img" aria-label={label} className="shrink-0">
      <circle
        cx="20"
        cy="20"
        r={RETICLE_R}
        fill="none"
        strokeWidth="4"
        strokeDasharray={off ? '2.5 4.2' : undefined}
        style={off ? { stroke: 'var(--c-text-muted)', strokeOpacity: 0.5 } : { stroke: 'var(--c-border)' }}
      />
      {off ? null : (
        <>
          <circle
            cx="20"
            cy="20"
            r={RETICLE_R}
            fill="none"
            strokeWidth="4"
            strokeLinecap="round"
            strokeDasharray={`${drawn ? arc : 0} ${RETICLE_C}`}
            transform="rotate(-90 20 20)"
            className="motion-safe:transition-[stroke-dasharray] motion-safe:duration-700 motion-safe:ease-out"
            style={{ stroke: color }}
          />
          <line x1="20" y1="6" x2="20" y2="11.5" strokeWidth="2" strokeLinecap="round" style={{ stroke: color }} />
          <line x1="20" y1="28.5" x2="20" y2="34" strokeWidth="2" strokeLinecap="round" style={{ stroke: color }} />
        </>
      )}
      {mark === 'locked' ? <circle cx="20" cy="20" r="3.4" style={{ fill: 'var(--c-mirino)' }} /> : null}
      {mark === 'aim' ? <circle cx="20" cy="20" r="2.8" fill="none" strokeWidth="1.6" style={{ stroke: color }} /> : null}
      {mark === 'won' ? (
        <path d="M15.6 20.4l3 3 5.8-6.6" fill="none" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" style={{ stroke: color }} />
      ) : null}
      {mark === 'lost' ? (
        <path d="M16.6 16.6l6.8 6.8M23.4 16.6l-6.8 6.8" fill="none" strokeWidth="2.2" strokeLinecap="round" style={{ stroke: color }} />
      ) : null}
    </svg>
  )
}

const CHIP = 'inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide'
const CHIP_LOCKED = `${CHIP} bg-cta text-cta-ink`
const CHIP_AIM = `${CHIP} bg-brand-tint text-brand`
const CHIP_OFF = `${CHIP} bg-wait-bg text-wait`
const EYEBROW = 'text-[13px] font-medium uppercase tracking-wide text-slate-500'

function pickMark(row: V5SchedaRow): ReticleMark {
  const p = row.pick
  if (!p) return 'off'
  if (p.result === 'vinta') return 'won'
  if (p.result === 'persa') return 'lost'
  return row.state === 'affidabile' ? 'locked' : 'aim'
}

function aimWord(row: V5SchedaRow): { word: string; cls: string } {
  if (!row.pick) return { word: 'fuori tiro', cls: CHIP_OFF }
  return row.state === 'affidabile' ? { word: 'agganciata', cls: CHIP_LOCKED } : { word: 'in mira', cls: CHIP_AIM }
}

function trialProgress(t: V5SchedaTrack): string {
  if (t.state === 'affidabile') return `promosso · ${t.n} esiti`
  if (t.state === 'non_affidabile') return `bocciato · ${t.n} esiti`
  return `prova ${t.n}/${t.needed}`
}

function reticleLabel(row: V5SchedaRow): string {
  const p = row.pick
  if (!p) return `${row.label}: fuori tiro`
  const end = p.result ? `, ${p.result}` : `, ${aimWord(row).word}`
  return `${p.label}: probabilità ${pct(p.probability)}${end}`
}

/** Stato della giocata e, a richiesta, i numeri della prova del mercato (docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md). */
function TrialDetails({ row, word = true }: { row: V5SchedaRow; word?: boolean }) {
  const s = aimWord(row)
  const text = trackText(row.track)
  return (
    <details className="mt-1 min-w-0">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-1.5 [&::-webkit-details-marker]:hidden">
        {word ? <span className={s.cls}>{s.word}</span> : null}
        <span className="text-[12px] text-slate-500 underline decoration-dotted underline-offset-2">
          {trialProgress(row.track)}
        </span>
      </summary>
      {text ? <p className="mt-1 text-[12px] leading-snug text-slate-500">{text}</p> : null}
    </details>
  )
}

function ResultChip({ result }: { result: string | null }) {
  if (result === 'vinta') return <span className={`${CHIP} bg-win-bg text-win`}>vinta</span>
  if (result === 'persa') return <span className={`${CHIP} bg-loss-bg text-loss`}>persa</span>
  return null
}

function QuotaBig({ p, size }: { p: V5SchedaPick; size: 'hero' | 'row' }) {
  const cls = size === 'hero' ? 'text-[26px] leading-none' : 'text-xl'
  return (
    <>
      <div className={`${cls} font-semibold tabular-nums text-slate-900`}>
        {p.quota != null ? num(p.quota) : <>≥ {num(p.min_quota)}</>}
      </div>
      <div className="mt-0.5 text-[11px] text-slate-500">{p.quota != null ? `quota ${p.bookmaker ?? ''}`.trim() : 'quota minima'}</div>
    </>
  )
}

/** Il colpo della partita: la giocata mostrata più probabile, in grande. */
function HeroShot({ row }: { row: V5SchedaRow }) {
  const p = row.pick
  if (!p) return null
  return (
    <div className="rounded-xl border border-line bg-surface-2 p-4" data-testid={`v5-scheda-${row.market}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className={EYEBROW}>Il colpo della partita</span>
        <ResultChip result={p.result} />
      </div>
      <div className="flex items-center gap-4">
        <Reticle p={p.probability} mark={pickMark(row)} size={84} label={reticleLabel(row)} />
        <div className="min-w-0 flex-1">
          <div className="text-[13px] text-slate-500">{row.label}</div>
          <div className="text-[17px] font-semibold leading-snug text-slate-900">
            {p.label}
            {p.team ? <span className="font-normal text-slate-600"> ({p.team})</span> : null}
          </div>
          <div className="mt-2 flex flex-wrap items-end gap-x-6 gap-y-2">
            <div>
              <div className="text-[26px] font-semibold leading-none tabular-nums text-slate-900">{pct(p.probability)}</div>
              <div className="mt-0.5 text-[11px] text-slate-500">probabilità</div>
            </div>
            <div>
              <QuotaBig p={p} size="hero" />
            </div>
          </div>
        </div>
      </div>
      <div className="mt-3">
        {!p.bookmaker && !p.result ? <p className={LABEL}>Il book non la quota: cercala sul tuo bookmaker.</p> : null}
        {p.quality.length ? <p className="text-[13px] text-warn">Dati scarsi: {p.quality.join(', ')}</p> : null}
        {p.analyst ? <AnalystLine a={p.analyst} /> : null}
        {p.result ? <p className={LABEL}><FoundQuoteSettled pick={p} /></p> : <FoundQuote pick={p} cta />}
        <TrialDetails row={row} />
      </div>
    </div>
  )
}

/** Quota trovata di una giocata chiusa, senza il separatore iniziale. */
function FoundQuoteSettled({ pick }: { pick: V5SchedaPick }) {
  return pick.found ? (
    <>
      Quota trovata <b className="text-slate-800">{num(pick.found.quota)}</b>
    </>
  ) : null
}

/** Una riga per mercato con consiglio: mirino piccolo, giocata, quota. */
function SchedaRowItem({ row }: { row: V5SchedaRow }) {
  const p = row.pick
  if (!p) return null
  return (
    <li className="py-3 first:pt-0 last:pb-0" data-testid={`v5-scheda-${row.market}`}>
      <div className="flex items-center gap-3">
        <Reticle p={p.probability} mark={pickMark(row)} size={44} label={reticleLabel(row)} />
        <div className="min-w-0 flex-1">
          <div className={EYEBROW}>{row.label}</div>
          <div className="text-[15px] font-semibold leading-snug text-slate-900">
            {p.label}
            {p.team ? <span className="font-normal text-slate-600"> ({p.team})</span> : null}
          </div>
          <div className={`${LABEL} flex flex-wrap items-center gap-x-1.5 gap-y-0.5`}>
            <span>
              probabilità <b className="text-slate-800">{pct(p.probability)}</b>
              {p.bookmaker || p.result ? null : <> · cerca sul tuo bookmaker</>}
              {p.result ? <FoundQuote pick={p} /> : null}
            </span>
            <ResultChip result={p.result} />
          </div>
        </div>
        <div className="shrink-0 text-right">
          <QuotaBig p={p} size="row" />
        </div>
      </div>
      <div className="pl-14">
        {p.quality.length ? <p className="text-[13px] text-warn">Dati scarsi: {p.quality.join(', ')}</p> : null}
        {p.analyst ? <AnalystLine a={p.analyst} /> : null}
        {p.result ? null : <FoundQuote pick={p} />}
        <TrialDetails row={row} />
      </div>
    </li>
  )
}

/** Mercato senza consiglio: riga quieta con il motivo. */
function OffRowItem({ row }: { row: V5SchedaRow }) {
  return (
    <li className="flex items-start gap-3" data-testid={`v5-scheda-${row.market}`}>
      <Reticle p={null} mark="off" size={28} label={reticleLabel(row)} />
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium text-slate-700">{row.label}</div>
        <p className={LABEL}>{row.reason ?? 'Nessun consiglio.'}</p>
        <TrialDetails row={row} word={false} />
      </div>
    </li>
  )
}

function SchedaHero({ scheda, v }: { scheda: V5Scheda; v: V5Verdict | undefined }) {
  const r = scheda.rules
  const picked = scheda.rows.filter((row) => row.pick)
  const off = scheda.rows.filter((row) => !row.pick)
  // il colpo: la giocata mostrata con la probabilità più alta (a pari, la prima nell'ordine dei mercati)
  const hero = picked.reduce<V5SchedaRow | null>(
    (best, row) => (best === null || (row.pick?.probability ?? 0) > (best.pick?.probability ?? 0) ? row : best),
    null,
  )
  const rest = picked.filter((row) => row !== hero)
  const others =
    (v?.advised.length ?? 0) + (v?.probable?.length ?? 0) + (v?.players?.length ?? 0) + (v?.combo ? 1 : 0)
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="v5-scheda">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Cosa ti propone la V5</h3>
        <span className={todayBadgeMuted}>
          {picked.length} {picked.length === 1 ? 'consiglio' : 'consigli'} su {scheda.rows.length} mercati
        </span>
      </div>
      {hero ? (
        <HeroShot row={hero} />
      ) : (
        <div className="flex items-center gap-4 rounded-xl border border-line bg-surface-2 p-4">
          <Reticle p={null} mark="off" size={64} label="Nessun colpo in questa partita" />
          <div>
            <div className="text-[15px] font-medium text-slate-700">Nessun colpo in questa partita</div>
            <p className={LABEL}>Nessun mercato ha una giocata che passa la regola.</p>
          </div>
        </div>
      )}
      {rest.length ? (
        <ul className="mt-4 divide-y divide-slate-100">
          {rest.map((row) => (
            <SchedaRowItem key={row.market} row={row} />
          ))}
        </ul>
      ) : null}
      {off.length ? (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <div className={`${EYEBROW} mb-2`}>
            Fuori tiro · {off.length} {off.length === 1 ? 'mercato' : 'mercati'}
          </div>
          <ul className="space-y-3">
            {off.map((row) => (
              <OffRowItem key={row.market} row={row} />
            ))}
          </ul>
        </div>
      ) : null}
      {v && others ? (
        <details className="group mt-4 border-t border-slate-100 pt-3">
          <summary className="cursor-pointer list-none text-sm font-medium text-slate-600">
            <span className="group-open:hidden">Mostra tutte le linee della V5 ({others})</span>
            <span className="hidden group-open:inline">Nascondi tutte le linee</span>
          </summary>
          <div className="mt-3">
            <VerdictAll v={v} />
          </div>
        </details>
      ) : null}
      <details className="mt-3 border-t border-slate-100 pt-3">
        <summary className="cursor-pointer list-none text-sm font-medium text-slate-600 [&::-webkit-details-marker]:hidden">
          Come leggere la scheda
        </summary>
        <div className="mt-2 space-y-2 text-[13px] leading-snug text-slate-500">
          <p>
            L'anello si riempie con la probabilità. <b className="font-medium text-slate-700">In mira</b>: il mercato è
            ancora in prova. <b className="font-medium text-slate-700">Agganciata</b>: il mercato è stato promosso dalla
            sua prova, e solo allora compare il punto rosso. <b className="font-medium text-slate-700">Fuori tiro</b>:
            nessun consiglio.
          </p>
          <p>
            Per ogni mercato la giocata più probabile che paga almeno {num(r.min_quota)} (e almeno la quota minima),
            solo se la probabilità è almeno {pct(r.min_p)} e il mercato non è bocciato dalla sua prova. Il colpo della
            partita è la più probabile fra queste.
          </p>
          <p>
            Un mercato senza quota del book si gioca solo se il tuo bookmaker paga almeno la quota minima: scrivi la
            quota che trovi, così il profitto si misura con quote vere. Prova di ogni mercato: da {r.early_n} esiti è
            bocciato se anche nel caso migliore vince meno della stima o perde; a {r.gate_n} è promosso se vince almeno
            la stima meno {Math.round(r.gate_tol * 100)} punti e guadagna anche nel caso peggiore. Angoli e cartellini
            si mostrano solo da promossi.
          </p>
        </div>
      </details>
    </section>
  )
}

// --- Lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md) -----------------------------------------
// I fatti che il Cecchino sa della partita (arbitro, squadre, giocatori, precedenti), ognuno con il suo peso, e la
// lettura scritta dall'analista AI quando c'è. «Pesa»: un tratto misurato che si ripete e sposta le giocate.
// «Racconto»: vero, ma non cambia la stima.

function WeightTag({ w }: { w: V5LetturaWeight }) {
  return <span className={`${w === 'pesa' ? todayBadgeOk : todayBadgeMuted} shrink-0`}>{w}</span>
}

function FactList({ items }: { items: { text: string; weight: V5LetturaWeight }[] }) {
  return (
    <ul className="space-y-2">
      {items.map((p, i) => (
        <li key={i} className="flex items-start gap-2">
          <span className="mt-0.5">
            <WeightTag w={p.weight} />
          </span>
          <span className="min-w-0 break-words text-sm leading-snug text-slate-700">{p.text}</span>
        </li>
      ))}
    </ul>
  )
}

export function LetturaCard({ lettura }: { lettura: V5Lettura }) {
  const a = lettura.analyst
  const points = lettura.facts?.points ?? []
  const weighty = points.filter((p) => p.weight === 'pesa')
  const story = points.filter((p) => p.weight !== 'pesa')
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="v5-lettura">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>La lettura del Cecchino</h3>
        {a ? <span className={todayBadgeActive}>analista AI · in prova</span> : null}
      </div>

      {a ? (
        <div className="rounded-xl border border-line bg-surface-2 p-4" data-testid="v5-lettura-analista">
          {a.at ? <p className={`${LABEL} mb-2`}>Scritta alle {a.at.slice(11, 16)} del {a.at.slice(8, 10)}/{a.at.slice(5, 7)}</p> : null}
          <FactList items={a.punti.map((p) => ({ text: p.testo, weight: p.peso }))} />
          <div className="mt-3 border-t border-slate-100 pt-3">
            <div className={`${EYEBROW} mb-1`}>Cosa giocherei</div>
            {a.giocherei.length ? (
              <ul className="space-y-2">
                {a.giocherei.map((g) => (
                  <li key={`${g.play_id ?? ''}${g.market_key}`} className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="break-words text-[15px] font-medium text-slate-900">{g.label}</div>
                      {g.perche ? <p className={`${LABEL} mt-0.5 break-words`}>{g.perche}</p> : null}
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="text-base font-semibold tabular-nums text-slate-900">{pct(g.probability)}</div>
                      <div className="text-[11px] text-slate-500">V5</div>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-700">
                <b className="font-medium">Oggi niente.</b> {a.niente}
              </p>
            )}
          </div>
        </div>
      ) : (
        <p className={`${LABEL} mb-3`}>L'analista AI non ha ancora letto questa partita: qui sotto i fatti del Cecchino.</p>
      )}

      {weighty.length ? (
        <div className={a ? 'mt-4' : ''}>
          <div className={`${EYEBROW} mb-2`}>I fatti che pesano</div>
          <FactList items={weighty} />
        </div>
      ) : null}

      {story.length ? (
        <details className="group mt-4 border-t border-slate-100 pt-3">
          <summary className="cursor-pointer list-none text-sm font-medium text-slate-600 [&::-webkit-details-marker]:hidden">
            <span className="group-open:hidden">Mostra il racconto ({story.length})</span>
            <span className="hidden group-open:inline">Nascondi il racconto</span>
          </summary>
          <div className="mt-3">
            <FactList items={story} />
          </div>
        </details>
      ) : null}

      <p className="mt-3 text-[12px] leading-snug text-slate-400">
        Pesa: un tratto che si ripete nel tempo e sposta le giocate (misurato sul database del Cecchino). Racconto: vero, ma
        non cambia la stima della V5. La lettura non tocca mai probabilità e consigli della scheda.
      </p>
    </section>
  )
}

// --- Colpi scelti, in prova (08/12/2026, docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md) ---------------------------
// Poche linee sui tiri in porta dove il modello si allontana dalle medie di stagione. Il riquadro compare solo se la
// partita ne ha: nessun colpo è la risposta normale.

function colpoMark(c: V5Colpo): ReticleMark {
  if (c.result === 'vinta') return 'won'
  if (c.result === 'persa') return 'lost'
  return 'aim'
}

function trialChip(t: V5ColpiTrialSide): string {
  if (t.state === 'reggono') return `reggono · ${t.n} chiuse`
  if (t.state === 'non_reggono') return `non reggono · ${t.n} chiuse`
  return `in prova ${t.n}/${t.needed}`
}

function ColpoRow({ c, size }: { c: V5Colpo; size: number }) {
  return (
    <li className="py-3 first:pt-0 last:pb-0" data-testid={`v5-${c.kind}`}>
      <div className="flex items-center gap-3">
        <Reticle p={c.probability} mark={colpoMark(c)} size={size} label={`${c.label}: stima del modello ${pct(c.probability)}`} />
        <div className="min-w-0 flex-1">
          <div className={`${c.kind === 'colpo' ? 'text-[15px]' : 'text-sm'} font-semibold leading-snug text-slate-900`}>{c.label}</div>
          <div className={`${LABEL} flex flex-wrap items-center gap-x-1.5 gap-y-0.5`}>
            <span>
              modello <b className="text-slate-800">{pct(c.probability)}</b>
              {c.p_season != null ? <> · medie di stagione {pct(c.p_season)}</> : null}
            </span>
            <ResultChip result={c.result} />
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div className="text-xl font-semibold tabular-nums text-slate-900">≥ {num(c.min_quota)}</div>
          <div className="mt-0.5 text-[11px] text-slate-500">quota minima</div>
        </div>
      </div>
      <div style={{ paddingLeft: size + 12 }}>
        {c.kind === 'colpo' && c.reasons.length ? (
          <ul className="mt-1 space-y-0.5 text-[13px] leading-snug text-slate-600">
            {c.reasons.map((r) => (
              <li key={r} className="break-words">
                {r}
              </li>
            ))}
          </ul>
        ) : null}
        {c.analyst ? <AnalystLine a={c.analyst} /> : null}
        {c.result ? (
          c.found ? (
            <p className={LABEL}>
              Quota trovata <b className="text-slate-800">{num(c.found.quota)}</b>
            </p>
          ) : null
        ) : (
          <FoundQuote pick={c} />
        )}
      </div>
    </li>
  )
}

function ColpiCard({ colpi }: { colpi: V5Colpi }) {
  if (!colpi.colpi.length && !colpi.gambe.length) return null
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="v5-colpi">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Colpi scelti</h3>
      </div>
      <p className={`${LABEL} mb-3`}>
        Tiri in porta: le poche linee dove il modello dice qualcosa di diverso dalle medie di stagione. Singola = si
        gioca da sola; multipla = quota bassa, da mettere in una multipla. Sono in prova, non ancora consigli.
      </p>
      {colpi.colpi.length ? (
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className={EYEBROW}>Singola</span>
            <span className={CHIP_AIM}>{trialChip(colpi.trial.colpi)}</span>
          </div>
          <ul className="divide-y divide-slate-100">
            {colpi.colpi.map((c) => (
              <ColpoRow key={c.play_id} c={c} size={44} />
            ))}
          </ul>
        </div>
      ) : null}
      {colpi.gambe.length ? (
        <div className={colpi.colpi.length ? 'mt-4 border-t border-slate-100 pt-3' : ''}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className={EYEBROW}>Multipla</span>
            <span className={CHIP_OFF}>{trialChip(colpi.trial.gambe)}</span>
          </div>
          <ul className="divide-y divide-slate-100">
            {colpi.gambe.map((c) => (
              <ColpoRow key={c.play_id} c={c} size={32} />
            ))}
          </ul>
          {colpi.gambe.length >= 2 ? (
            <p className="mt-2 text-[12px] leading-snug text-slate-500">
              Più linee da multipla sulla stessa partita si possono sommare, ma sono legate fra loro: la probabilità
              della combo non è il prodotto delle probabilità di ciascuna.
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  )
}

function VerdictHero({ v }: { v: V5Verdict }) {
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="v5-verdict">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Cosa ti propone la V5</h3>
        <span className={todayBadgeMuted}>in prova</span>
      </div>
      <VerdictAll v={v} />
    </section>
  )
}

/** Tutte le linee del verdetto (consigliate, probabili, giocatori, combo): sotto la scheda, chiuse. */
function VerdictAll({ v }: { v: V5Verdict }) {
  const probable = v.probable ?? []
  return (
    <>
      {v.advised.length ? (
        <ul className="divide-y divide-slate-100">
          {v.advised.map((leg) => (
            <li key={leg.market_key} className="flex items-center gap-3 py-2.5 first:pt-0 last:pb-0">
              <div className="min-w-0 flex-1">
                <div className="text-[15px] font-semibold leading-snug text-slate-900">{leg.label}</div>
                <div className={LABEL}>
                  probabilità <b className="text-slate-800">{pct(leg.probability)}</b> · {leg.bookmaker}
                  {leg.valore ? (
                    <>
                      {' '}
                      · <span className="font-medium text-emerald-700">anche valore</span>
                    </>
                  ) : null}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div className="text-xl font-semibold tabular-nums text-slate-900">{num(leg.quota)}</div>
                <div className="text-[11px] text-slate-500">quota</div>
              </div>
            </li>
          ))}
        </ul>
      ) : probable.length ? null : (
        <div>
          <p className="text-[15px] font-semibold text-slate-800">Nessuna giocata consigliata per questa partita</p>
          {v.reason ? <p className={`${LABEL} mt-0.5`}>{v.reason}</p> : null}
        </div>
      )}

      {probable.length ? <ProbableLines lines={probable} withTitle={v.advised.length > 0} /> : null}

      {v.players?.length ? <PlayerLines players={v.players} /> : null}

      {v.combo ? (
        <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium uppercase tracking-wide text-slate-500">Combo della partita</div>
              <ul className="mt-1 space-y-0.5">
                {v.combo.legs.map((leg) => (
                  <li key={leg.market_key} className="flex gap-2 text-sm text-slate-800">
                    <span className="min-w-0 flex-1">{leg.label}</span>
                    <span className="shrink-0 tabular-nums text-slate-500">{num(leg.quota)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="shrink-0 text-right">
              <div className="text-xl font-semibold tabular-nums text-slate-900">{num(v.combo.quota)}</div>
              <div className="text-[11px] text-slate-500">quota combo</div>
            </div>
          </div>
          <div className={`${LABEL} mt-2`}>
            probabilità <b className="text-slate-800">{pct(v.combo.probability)}</b> · giocala se la quota della combo è almeno{' '}
            <b className="text-slate-800">{num(v.combo.min_quota)}</b>
            {v.combo.valore ? ' · anche valore' : ''}
          </div>
        </div>
      ) : null}

      <p className="mt-3 text-[12px] leading-snug text-slate-400">
        Consigliate: tiri e tiri in porta; angoli solo con valore; cartellini esclusi finché non si chiarisce perché perdono.
        Linee probabili: giocale solo se la quota del tuo bookmaker è almeno la quota minima. Quota della combo = prodotto
        delle singole (il book può pagare meno).
      </p>
    </>
  )
}

const MISSING_REASON: Record<string, string> = {
  injury: 'infortunio',
  yellow_card_accumulation_suspension: 'squalifica (gialli)',
  red_card_suspension: 'squalifica (rosso)',
  suspension: 'squalifica',
  illness: 'malattia',
}

function missingLabel(m: V5LineupSide['missing'][number]): string {
  const reason = typeof m.reason === 'string' ? (MISSING_REASON[m.reason] ?? m.reason.replace(/_/g, ' ')) : null
  const doubt = m.type === 'doubtful' ? 'in dubbio' : null
  const extra = [doubt, reason].filter(Boolean).join(', ')
  return extra ? `${m.name} (${extra})` : (m.name ?? '')
}

/** Formazione da cui parte l'analisi giocatori: probabile SportAPI fino all'ufficiale (dal 06/12/2026). */
function LineupCard({ lu }: { lu: V5Lineup }) {
  const official = lu.source === 'ufficiale'
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="v5-lineup">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className={todaySectionTitle}>Formazioni</h3>
        {official ? (
          <span className={todayBadgeOk}>ufficiali</span>
        ) : (
          <span className={todayBadgeMuted}>probabili{lu.confirmed ? ' · confermate' : ''}</span>
        )}
      </div>
      {!official && lu.probable_checked_at ? (
        <p className={`${LABEL} -mt-2 mb-3`}>SportAPI, ultimo controllo {time(lu.probable_checked_at)}: i giocatori qui sotto partono da questa.</p>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        {[lu.home, lu.away].map((s) => (
          <div key={s.team} className="min-w-0">
            <div className="text-[15px] font-semibold text-slate-900">
              {s.team}
              {s.formation ? <span className="font-normal text-slate-500"> · {s.formation}</span> : null}
            </div>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              {s.starters.length ? s.starters.map((p) => p.name).join(', ') : 'Titolari non ancora noti'}
            </p>
            {s.missing.length ? (
              <p className={`${LABEL} mt-1`}>
                <span className="font-medium text-rose-700">Assenti:</span> {s.missing.map(missingLabel).join(', ')}
              </p>
            ) : null}
            {official && s.guessed != null ? (
              <p className={`${LABEL} mt-1`}>La probabile ne aveva indovinati {s.guessed} su 11.</p>
            ) : null}
          </div>
        ))}
      </div>
    </section>
  )
}

export function CecchinoV5Panel({ todayFixtureId, v4FixtureId }: { todayFixtureId?: number; v4FixtureId?: number }) {
  const { data, error, loading } = useV5Fixture(v4FixtureId ?? todayFixtureId ?? 0, v4FixtureId != null)
  if (loading) return <div className={`${todayCard} ${todayCardPadding} h-48 animate-pulse`} aria-busy="true" />
  if (error) return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>
  if (!data || data.status !== 'ok' || !data.specialists || !data.rules) {
    return (
      <section className={`${todayCard} ${todayCardPadding}`}>
        <div className="flex flex-wrap items-center gap-2">
          <h3 className={todaySectionTitle}>Cosa ti propone la V5</h3>
          <span className={todayBadgeMuted}>Non disponibile</span>
        </div>
        <p className="mt-2 text-sm text-slate-600">{data?.message ?? 'V5 non disponibile per questa partita.'}</p>
      </section>
    )
  }
  const rules = data.rules
  const labels = { ...(data.specialist_labels ?? {}), ...Object.fromEntries(data.specialists.map((s) => [s.key, s.label])) }
  const lh = data.fixture?.lambda_home
  const la = data.fixture?.lambda_away
  return (
    <div className="space-y-5">
      {data.lineup ? <LineupCard lu={data.lineup} /> : null}
      {data.scheda ? (
        <SchedaHero scheda={data.scheda} v={data.verdict} />
      ) : data.verdict ? (
        <VerdictHero v={data.verdict} />
      ) : null}
      {data.lettura ? <LetturaCard lettura={data.lettura} /> : null}
      {data.colpi ? <ColpiCard colpi={data.colpi} /> : null}

      <details className="group space-y-5">
        <summary className={`${todayCard} cursor-pointer list-none px-4 py-3 text-sm font-medium text-slate-700 sm:px-5`}>
          <span className="group-open:hidden">Mostra statistiche e dettagli della V5</span>
          <span className="hidden group-open:inline">Nascondi statistiche e dettagli</span>
        </summary>
        <div className="mt-5 space-y-5">
      <section className={`${todayCard} ${todayCardPadding}`}>
        <h3 className={todaySectionTitle}>Cecchino V5 · specialisti</h3>
        <p className={`${todaySectionSubtitle} mt-1`}>
          Ogni specialista stima quanti tiri in porta, angoli e cartellini aspettarsi (media del campionato, forza dinamica delle squadre
          aggiornata dopo ogni partita, gol attesi della V4, arbitro per i cartellini) e da lì la probabilità di ogni linea, senza
          quote. Solo alla fine guarda la quota migliore tra Bet365 e Betfair: si gioca se probabilità prudente × quota ≥{' '}
          {num(rules.min_edge)}, quota tra {num(rules.stat_quota[0])} e {num(rules.stat_quota[1])}.
        </p>
        <p className={`${LABEL} mt-2`}>
          {lh != null && la != null ? `Gol attesi V4: ${num(lh)} – ${num(la)} · ` : ''}
          Quote lette: {time(data.odds_taken_at)}
          {data.fixture?.referee ? ` · Arbitro: ${data.fixture.referee}` : ''}
        </p>
      </section>

      {data.dynamic ? (
        <DynamicBlock d={data.dynamic} home={data.fixture?.home_team ?? 'Casa'} away={data.fixture?.away_team ?? 'Ospite'} />
      ) : null}

      <SealedPlays plays={data.plays ?? []} labels={labels} />

      <CombosBlock combos={data.combos ?? []} />

      {data.specialists.map((s) =>
        s.key === 'valore' ? (
          <ValoreSpecialist key={s.key} s={s} minEdge={rules.min_edge} band={rules.valore_quota} />
        ) : (
          <StatSpecialist key={s.key} s={s} minEdge={rules.min_edge} />
        ),
      )}
        </div>
      </details>
    </div>
  )
}
